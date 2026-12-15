from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..contracts import AtlasContext
from .models import (
    ResumeContext,
    StateContext,
    owner_exception_status,
)
from .source_delta import SourceDelta


T14_MANIFEST_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T14_Repository_Intelligence_Context/audit_resume_manifest.json"
)


def _current_position(
    state_context: StateContext,
) -> dict[str, str]:
    return {
        "current_gate": state_context.gate.gate_id,
        "current_task": state_context.gate.current_task,
        "current_subtask": state_context.gate.current_subtask,
        "current_subtask_status": (
            state_context.gate.current_subtask_status
        ),
    }


def _t14_assessment(
    context: AtlasContext,
    state_context: StateContext,
    source_delta: SourceDelta,
) -> tuple[Any, dict[str, Any]]:
    path = Path(context.repository_root) / T14_MANIFEST_PATH

    if not path.is_file():
        raise FileNotFoundError(
            "Tracked T14 resume manifest template is unavailable."
        )

    manifest = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    if not isinstance(manifest, Mapping):
        raise ValueError(
            "T14 manifest root must be an object."
        )

    live_snapshot: dict[str, Any] = {
        "repository": context.repository,
        "branch": state_context.git_snapshot.branch,
        "head_commit_sha": state_context.git_snapshot.head_sha,
        "state_json_blob_sha": state_context.state_blob_sha,
        "working_tree_clean": (
            state_context.git_snapshot.working_tree_clean
        ),
        "changed_paths": list(source_delta.changed_paths),
        "deleted_paths": list(source_delta.deleted_paths),
        "path_blob_shas": dict(source_delta.path_blob_shas),
        "current_position": _current_position(state_context),
    }

    if source_delta.previous_source_commit_sha:
        live_snapshot["delta_base_commit_sha"] = (
            source_delta.previous_source_commit_sha
        )

    assessment = (
        state_context.owners.t14.assess_resume_manifest(
            manifest,
            live_snapshot,
        )
    )

    return assessment, live_snapshot


def build_resume_context(
    context: AtlasContext,
    state_context: StateContext,
    source_delta: SourceDelta,
) -> ResumeContext:
    errors: list[str] = []

    checkpoint = state_context.checkpoint
    execution = state_context.execution
    gate = state_context.gate
    architecture = state_context.architecture
    integrity = state_context.integrity_report
    bootstrap = state_context.bootstrap
    git = state_context.git_snapshot

    t12_request = (
        state_context.owners.t12.ResumeSafetyRequest(
            checkpoint_available=True,
            checkpoint_valid=checkpoint.verify_integrity(),
            state_available=True,
            state_valid=(
                execution.source_state_sha256
                == state_context.dna.source_state_sha256
            ),
            gate_available=True,
            gate_valid=gate.can_resume(),
            authority_valid=(
                state_context.dna.canonical_source
                == "data/state.json"
                and architecture.canonical_source
                == "data/state.json"
            ),
            integrity_valid=integrity.verified,
            architecture_stable=architecture.is_locked(),
            recovery_safe=(
                bootstrap.verify_integrity()
                and git.working_tree_clean
                and git.head_sha == context.branch_tip_sha
                and git.branch == context.branch
            ),
            state_ambiguous=False,
            state_stale=(
                not git.working_tree_clean
                or git.head_sha != context.branch_tip_sha
                or execution.source_state_sha256
                != state_context.dna.source_state_sha256
            ),
            metadata={
                "repository": context.repository,
                "branch": context.branch,
                "branch_tip_sha": context.branch_tip_sha,
                "source_commit_sha": context.source_commit_sha,
                "state_blob_sha": context.state_blob_sha,
                "checkpoint_id": checkpoint.metadata.checkpoint_id,
                "t07_bootstrap_fingerprint": bootstrap.fingerprint,
                "t09_integrity_fingerprint": (
                    state_context.integrity_snapshot.overall_fingerprint
                ),
            },
        )
    )

    t12_report = (
        state_context.owners.t12.ResumeSafetyValidator.validate(
            t12_request
        )
    )

    t14_assessment = None
    live_snapshot: dict[str, Any] = {}
    t14_status = "UNAVAILABLE"
    t14_reason = "T14 did not return a validated ResumeAssessment."
    t14_error_type: str | None = None

    try:
        t14_assessment, live_snapshot = _t14_assessment(
            context,
            state_context,
            source_delta,
        )

        decision = t14_assessment.decision.value

        t14_status = (
            "CURRENT"
            if decision == "FAST_RESUME"
            else "PARTIAL"
        )
        t14_reason = (
            t14_assessment.reason
            or f"T14 returned decision {decision}."
        )

    except Exception as exc:
        t14_status = owner_exception_status(exc)
        t14_reason = (
            f"T14 assessment failed: {type(exc).__name__}: {exc}"
        )
        t14_error_type = type(exc).__name__
        errors.append(t14_reason)

    t12_safe = (
        t12_report.decision.value == "SAFE_TO_RESUME"
        and t12_report.validated
        and not t12_report.fail_closed
    )

    # An uninitialized or invalid T14 cache cannot authorize FAST_RESUME.
    # T12 may still validate independently reconstructed live state.
    if not t12_safe:
        status = "BLOCKED"
    elif t14_status == "CURRENT":
        status = "CURRENT"
    else:
        status = "PARTIAL"

    return ResumeContext(
        t12_report=t12_report,
        t14_assessment=t14_assessment,
        live_snapshot=live_snapshot,
        status=status,
        errors=tuple(errors),
        t14_status=t14_status,
        t14_reason=t14_reason,
        t14_error_type=t14_error_type,
    )


__all__ = [
    "T14_MANIFEST_PATH",
    "build_resume_context",
]
