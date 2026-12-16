
from __future__ import annotations

import hashlib
import json
from typing import Any

from ..contracts import AtlasContext
from .models import (
    ChangeTestContext,
    EvidenceContinuityContext,
    ResumeContext,
    StateContext,
    owner_exception_status,
)


PROJECT_ID = "HOMIO/REOS"
T23_SUBJECT = f"continuity:{PROJECT_ID}"


def _json_fingerprint(value: Any) -> str:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        value = value.to_dict()

    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def _owner_payload(value: Any) -> dict[str, Any]:
    if hasattr(value, "to_dict") and callable(value.to_dict):
        result = value.to_dict()
    else:
        raise TypeError(
            f"Canonical owner to_dict() missing: {type(value).__name__}"
        )

    if not isinstance(result, dict):
        raise TypeError(
            "Canonical owner to_dict() must return a dictionary."
        )

    return result


def _decision_value(value: Any) -> str | None:
    decision = getattr(value, "decision", None)
    result = getattr(decision, "value", decision)
    return result if isinstance(result, str) else None


def _t12_is_current(value: Any) -> bool:
    return (
        value is not None
        and getattr(value, "validated", False) is True
        and getattr(value, "fail_closed", True) is False
        and _decision_value(value) == "SAFE_TO_RESUME"
    )


def _t14_is_current(value: Any) -> bool:
    # A typed assessment is not automatically a valid fast-resume result.
    # INVALID_MANIFEST and audit-required decisions remain non-current.
    return (
        value is not None
        and _decision_value(value) == "FAST_RESUME"
    )


def _t17_is_current(value: Any) -> bool:
    return (
        value is not None
        and getattr(value, "ready_for_handoff", False) is True
        and getattr(value, "state_mutated", True) is False
        and getattr(value, "execution_authorized", True) is False
    )


def _t19_is_current(value: Any) -> bool:
    return (
        value is not None
        and _decision_value(value) == "SELECT"
    )


def _t23_request_scope(
    evidence_items: tuple[Any, ...],
) -> tuple[Any, ...]:
    """Match T23's request scope to its canonical-selection policy.

    T23 registers every reference, but when canonical evidence exists its
    resolver deliberately restricts selectable candidates to canonical
    references. Requesting non-canonical IDs as mandatory T24 evidence
    would make T24's exact T23 binding check fail.

    Keep every reference registered and reported. Restrict only the
    resolution request to the canonical references when they exist.
    """

    canonical = tuple(
        item
        for item in evidence_items
        if item.canonical
    )

    return canonical if canonical else evidence_items


def _t24_request_scope(
    evidence_items: tuple[Any, ...],
    resolution_request: Any,
) -> tuple[Any, ...]:
    """Return exactly the references named by the T23 resolution request."""

    requested_ids = tuple(resolution_request.evidence_ids)

    if not requested_ids:
        raise ValueError(
            "T24 cannot receive an empty T23 evidence request."
        )

    by_id: dict[str, Any] = {}

    for item in evidence_items:
        evidence_id = item.evidence_id

        if evidence_id in by_id:
            raise ValueError(
                f"Duplicate T23 evidence reference: {evidence_id}"
            )

        by_id[evidence_id] = item

    missing = tuple(
        evidence_id
        for evidence_id in requested_ids
        if evidence_id not in by_id
    )

    if missing:
        raise ValueError(
            "T24 request references are missing from the exact T23 "
            "evidence collection: "
            + ", ".join(missing)
        )

    return tuple(
        by_id[evidence_id]
        for evidence_id in requested_ids
    )


def _evidence_reference(
    *,
    models: Any,
    owner: str,
    source_name: str,
    evidence_type: Any,
    authority: Any,
    value: Any,
    sequence: int,
    current: bool,
    canonical: bool = False,
) -> Any:
    # Even an unavailable result gets an explicit deterministic UNKNOWN
    # reference. No absent owner is silently represented as success.
    content = (
        _owner_payload(value)
        if value is not None
        else {
            "owner": owner,
            "status": "UNKNOWN",
            "reason": "Required current owner result is unavailable.",
        }
    )

    content_fingerprint = _json_fingerprint(content)

    evidence_id = (
        f"atlas:{owner.lower()}:"
        f"{content_fingerprint[:32]}"
    )

    return models.EvidenceReference(
        evidence_id=evidence_id,
        subject=T23_SUBJECT,
        evidence_type=evidence_type,
        authority=authority,
        status=(
            models.EvidenceStatus.CURRENT
            if current and value is not None
            else models.EvidenceStatus.UNKNOWN
        ),
        source_layer=owner,
        source_name=source_name,
        content_fingerprint=content_fingerprint,
        sequence=sequence,
        immutable=True,
        canonical=canonical,
    )


