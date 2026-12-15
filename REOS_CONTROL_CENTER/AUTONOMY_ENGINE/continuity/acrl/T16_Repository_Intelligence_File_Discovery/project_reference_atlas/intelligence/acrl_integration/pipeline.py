from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from typing import Any

from ..contracts import AtlasContext
from .change_test import build_change_test_context
from .evidence_continuity import build_evidence_continuity_context
from .models import (
    ChangeTestContext,
    EvidenceContinuityContext,
    OwnerOutcome,
    PipelineBundle,
    ResumeContext,
    owner_exception_status,
)
from .resume_context import build_resume_context
from .source_delta import SourceDelta, discover_source_delta
from .state_context import build_state_context


_CACHE_LOCK = RLock()
_CACHE_KEY: str | None = None
_CACHE_VALUE: PipelineBundle | None = None


def _fingerprint_json_default(value: Any) -> Any:
    """Convert supported typed owner results into deterministic JSON values."""

    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()

    if isinstance(value, Enum):
        return value.value

    if isinstance(value, Path):
        return value.as_posix()

    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)

    if isinstance(value, SimpleNamespace):
        return vars(value)

    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise TypeError(
                "Fingerprint mappings must use string keys."
            )
        return dict(value)

    raise TypeError(
        "Unsupported fingerprint value: "
        f"{type(value).__name__}"
    )


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            default=_fingerprint_json_default,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def _cache_key(context: AtlasContext) -> str:
    identity = {
        "repository": context.repository,
        "branch": context.branch,
        "branch_tip_sha": context.branch_tip_sha,
        "source_commit_sha": context.source_commit_sha,
        "source_tree_sha": context.source_tree_sha,
        "state_blob_sha": context.state_blob_sha,
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
        "plan_blob_sha": context.plan_blob_sha,
        "source_snapshot_fingerprint": (
            context.source_snapshot_fingerprint
        ),
        "t16_snapshot_fingerprint": getattr(
            context.t16_snapshot,
            "fingerprint",
            None,
        ),
    }

    return _fingerprint(identity)


def _exception_status(exc: Exception) -> str:
    return owner_exception_status(exc)


def _outcome(
    owner: str,
    status: str,
    value: Any = None,
    *,
    decision: str | None = None,
    reason: str = "",
    error: Exception | None = None,
    error_type: str | None = None,
    source_paths: tuple[str, ...] = (),
) -> OwnerOutcome:
    return OwnerOutcome(
        owner=owner,
        status=status,
        source_paths=source_paths,
        decision=decision,
        result_fingerprint=(
            _fingerprint(value)
            if value is not None
            else None
        ),
        reason=(
            reason
            or (str(error) if error is not None else "")
        ),
        error_type=(
            error_type
            or (type(error).__name__ if error is not None else None)
        ),
    )


def _core_outcomes(state_context: Any) -> dict[str, OwnerOutcome]:
    values = {
        "T01": state_context.dna,
        "T02": state_context.architecture,
        "T03": state_context.execution,
        "T04": state_context.gate,
        "T05": state_context.dependency_map,
        "T06": state_context.checkpoint,
        "T07": state_context.bootstrap,
        "T09": state_context.integrity_report,
        "T21": state_context.git_snapshot,
    }

    return {
        key: _outcome(
            key,
            "CURRENT",
            value,
            decision="OWNER_RESULT_VALIDATED",
            reason=(
                "Existing owner returned its canonical typed result "
                "for the exact Atlas source snapshot."
            ),
        )
        for key, value in values.items()
    }


