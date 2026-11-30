"""Continuity evidence adapter reusing existing T07, T14, T23 and T24 owners."""
from __future__ import annotations

import importlib
import sys
from typing import Any, Mapping

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

ACRL_ROOT = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"
)

OWNER_FILES = (
    (
        "T07_New_Chat_Bootstrap/new_chat_bootstrap.py",
        "EXISTING_T07_NEW_CHAT_BOOTSTRAP_OWNER",
    ),
    (
        "T14_Repository_Intelligence_Context/repository_context.py",
        "EXISTING_T14_REPOSITORY_CONTEXT_OWNER",
    ),
    (
        "T14_Repository_Intelligence_Context/audit_resume_manifest.py",
        "EXISTING_T14_RESUME_MANIFEST_AUDIT_OWNER",
    ),
    (
        "T23_Reference_Evidence_Resolution_Engine/resolution_store.py",
        "EXISTING_T23_VERIFIED_EVIDENCE_STORE_OWNER",
    ),
    (
        "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_coordinator.py",
        "EXISTING_T24_CONTINUITY_RECOVERY_OWNER",
    ),
)


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = item
    return result


def build_continuity_intelligence(
    context: AtlasContext,
    *,
    bootstrap_result: Any | None = None,
    resume_assessment: Any | None = None,
    continuity_result: Any | None = None,
) -> ModuleResult:
    """Retain real resume results; never manufacture T07/T14/T24 inputs."""
    entries = _entry_map(context)
    sources: list[SourceReference] = []
    owner_availability: list[dict[str, Any]] = []

    for relative, authority in OWNER_FILES:
        path = f"{ACRL_ROOT}/{relative}"
        entry = entries.get(path)
        available = entry is not None

        owner_availability.append({
            "path": path,
            "available_in_source_tree": available,
            "blob_sha": entry.get("object_sha") if entry else None,
            "authority": authority,
        })

        if entry:
            sources.append(SourceReference(
                path=path,
                blob_sha=str(entry.get("object_sha", "")),
                source_commit_sha=context.source_commit_sha,
                authority=authority,
            ))

    result_payload: dict[str, Any] = {
        "bootstrap": None,
        "resume_assessment": None,
        "cross_chat_continuity": None,
    }
    validation_errors: list[str] = []

    # Accept only existing result objects with a canonical serialization method.
    for name, value in (
        ("bootstrap", bootstrap_result),
        ("resume_assessment", resume_assessment),
        ("cross_chat_continuity", continuity_result),
    ):
        if value is None:
            continue
        to_dict = getattr(value, "to_dict", None)
        if not callable(to_dict):
            validation_errors.append(
                f"{name} was supplied without the owner's canonical to_dict()."
            )
            continue
        try:
            result_payload[name] = to_dict()
        except Exception as exc:
            validation_errors.append(
                f"{name} serialization failed: {type(exc).__name__}."
            )

    supplied_count = sum(
        value is not None
        for value in (
            bootstrap_result,
            resume_assessment,
            continuity_result,
        )
    )

    if validation_errors:
        status = ModuleStatus.FAILED
    elif supplied_count == 3:
        status = ModuleStatus.CURRENT
    else:
        status = ModuleStatus.UNKNOWN

    data = {
        "owner_availability": owner_availability,
        "results": result_payload,
        "supplied_result_count": supplied_count,
        "required_result_count": 3,
        "new_chat_resume_acceptance": (
            "UNKNOWN_REQUIRES_REAL_CONNECTED_GITHUB_READER_AND_NEW_CHAT_TEST"
        ),
        "caller_claims_are_not_authority": True,
        "atlas_created_checkpoint_or_resume_state": False,
    }

    findings = (
        "T07, T14, T23 and T24 remain the existing continuity and recovery owners.",
        "No new checkpoint, resume cache, or cross-chat authority is created by Atlas.",
    )

    return make_module_result(
        "continuity_intelligence",
        status,
        records=(data,),
        findings=findings,
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "bootstrap_supplied": bootstrap_result is not None,
            "resume_assessment_supplied": resume_assessment is not None,
            "continuity_result_supplied": continuity_result is not None,
        },
        errors=tuple(validation_errors),
        metrics={
            "continuity_owner_files_found": sum(
                item["available_in_source_tree"] for item in owner_availability
            ),
            "continuity_results_supplied": supplied_count,
        },
    )


__all__ = ["build_continuity_intelligence"]