def _build_t23(
    context: AtlasContext,
    state_context: StateContext,
    resume_context: ResumeContext,
    change_context: ChangeTestContext,
) -> tuple[Any, tuple[Any, ...], Any, Any]:
    owners = state_context.owners

    models = owners.t23_models
    registry = owners.t23_registry.EvidenceRegistry()
    store = owners.t23_store.ResolutionStore()

    evidence_items: list[Any] = []

    t12 = resume_context.t12_report
    t14 = resume_context.t14_assessment
    t17 = change_context.t17_report
    t19 = change_context.t19_plan

    values = (
        (
            "T03",
            "T03_State_Reconstruction",
            models.EvidenceType.STATE,
            models.EvidenceAuthority.CANONICAL_STATE,
            state_context.execution,
            True,
        ),
        (
            "T06",
            "T06_Checkpoint_Engine",
            models.EvidenceType.CHECKPOINT,
            models.EvidenceAuthority.EXECUTION_CHECKPOINT,
            state_context.checkpoint,
            state_context.checkpoint.verify_integrity(),
        ),
        (
            "T07",
            "T07_New_Chat_Bootstrap",
            models.EvidenceType.GENERAL,
            models.EvidenceAuthority.GENERAL_EVIDENCE,
            state_context.bootstrap,
            state_context.bootstrap.verify_integrity(),
        ),
        (
            "T09",
            "T09_State_Fingerprint",
            models.EvidenceType.STATE,
            models.EvidenceAuthority.RESUME_SAFETY,
            state_context.integrity_report,
            state_context.integrity_report.verified,
        ),
        (
            "T12",
            "T12_Resume_Safety_Validation",
            models.EvidenceType.RESUME,
            models.EvidenceAuthority.RESUME_SAFETY,
            t12,
            _t12_is_current(t12),
        ),
        (
            "T14",
            "T14_Repository_Intelligence_Context",
            models.EvidenceType.GENERAL,
            models.EvidenceAuthority.GENERAL_EVIDENCE,
            t14,
            _t14_is_current(t14),
        ),
        (
            "T17",
            "T17_Change_Impact_Dependency_Analysis",
            models.EvidenceType.IMPACT,
            models.EvidenceAuthority.CHANGE_IMPACT,
            t17,
            _t17_is_current(t17),
        ),
        (
            "T19",
            "T19_Intelligent_Test_Selection_Failure_Diagnosis",
            models.EvidenceType.DIAGNOSIS,
            models.EvidenceAuthority.TEST_DIAGNOSIS,
            t19,
            _t19_is_current(t19),
        ),
        (
            "T21",
            "T21_Git_Repository_Read_Write_Coordination",
            models.EvidenceType.GIT,
            models.EvidenceAuthority.GIT_TRANSACTION,
            state_context.git_snapshot,
            (
                state_context.git_snapshot.working_tree_clean
                and state_context.git_snapshot.branch == context.branch
                and state_context.git_snapshot.head_sha
                == context.branch_tip_sha
            ),
        ),
    )

    for sequence, (
        owner,
        source_name,
        evidence_type,
        authority,
        value,
        current,
    ) in enumerate(values, start=1):
        evidence_items.append(
            _evidence_reference(
                models=models,
                owner=owner,
                source_name=source_name,
                evidence_type=evidence_type,
                authority=authority,
                value=value,
                sequence=sequence,
                current=current,
                canonical=(owner == "T03"),
            )
        )

    references = tuple(evidence_items)

    # The complete reference set is still registered and returned to Atlas.
    # Only the request scope follows T23's canonical-selection contract.
    request_scope = _t23_request_scope(references)

    request = models.ResolutionRequest(
        resolution_id=(
            "ATLAS-T23-"
            + context.source_snapshot_fingerprint[:32]
        ),
        subject=T23_SUBJECT,
        evidence_ids=tuple(
            item.evidence_id
            for item in request_scope
        ),
        require_current=True,
        require_canonical_when_available=True,
    )

    # These are instances of the EXISTING T23 owner classes, not a new
    # Atlas registry or database.
    result = owners.t23_coordinator.resolve_evidence(
        request=request,
        evidence_references=references,
        registry=registry,
        store=store,
    )

    if not isinstance(result, models.ResolutionResult):
        raise TypeError(
            "T23 did not return the canonical ResolutionResult."
        )

    if result.resolution_id != request.resolution_id:
        raise ValueError(
            "T23 resolution ID differs from the exact request."
        )

    if result.subject != T23_SUBJECT:
        raise ValueError(
            "T23 resolution subject differs from the continuity scope."
        )

    if (
        result.decision is models.ResolutionDecision.RESOLVED
        and store.get(request.resolution_id) is None
    ):
        raise ValueError(
            "T23 reported RESOLVED without an exact stored readback."
        )

    return result, references, request, store