def _resume_outcomes(
    resume_context: ResumeContext,
) -> dict[str, OwnerOutcome]:
    result: dict[str, OwnerOutcome] = {}

    t12 = resume_context.t12_report

    if t12 is None:
        t12_status = (
            "BLOCKED"
            if resume_context.status == "FAILED"
            else "UNAVAILABLE"
        )
        result["T12"] = _outcome(
            "T12",
            t12_status,
            reason=(
                "T12 was not invoked because canonical state "
                "reconstruction did not complete."
                if t12_status == "BLOCKED"
                else "T12 did not return a ResumeSafetyReport."
            ),
        )
    else:
        decision = t12.decision.value
        result["T12"] = _outcome(
            "T12",
            (
                "CURRENT"
                if decision == "SAFE_TO_RESUME"
                and t12.validated
                and not t12.fail_closed
                else "BLOCKED"
            ),
            t12,
            decision=decision,
            reason=t12.explanation,
        )

    t14 = resume_context.t14_assessment
    t14_status = resume_context.t14_status

    if t14 is None and t14_status == "UNKNOWN":
        t14_status = "UNAVAILABLE"
    elif t14 is not None and t14_status == "UNKNOWN":
        t14_status = (
            "CURRENT"
            if t14.decision.value == "FAST_RESUME"
            else "PARTIAL"
        )

    t14_decision = (
        t14.decision.value
        if t14 is not None
        else None
    )

    result["T14"] = _outcome(
        "T14",
        t14_status,
        t14,
        decision=t14_decision,
        reason=(
            resume_context.t14_reason
            or (
                t14.reason
                if t14 is not None
                else "T14 did not return a validated ResumeAssessment."
            )
        ),
        error_type=resume_context.t14_error_type,
    )

    return result


def _change_outcomes(
    change_context: ChangeTestContext,
) -> dict[str, OwnerOutcome]:
    t17 = change_context.t17_report
    t19 = change_context.t19_plan

    t17_decision = (
        t17.decision.value
        if t17 is not None
        else None
    )

    t19_decision = (
        t19.decision.value
        if t19 is not None
        else None
    )

    t17_error = next(
        (
            item
            for item in change_context.errors
            if isinstance(item, str) and item.startswith("T17:")
        ),
        "",
    )
    t19_error = next(
        (
            item
            for item in change_context.errors
            if isinstance(item, str) and item.startswith("T19:")
        ),
        "",
    )

    return {
        "T17": _outcome(
            "T17",
            change_context.t17_status,
            t17,
            decision=t17_decision,
            reason=(
                t17_error
                or (
                    "Existing T17 ChangeImpactAnalyzer processed the exact "
                    "verified Git source delta."
                    if t17 is not None
                    else "No validated T17 report is available."
                )
            ),
            error_type=(
                t17_error.split(":", 2)[1].strip()
                if t17_error.count(":") >= 2
                else None
            ),
        ),
        "T19": _outcome(
            "T19",
            change_context.t19_status,
            t19,
            decision=t19_decision,
            reason=(
                t19_error
                or (
                    t19.explanation
                    if t19 is not None
                    else "No validated T19 selection plan is available."
                )
            ),
            error_type=(
                t19_error.split(":", 2)[1].strip()
                if t19_error.count(":") >= 2
                else None
            ),
        ),
    }


def _evidence_outcomes(
    evidence_context: EvidenceContinuityContext,
) -> dict[str, OwnerOutcome]:
    t23 = evidence_context.t23_result
    t24 = evidence_context.t24_result

    t23_decision = (
        t23.decision.value
        if t23 is not None
        else None
    )

    t24_decision = (
        t24.decision.value
        if t24 is not None
        else None
    )

    t23_clean = (
        t23 is not None
        and t23_decision == "RESOLVED"
        and t23.selected_evidence is not None
        and not t23.missing_evidence_ids
        and not t23.conflicting_evidence
        and not t23.stale_evidence
    )

    t24_clean = (
        t24 is not None
        and t24_decision in {"RECOVERED", "READ_ONLY"}
        and t24.snapshot is not None
    )

    t23_status = evidence_context.t23_status
    if t23_status == "UNKNOWN":
        if t23 is None:
            t23_status = "UNAVAILABLE"
        else:
            t23_status = "CURRENT" if t23_clean else "PARTIAL"

    t24_status = evidence_context.t24_status
    if t24_status == "UNKNOWN":
        if t24 is not None:
            t24_status = "CURRENT" if t24_clean else "PARTIAL"
        elif t23 is None:
            t24_status = "BLOCKED"
        else:
            t24_status = "UNAVAILABLE"

    t23_reason = (
        evidence_context.t23_reason
        or (
            t23.explanation
            if t23 is not None
            else "No T23 ResolutionResult exists."
        )
    )

    t24_reason = (
        evidence_context.t24_reason
        or (
            t24.explanation
            if t24 is not None
            else "No T24 ContinuityResult exists."
        )
    )

    return {
        "T23": _outcome(
            "T23",
            t23_status,
            t23,
            decision=t23_decision,
            reason=t23_reason,
            error_type=evidence_context.t23_error_type,
        ),
        "T24": _outcome(
            "T24",
            t24_status,
            t24,
            decision=t24_decision,
            reason=t24_reason,
            error_type=evidence_context.t24_error_type,
        ),
    }


