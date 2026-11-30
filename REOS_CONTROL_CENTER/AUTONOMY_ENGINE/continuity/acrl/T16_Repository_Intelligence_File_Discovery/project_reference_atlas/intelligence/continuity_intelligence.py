"""Continuity evidence adapter with exact T07/T14/T24 owner-type checks."""
from __future__ import annotations

import hashlib
import importlib
import re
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

ACRL_ROOT = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"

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

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = item

    return result


def _load_owner_types(root: Any) -> dict[str, type]:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    t07 = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T07_New_Chat_Bootstrap.new_chat_bootstrap"
    )
    t14 = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T14_Repository_Intelligence_Context.audit_resume_manifest"
    )
    t24 = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T24_Cross_Chat_Continuity_Recovery_Engine.continuity_models"
    )

    return {
        "BootstrapContext": t07.BootstrapContext,
        "ResumeAssessment": t14.ResumeAssessment,
        "ContinuityResult": t24.ContinuityResult,
    }


def _to_dict(value: Any, owner_name: str) -> dict[str, Any]:
    to_dict = getattr(value, "to_dict", None)
    if not callable(to_dict):
        raise TypeError(
            f"{owner_name} result does not expose its canonical to_dict()."
        )

    result = to_dict()
    if not isinstance(result, Mapping):
        raise TypeError(
            f"{owner_name}.to_dict() must return a mapping."
        )

    return dict(result)


def build_continuity_intelligence(
    context: AtlasContext,
    *,
    bootstrap_result: Any | None = None,
    resume_assessment: Any | None = None,
    continuity_result: Any | None = None,
) -> ModuleResult:
    """Accept only exact existing owner outputs with intact provenance."""
    entries = _entry_map(context)
    sources: list[SourceReference] = []
    owner_availability: list[dict[str, Any]] = []

    for relative_path, authority in OWNER_FILES:
        path = f"{ACRL_ROOT}/{relative_path}"
        entry = entries.get(path)

        owner_availability.append({
            "path": path,
            "available_in_source_tree": entry is not None,
            "blob_sha": entry.get("object_sha") if entry else None,
            "authority": authority,
        })

        if entry is not None:
            sources.append(SourceReference(
                path=path,
                blob_sha=str(entry.get("object_sha", "")),
                source_commit_sha=context.source_commit_sha,
                authority=authority,
            ))

    supplied = {
        "bootstrap": bootstrap_result,
        "resume_assessment": resume_assessment,
        "continuity_result": continuity_result,
    }

    supplied_count = sum(value is not None for value in supplied.values())
    output: dict[str, Any] = {
        "bootstrap": None,
        "resume_assessment": None,
        "continuity_result": None,
    }
    errors: list[str] = []
    warnings: list[str] = []

    if supplied_count == 0:
        status = ModuleStatus.UNKNOWN
        warnings.append(
            "No actual T07, T14 or T24 owner result objects were supplied."
        )
    else:
        try:
            owners = _load_owner_types(context.repository_root)

            if bootstrap_result is not None:
                if not isinstance(
                    bootstrap_result,
                    owners["BootstrapContext"],
                ):
                    raise TypeError(
                        "T07 result must be the existing BootstrapContext type."
                    )
                if not bootstrap_result.verify_integrity():
                    raise ValueError(
                        "T07 BootstrapContext integrity verification failed."
                    )
                output["bootstrap"] = _to_dict(
                    bootstrap_result,
                    "T07 BootstrapContext",
                )

            if resume_assessment is not None:
                if not isinstance(
                    resume_assessment,
                    owners["ResumeAssessment"],
                ):
                    raise TypeError(
                        "T14 result must be the existing ResumeAssessment type."
                    )
                output["resume_assessment"] = _to_dict(
                    resume_assessment,
                    "T14 ResumeAssessment",
                )

            if continuity_result is not None:
                if not isinstance(
                    continuity_result,
                    owners["ContinuityResult"],
                ):
                    raise TypeError(
                        "T24 result must be the existing ContinuityResult type."
                    )

                if not _SHA256_RE.fullmatch(
                    str(continuity_result.request_fingerprint)
                ):
                    raise ValueError(
                        "T24 request fingerprint is invalid."
                    )
                if not _SHA256_RE.fullmatch(
                    str(continuity_result.recovery_fingerprint)
                ):
                    raise ValueError(
                        "T24 recovery fingerprint is invalid."
                    )

                if (
                    getattr(continuity_result.decision, "value", None)
                    == "RECOVERED"
                    and continuity_result.snapshot is None
                ):
                    raise ValueError(
                        "T24 RECOVERED result has no continuity snapshot."
                    )

                output["continuity_result"] = _to_dict(
                    continuity_result,
                    "T24 ContinuityResult",
                )

            status = (
                ModuleStatus.PARTIAL
                if supplied_count < 3
                else ModuleStatus.PARTIAL
            )

        except Exception as exc:
            status = ModuleStatus.FAILED
            errors.append(
                f"Continuity owner validation failed: {type(exc).__name__}: {exc}"
            )

    data = {
        "existing_owner_availability": owner_availability,
        "validated_results": output,
        "supplied_owner_result_count": supplied_count,
        "required_owner_result_count": 3,
        "new_chat_resume_acceptance": (
            "UNKNOWN_REQUIRES_REAL_CONNECTED_GITHUB_READER_AND_NEW_CHAT_TEST"
        ),
        "t07_bootstrap_integrity_checked": (
            bootstrap_result is not None
            and not errors
        ),
        "t14_resume_assessment_type_checked": (
            resume_assessment is not None
            and not errors
        ),
        "t24_result_type_and_fingerprints_checked": (
            continuity_result is not None
            and not errors
        ),
        "arbitrary_to_dict_object_accepted_as_owner": False,
        "atlas_created_checkpoint_or_resume_state": False,
    }

    return make_module_result(
        "continuity_intelligence",
        status,
        records=(data,),
        findings=(
            "T07 BootstrapContext, T14 ResumeAssessment and T24 ContinuityResult are checked against their exact existing owner types.",
            "A valid owner result is not proof of actual ChatGPT new-chat retrieval.",
            "Atlas does not create checkpoints, continuity stores or resume caches.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "bootstrap_supplied": bootstrap_result is not None,
            "resume_assessment_supplied": resume_assessment is not None,
            "continuity_result_supplied": continuity_result is not None,
        },
        errors=tuple(errors),
        metrics={
            "continuity_owner_files_found": sum(
                item["available_in_source_tree"]
                for item in owner_availability
            ),
            "continuity_results_supplied": supplied_count,
        },
    )


__all__ = ["build_continuity_intelligence"]