def _build_t24(
    context: AtlasContext,
    state_context: StateContext,
    evidence_items: tuple[Any, ...],
    resolution_request: Any,
    resolution_store: Any,
) -> Any:
    owners = state_context.owners
    models = owners.t24_models

    # T24 must receive the exact evidence scope that T23 resolved.
    # This prevents non-candidate IDs from being presented as T23 evidence.
    request_scope = _t24_request_scope(
        evidence_items,
        resolution_request,
    )

    continuity_evidence = tuple(
        models.ContinuityEvidence(
            evidence_id=item.evidence_id,
            subject=item.subject,
            source_layer=item.source_layer,
            source_name=item.source_name,
            status=(
                models.ContinuityStatus.CURRENT
                if item.status.value == "CURRENT"
                else models.ContinuityStatus.UNKNOWN
                if item.status.value == "UNKNOWN"
                else models.ContinuityStatus.STALE
            ),
            content_fingerprint=item.content_fingerprint,
            sequence=item.sequence,
            canonical=item.canonical,
            immutable=item.immutable,
        )
        for item in request_scope
    )

    gate = state_context.gate
    execution = state_context.execution

    project_fingerprint = state_context.project_fingerprint
    state_fingerprint = state_context.state_fingerprint

    branch = state_context.git_snapshot.branch
    commit_sha = state_context.git_snapshot.head_sha

    if branch != context.branch or commit_sha != context.branch_tip_sha:
        raise ValueError(
            "T21 branch/HEAD changed before T24 recovery."
        )

    recovery_nonce = hashlib.sha256(
        (
            context.source_snapshot_fingerprint
            + project_fingerprint
            + state_fingerprint
            + commit_sha
        ).encode("utf-8")
    ).hexdigest()

    recovery_request = models.ContinuityRequest(
        recovery_id="ATLAS-T24-" + recovery_nonce[:32],
        project_id=PROJECT_ID,
        source_resolution_id=resolution_request.resolution_id,
        expected_project_fingerprint=project_fingerprint,
        expected_state_fingerprint=state_fingerprint,
        expected_branch=branch,
        expected_commit_sha=commit_sha,
        evidence_ids=tuple(
            item.evidence_id
            for item in continuity_evidence
        ),
        execution_checkpoint_id=(
            state_context.checkpoint.metadata.checkpoint_id
        ),
        execution_checkpoint_fingerprint=(
            state_context.checkpoint.checkpoint_fingerprint
        ),
        recovery_nonce=recovery_nonce,
    )

    project_context = {
        "project_fingerprint": project_fingerprint,
        "state_fingerprint": state_fingerprint,
        "branch": branch,
        "commit_sha": commit_sha,
        "phase": execution.phase,
        "gate_id": gate.gate_id,
        "gate_status": gate.gate_status,
        "current_task": gate.current_task,
        "current_subtask": gate.current_subtask,
        "current_subtask_status": gate.current_subtask_status,
        "completed_subtasks": gate.completed_subtasks,
        "pending_subtasks": gate.pending_subtasks,
        "provenance": {
            "authority": "REOS_CONTROL_CENTER",
            "state_path": "REOS_CONTROL_CENTER/data/state.json",
            "project_fingerprint_source_layer": "T03",
            "state_fingerprint_source_layer": "T09",
            "branch_source_layer": "T21",
            "commit_sha_source_layer": "T21",
            "source_resolution_id": resolution_request.resolution_id,
            "evidence_ids": recovery_request.evidence_ids,
        },
    }

    continuity_store = owners.t24_store.ContinuityStore()

    result = owners.t24_coordinator.recover_continuity(
        request=recovery_request,
        evidence_items=continuity_evidence,
        store=continuity_store,
        project_context=project_context,
        source_resolution_store=resolution_store,
    )

    if not isinstance(result, models.ContinuityResult):
        raise TypeError(
            "T24 did not return the canonical ContinuityResult."
        )

    if result.recovery_id != recovery_request.recovery_id:
        raise ValueError(
            "T24 recovery ID differs from the exact request."
        )

    return result