def _empty_resume(reason: str) -> ResumeContext:
    return ResumeContext(
        t12_report=None,
        t14_assessment=None,
        live_snapshot={},
        status="FAILED",
        errors=(reason,),
        t14_status="BLOCKED",
        t14_reason=(
            "T14 was not invoked because canonical state reconstruction "
            "did not complete."
        ),
        t14_error_type=None,
    )


def _empty_change(
    source_delta: SourceDelta,
    reason: str,
) -> ChangeTestContext:
    return ChangeTestContext(
        t17_report=None,
        t19_plan=None,
        source_delta=source_delta,
        t17_status="BLOCKED",
        t19_status="BLOCKED",
        errors=(reason,),
    )


def _empty_evidence(
    reason: str,
    *,
    t23_status: str = "BLOCKED",
    t23_reason: str | None = None,
    t23_error_type: str | None = None,
    t24_status: str = "BLOCKED",
    t24_reason: str | None = None,
    t24_error_type: str | None = None,
) -> EvidenceContinuityContext:
    return EvidenceContinuityContext(
        t23_result=None,
        t24_result=None,
        resolution_store=None,
        evidence_items=(),
        status="PARTIAL",
        errors=(reason,),
        t23_status=t23_status,
        t23_reason=t23_reason or reason,
        t23_error_type=t23_error_type,
        t24_status=t24_status,
        t24_reason=(
            t24_reason
            or "T24 was not invoked because its dependency was unavailable."
        ),
        t24_error_type=t24_error_type,
    )


