"""Change-impact adapter over existing T17; never fabricates a baseline."""
from __future__ import annotations

import importlib
import sys
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

T17_PACKAGE = (
    "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
    "T17_Change_Impact_Dependency_Analysis"
)


def _entries(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for entry in context.tracked_entries:
        path = normalize_repo_path(str(entry.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = entry
    return result


def _load_t17_report_type(root: Any) -> type:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    module = importlib.import_module(T17_PACKAGE + ".impact_models")
    report_type = getattr(module, "ChangeImpactReport", None)

    if not isinstance(report_type, type):
        raise ImportError("Existing T17 ChangeImpactReport is unavailable")

    return report_type


def build_change_impact_intelligence(
    context: AtlasContext,
    *,
    changed_paths: Sequence[str] = (),
    deleted_paths: Sequence[str] = (),
    impact_report: Any | None = None,
) -> ModuleResult:
    """Accept only an existing T17 report or explicitly supplied change inputs.

    The Atlas generator does not infer a base commit or label the current
    repository as changed/unchanged without a verified previous baseline.
    """
    entries = _entries(context)
    changed: list[str] = []
    deleted: list[str] = []
    errors: list[str] = []

    for value in changed_paths:
        try:
            changed.append(normalize_repo_path(value))
        except ValueError:
            errors.append("One or more changed paths are invalid.")

    for value in deleted_paths:
        try:
            deleted.append(normalize_repo_path(value))
        except ValueError:
            errors.append("One or more deleted paths are invalid.")

    changed = sorted(set(changed), key=str.casefold)
    deleted = sorted(set(deleted), key=str.casefold)

    report_payload: dict[str, Any] | None = None
    report_status = "UNKNOWN_NO_VERIFIED_CHANGE_BASELINE"

    if impact_report is not None:
        expected = _load_t17_report_type(context.repository_root)
        if not isinstance(impact_report, expected):
            errors.append(
                "Supplied change-impact report is not the existing T17 report type."
            )
            report_status = "REJECTED_INVALID_T17_REPORT"
        else:
            if not hasattr(impact_report, "to_dict"):
                errors.append("T17 report does not expose canonical to_dict().")
                report_status = "REJECTED_INVALID_T17_REPORT"
            else:
                report_payload = impact_report.to_dict()
                report_status = "EXISTING_T17_REPORT_ACCEPTED"
    elif changed or deleted:
        report_status = "UNKNOWN_T17_REPORT_NOT_SUPPLIED"
    else:
        report_status = "UNKNOWN_BASELINE_AND_CHANGED_PATHS_NOT_SUPPLIED"

    records = {
        "source_owner": "T17_Change_Impact_Dependency_Analysis",
        "status": report_status,
        "current_source_commit_sha": context.source_commit_sha,
        "previous_baseline_sha": None,
        "previous_baseline_verified": False,
        "changed_paths": changed,
        "deleted_paths": deleted,
        "unknown_changed_paths": [
            path for path in changed
            if path not in entries
        ],
        "deleted_paths_not_replaced_by_guesses": True,
        "impact_report": report_payload,
        "t17_engine_invoked_by_atlas": False,
    }

    sources: list[SourceReference] = []
    owner_path = (
        "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        "T17_Change_Impact_Dependency_Analysis/impact_models.py"
    )
    owner_entry = entries.get(owner_path)

    if owner_entry:
        sources.append(SourceReference(
            path=owner_path,
            blob_sha=str(owner_entry.get("object_sha", "")),
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_T17_CHANGE_IMPACT_REPORT_OWNER",
        ))

    status = (
        ModuleStatus.FAILED
        if errors
        else ModuleStatus.PARTIAL
        if report_status != "EXISTING_T17_REPORT_ACCEPTED"
        else ModuleStatus.CURRENT
    )

    return make_module_result(
        "change_impact_intelligence",
        status,
        records=(records,),
        findings=(
            "No change impact is marked current without an exact previous baseline or an existing validated T17 report.",
            "T17 engine is not invoked by this adapter, avoiding a second repository scan during Atlas generation.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "changed_paths": changed,
            "deleted_paths": deleted,
        },
        errors=tuple(errors),
        metrics={
            "changed_path_count": len(changed),
            "deleted_path_count": len(deleted),
            "unknown_changed_path_count": len(records["unknown_changed_paths"]),
            "t17_engine_invoked": False,
        },
    )


__all__ = ["build_change_impact_intelligence"]