def _t23_is_clean(result: Any) -> bool:
    return (
        result is not None
        and result.decision.value == "RESOLVED"
        and result.selected_evidence is not None
        and not result.missing_evidence_ids
        and not result.conflicting_evidence
        and not result.stale_evidence
    )


def _t24_is_clean(result: Any) -> bool:
    return (
        result is not None
        and result.decision.value in {"RECOVERED", "READ_ONLY"}
        and result.snapshot is not None
    )


def build_evidence_continuity_context(
    context: AtlasContext,
    state_context: StateContext,
    resume_context: ResumeContext,
    change_context: ChangeTestContext,
) -> EvidenceContinuityContext:
    errors: list[str] = []

    try:
        t23_result, evidence_items, request, store = _build_t23(
            context,
            state_context,
            resume_context,
            change_context,
        )

    except Exception as exc:
        t23_status = owner_exception_status(exc)
        t23_reason = (
            f"T23 integration failed: {type(exc).__name__}: {exc}"
        )
        t24_reason = (
            "T24 is BLOCKED because T23 did not return a validated "
            "evidence resolution."
        )

        return EvidenceContinuityContext(
            t23_result=None,
            t24_result=None,
            resolution_store=None,
            evidence_items=(),
            status="PARTIAL",
            errors=(t23_reason, t24_reason),
            t23_status=t23_status,
            t23_reason=t23_reason,
            t23_error_type=type(exc).__name__,
            t24_status="BLOCKED",
            t24_reason=t24_reason,
            t24_error_type=None,
        )

    t23_clean = _t23_is_clean(t23_result)
    t23_status = "CURRENT" if t23_clean else "PARTIAL"
    t23_reason = (
        t23_result.explanation
        or (
            "T23 returned a validated current evidence resolution."
            if t23_clean
            else "T23 returned a valid but incomplete evidence resolution."
        )
    )

    if not t23_clean:
        errors.append(
            "T23 did not provide a clean current evidence resolution."
        )

    try:
        t24_result = _build_t24(
            context,
            state_context,
            evidence_items,
            request,
            store,
        )

    except Exception as exc:
        t24_status = owner_exception_status(exc)
        t24_reason = (
            f"T24 integration failed: {type(exc).__name__}: {exc}"
        )
        errors.append(t24_reason)

        return EvidenceContinuityContext(
            t23_result=t23_result,
            t24_result=None,
            resolution_store=store,
            evidence_items=evidence_items,
            status="PARTIAL",
            errors=tuple(errors),
            t23_status=t23_status,
            t23_reason=t23_reason,
            t23_error_type=None,
            t24_status=t24_status,
            t24_reason=t24_reason,
            t24_error_type=type(exc).__name__,
        )

    t24_clean = _t24_is_clean(t24_result)
    t24_status = "CURRENT" if t24_clean else "PARTIAL"
    t24_reason = (
        t24_result.explanation
        or (
            "T24 returned a validated continuity snapshot."
            if t24_clean
            else "T24 returned a valid but incomplete continuity result."
        )
    )

    if not t24_clean:
        errors.append(
            "T24 did not provide a recovered current continuity snapshot."
        )

    overall_status = (
        "CURRENT"
        if t23_clean and t24_clean
        else "PARTIAL"
    )

    return EvidenceContinuityContext(
        t23_result=t23_result,
        t24_result=t24_result,
        resolution_store=store,
        evidence_items=evidence_items,
        status=overall_status,
        errors=tuple(errors),
        t23_status=t23_status,
        t23_reason=t23_reason,
        t23_error_type=None,
        t24_status=t24_status,
        t24_reason=t24_reason,
        t24_error_type=None,
    )


__all__ = [
    "build_evidence_continuity_context",
]