def _build_bundle(
    context: AtlasContext,
    cache_key: str,
) -> PipelineBundle:
    outcomes: dict[str, OwnerOutcome] = {}
    errors: list[str] = []

    # Reuse the one immutable T16 snapshot already produced by the
    # generator. The integration pipeline never creates another scanner.
    t16 = context.t16_snapshot
    outcomes["T16"] = _outcome(
        "T16",
        "CURRENT" if t16 is not None else "UNAVAILABLE",
        t16,
        decision="EXISTING_T16_SNAPSHOT_REUSED",
        reason=(
            "The canonical T16 snapshot supplied by Atlas composition "
            "is reused without a second discovery scan."
        ),
    )

    # Step 1: exact Git source delta.
    try:
        source_delta = discover_source_delta(context)
        delta_status = (
            "CURRENT"
            if source_delta.status == "CURRENT"
            else "NOT_APPLICABLE"
            if source_delta.status == "NO_SOURCE_DELTA"
            else "PARTIAL"
        )
        outcomes["SOURCE_DELTA"] = _outcome(
            "T16_GIT_SOURCE_DELTA",
            delta_status,
            source_delta.to_dict(),
            decision=source_delta.status,
            reason=source_delta.reason,
        )
    except Exception as exc:
        source_delta = SourceDelta(
            status="UNKNOWN_SOURCE_DELTA_FAILURE",
            previous_source_commit_sha=None,
            current_source_commit_sha=context.source_commit_sha,
            changed_paths=(),
            deleted_paths=(),
            path_blob_shas={},
            reason=str(exc),
        )
        outcomes["SOURCE_DELTA"] = _outcome(
            "T16_GIT_SOURCE_DELTA",
            _exception_status(exc),
            error=exc,
        )
        errors.append(
            f"Source delta: {type(exc).__name__}: {exc}"
        )

    # Step 2: authoritative state/identity/architecture/gate reconstruction.
    try:
        state_context = build_state_context(context)
        outcomes.update(
            _core_outcomes(state_context)
        )

    except Exception as exc:
        reason = (
            f"State context: {type(exc).__name__}: {exc}"
        )
        errors.append(reason)

        failed_status = _exception_status(exc)

        for owner in (
            "T01", "T02", "T03", "T04", "T05",
            "T06", "T07", "T09", "T21",
        ):
            outcomes[owner] = _outcome(
                owner,
                failed_status,
                error=exc,
            )

        resume_context = _empty_resume(
            "Canonical state reconstruction failed."
        )
        change_context = _empty_change(
            source_delta,
            "T17/T19 require validated canonical state.",
        )
        evidence_context = _empty_evidence(
            "T23/T24 require validated canonical state."
        )

        outcomes.update(
            _resume_outcomes(resume_context)
        )
        outcomes.update(
            _change_outcomes(change_context)
        )
        outcomes.update(
            _evidence_outcomes(evidence_context)
        )

        return PipelineBundle(
            cache_key=cache_key,
            owner_outcomes=outcomes,
            module_results={},
            state_context=None,
            resume_context=resume_context,
            change_test_context=change_context,
            evidence_continuity_context=evidence_context,
            errors=tuple(errors),
        )

    # Step 3: T12 resume safety and T14 resume assessment.
    try:
        resume_context = build_resume_context(
            context,
            state_context,
            source_delta,
        )
        outcomes.update(
            _resume_outcomes(resume_context)
        )
        errors.extend(resume_context.errors)

    except Exception as exc:
        reason = (
            f"Resume context: {type(exc).__name__}: {exc}"
        )
        errors.append(reason)

        outcomes["T12"] = _outcome(
            "T12",
            _exception_status(exc),
            error=exc,
        )
        outcomes["T14"] = _outcome(
            "T14",
            "BLOCKED",
            reason=(
                "T14 execution did not complete because the "
                "resume context failed."
            ),
        )
        resume_context = _empty_resume(reason)

    # Step 4: T17 impact, then T19 typed test selection.
    try:
        change_context = build_change_test_context(
            context,
            state_context,
            resume_context,
            source_delta,
        )
        outcomes.update(
            _change_outcomes(change_context)
        )
        errors.extend(change_context.errors)

    except Exception as exc:
        reason = (
            f"Change/test context: {type(exc).__name__}: {exc}"
        )
        errors.append(reason)

        outcomes["T17"] = _outcome(
            "T17",
            _exception_status(exc),
            error=exc,
        )
        outcomes["T19"] = _outcome(
            "T19",
            "BLOCKED",
            reason="T19 requires a validated T17 report.",
        )
        change_context = _empty_change(
            source_delta,
            reason,
        )

    # Step 5: T23 evidence resolution, then T24 continuity recovery.
    try:
        evidence_context = build_evidence_continuity_context(
            context,
            state_context,
            resume_context,
            change_context,
        )
        outcomes.update(
            _evidence_outcomes(evidence_context)
        )
        errors.extend(evidence_context.errors)

    except Exception as exc:
        reason = (
            f"Evidence/continuity context: {type(exc).__name__}: {exc}"
        )
        errors.append(reason)

        t23_status = _exception_status(exc)

        outcomes["T23"] = _outcome(
            "T23",
            t23_status,
            error=exc,
        )
        outcomes["T24"] = _outcome(
            "T24",
            "BLOCKED",
            reason="T24 requires validated stored T23 evidence.",
        )

        evidence_context = _empty_evidence(
            reason,
            t23_status=t23_status,
            t23_reason=reason,
            t23_error_type=type(exc).__name__,
            t24_status="BLOCKED",
            t24_reason=(
                "T24 is blocked because the shared evidence/continuity "
                "context did not produce a validated T23 result."
            ),
        )

    return PipelineBundle(
        cache_key=cache_key,
        owner_outcomes=outcomes,
        module_results={},
        state_context=state_context,
        resume_context=resume_context,
        change_test_context=change_context,
        evidence_continuity_context=evidence_context,
        errors=tuple(errors),
    )


def build_integration_bundle(
    context: AtlasContext,
) -> PipelineBundle:
    """Build or reuse exactly one integration result for one source snapshot."""

    global _CACHE_KEY, _CACHE_VALUE

    if not isinstance(context, AtlasContext):
        raise TypeError(
            "ACRL integration requires the canonical AtlasContext."
        )

    context.validate()
    key = _cache_key(context)

    with _CACHE_LOCK:
        if _CACHE_KEY == key and _CACHE_VALUE is not None:
            return _CACHE_VALUE

        bundle = _build_bundle(
            context,
            key,
        )

        _CACHE_KEY = key
        _CACHE_VALUE = bundle

        return bundle


def clear_integration_cache() -> None:
    """Clear the one-entry process-local cache for deterministic tests."""

    global _CACHE_KEY, _CACHE_VALUE

    with _CACHE_LOCK:
        _CACHE_KEY = None
        _CACHE_VALUE = None


__all__ = [
    "build_integration_bundle",
    "clear_integration_cache",
]
