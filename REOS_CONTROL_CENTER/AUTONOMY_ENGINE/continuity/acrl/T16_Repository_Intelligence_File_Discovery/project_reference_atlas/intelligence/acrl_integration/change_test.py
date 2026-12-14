
from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import ChangeTestContext, OwnerOutcome, ResumeContext, StateContext
from .source_delta import SourceDelta
from ..contracts import AtlasContext


def _outcome(
    owner: str,
    status: str,
    *,
    decision: str | None = None,
    fingerprint: str | None = None,
    reason: str = "",
    error: Exception | None = None,
) -> OwnerOutcome:
    return OwnerOutcome(
        owner=owner,
        status=status,
        decision=decision,
        result_fingerprint=fingerprint,
        reason=reason or (str(error) if error else ""),
        error_type=type(error).__name__ if error else None,
    )


def _exception_status(exc: Exception) -> str:
    if isinstance(exc, (ImportError, ModuleNotFoundError)):
        return "UNAVAILABLE"
    if isinstance(exc, (TypeError, ValueError, KeyError)):
        return "MALFORMED"
    return "FAILED"


def build_change_test_context(
    context: AtlasContext,
    state_context: StateContext,
    resume_context: ResumeContext,
    source_delta: SourceDelta,
) -> ChangeTestContext:
    errors: list[str] = []

    t17_report = None
    t19_plan = None

    t17_status = "NOT_INVOKED"
    t19_status = "NOT_INVOKED"

    if source_delta.status == "NO_SOURCE_DELTA":
        return ChangeTestContext(
            t17_report=None,
            t19_plan=None,
            source_delta=source_delta,
            t17_status="NOT_APPLICABLE",
            t19_status="NOT_APPLICABLE",
            errors=(),
        )

    if source_delta.status != "CURRENT":
        reason = (
            "T17 requires a verified previous Atlas source baseline "
            "and an exact current Git diff."
        )
        return ChangeTestContext(
            t17_report=None,
            t19_plan=None,
            source_delta=source_delta,
            t17_status="UNKNOWN",
            t19_status="BLOCKED",
            errors=(reason,),
        )

    changed_paths = tuple(source_delta.changed_paths)

    if not changed_paths:
        return ChangeTestContext(
            t17_report=None,
            t19_plan=None,
            source_delta=source_delta,
            t17_status="NOT_APPLICABLE",
            t19_status="BLOCKED",
            errors=(
                "The verified source diff contains no current changed files.",
            ),
        )

    owners = state_context.owners

    # T17 is the existing canonical impact owner. Its own scanner,
    # dependency graph and security rules are not reimplemented here.
    try:
        analyzer = owners.t17.ChangeImpactAnalyzer(
            Path(context.repository_root)
        )

        t17_report = analyzer.analyze(
            changed_paths
        )

        analyzer.validate_report(t17_report)

        if tuple(t17_report.changed_paths) != changed_paths:
            raise ValueError(
                "T17 changed-path identity differs from the exact Git delta."
            )

        if (
            t17_report.state_mutated
            or t17_report.execution_authorized
        ):
            raise ValueError(
                "T17 reported an authority-boundary violation."
            )

        if t17_report.ready_for_handoff:
            t17_status = "CURRENT"
        else:
            t17_status = "PARTIAL"

    except Exception as exc:
        t17_status = _exception_status(exc)
        errors.append(
            f"T17: {type(exc).__name__}: {exc}"
        )

    if t17_report is None:
        return ChangeTestContext(
            t17_report=None,
            t19_plan=None,
            source_delta=source_delta,
            t17_status=t17_status,
            t19_status="BLOCKED",
            errors=tuple(errors),
        )

    # A blocked/protected/unknown T17 report must not be promoted
    # into an apparently safe test-selection plan.
    if not t17_report.ready_for_handoff:
        errors.append(
            "T19 was blocked because the T17 report is not ready_for_handoff."
        )
        return ChangeTestContext(
            t17_report=t17_report,
            t19_plan=None,
            source_delta=source_delta,
            t17_status=t17_status,
            t19_status="BLOCKED",
            errors=tuple(errors),
        )

    t12 = resume_context.t12_report

    if t12 is None:
        errors.append(
            "T19 requires the actual T12 ResumeSafetyReport."
        )
        return ChangeTestContext(
            t17_report=t17_report,
            t19_plan=None,
            source_delta=source_delta,
            t17_status=t17_status,
            t19_status="BLOCKED",
            errors=tuple(errors),
        )

    if (
        t12.decision.value != "SAFE_TO_RESUME"
        or not t12.validated
        or t12.fail_closed
    ):
        errors.append(
            "T19 was blocked because T12 did not authorize safe resume."
        )
        return ChangeTestContext(
            t17_report=t17_report,
            t19_plan=None,
            source_delta=source_delta,
            t17_status=t17_status,
            t19_status="BLOCKED",
            errors=tuple(errors),
        )

    # T19 accepts these exact typed owners. No dict projection or
    # manually manufactured state/impact report is accepted.
    try:
        t19_module = owners.t19
        validator = owners.t19_validation

        t19_plan = (
            t19_module.T19TestSelectionEngine().build_plan(
                repository_root=context.repository_root,
                state_snapshot=state_context.execution,
                resume_report=t12,
                impact_report=t17_report,
                failure_paths=(),
            )
        )

        validator.validate_selection_plan(t19_plan)

        if (
            t19_plan.state_fingerprint
            != state_context.execution.source_state_sha256
        ):
            raise ValueError(
                "T19 state fingerprint differs from the exact T03 state."
            )

        if t19_plan.impact_fingerprint != t17_report.fingerprint:
            raise ValueError(
                "T19 plan is not bound to the exact T17 report."
            )

        decision = t19_plan.decision.value

        if decision == "SELECT":
            t19_status = "CURRENT"
        elif decision == "FALLBACK":
            t19_status = "PARTIAL"
        elif decision in {"BLOCK", "FAIL_CLOSED"}:
            t19_status = "BLOCKED"
        else:
            raise ValueError(
                f"Unknown T19 decision: {decision}"
            )

    except Exception as exc:
        t19_status = _exception_status(exc)
        t19_plan = None
        errors.append(
            f"T19: {type(exc).__name__}: {exc}"
        )

    return ChangeTestContext(
        t17_report=t17_report,
        t19_plan=t19_plan,
        source_delta=source_delta,
        t17_status=t17_status,
        t19_status=t19_status,
        errors=tuple(errors),
    )


__all__ = ["build_change_test_context"]
