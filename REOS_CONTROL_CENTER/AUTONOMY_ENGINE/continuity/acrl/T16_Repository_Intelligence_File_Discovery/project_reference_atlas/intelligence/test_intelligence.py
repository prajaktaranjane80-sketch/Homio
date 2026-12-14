
"""T16 test inventory and canonical T19 selection integration.

Inventory comes only from the existing immutable T16 snapshot. Selection
comes only from the shared T19 result. This adapter never scans or runs tests.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
    normalize_repo_path,
    source_ref_from_entry,
)
from .acrl_integration import build_integration_bundle
from .acrl_integration.owner_loader import source_references


T16_REPOSITORY_OWNER_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/repository_intelligence.py"
)

TEST_SELECTION_OWNER = (
    "T19_Intelligent_Test_Selection_Failure_Diagnosis"
)

_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _enum_value(value: Any) -> str:
    raw = getattr(value, "value", value)
    return raw if isinstance(raw, str) else str(raw)


def _tracked_entry_map(
    context: AtlasContext,
) -> dict[str, Mapping[str, Any]]:
    entries: dict[str, Mapping[str, Any]] = {}

    for entry in context.tracked_entries:
        path = normalize_repo_path(
            str(entry.get("path", ""))
        )

        if path in entries:
            raise ValueError(
                f"Duplicate tracked Git path: {path}"
            )

        entries[path] = entry

    return entries


def _unknown_result(
    context: AtlasContext,
    reason: str,
) -> ModuleResult:
    data = {
        "inventory": {
            "status": "UNKNOWN_T16_TEST_INVENTORY_UNAVAILABLE",
            "owner": "EXISTING_T16_RepositorySnapshot.test_files",
            "owner_source_path": T16_REPOSITORY_OWNER_PATH,
            "test_file_count": None,
            "test_files": [],
            "git_blob_match_count": 0,
            "unmatched_t16_paths": [],
            "metadata_only": True,
            "test_execution_proven": False,
            "reason": reason,
        },
        "selection": {
            "status": "UNKNOWN",
            "owner": TEST_SELECTION_OWNER,
            "selection_invoked": False,
            "selected_test_paths": [],
            "test_execution_performed": False,
            "reason": "T16 inventory is unavailable.",
        },
    }

    return make_module_result(
        "test_intelligence",
        ModuleStatus.UNKNOWN,
        records=(data,),
        findings=(
            "No second test inventory scanner was created.",
            "Missing T16 inventory is UNKNOWN, not an empty successful result.",
            "No test selection or execution is claimed.",
        ),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16_snapshot_fingerprint": getattr(
                context.t16_snapshot,
                "fingerprint",
                None,
            ),
        },
        errors=(reason,),
        metrics={
            "t16_test_inventory_available": False,
            "t16_test_file_count": "UNKNOWN",
            "t19_selection_invoked": False,
            "test_execution_performed": False,
        },
    )


def build_test_intelligence(
    context: AtlasContext,
) -> ModuleResult:
    # This is the first adapter called by the existing generator.
    # It builds the exact-snapshot pipeline; subsequent adapters reuse it.
    bundle = build_integration_bundle(context)

    snapshot = context.t16_snapshot

    try:
        raw_test_files = getattr(snapshot, "test_files", None)
    except Exception as exc:
        return _unknown_result(
            context,
            f"T16 test_files could not be read: {type(exc).__name__}",
        )

    if not isinstance(raw_test_files, (tuple, list)):
        return _unknown_result(
            context,
            "The supplied T16 snapshot has no canonical test_files collection.",
        )

    entries = _tracked_entry_map(context)

    test_records: list[dict[str, Any]] = []
    unmatched: list[str] = []
    errors: list[str] = []
    seen: set[str] = set()

    for test_file in raw_test_files:
        raw_path = getattr(test_file, "relative_path", None)

        if not isinstance(raw_path, str) or not raw_path:
            errors.append(
                "T16 returned a test entry without a valid relative_path."
            )
            continue

        try:
            path = normalize_repo_path(raw_path)
        except Exception:
            errors.append(
                "T16 returned an unsafe test-file path."
            )
            continue

        if path in seen:
            errors.append(
                f"T16 returned a duplicate test path: {path}"
            )
            continue

        seen.add(path)

        source_kind = _enum_value(
            getattr(test_file, "source_kind", "UNKNOWN")
        )

        if source_kind != "TEST":
            errors.append(
                f"T16 test entry has non-TEST classification: {path}"
            )

        entry = entries.get(path)
        git_blob_sha = None

        if entry is None:
            unmatched.append(path)
            errors.append(
                f"T16 test path is absent from the exact Git tree: {path}"
            )
        else:
            object_sha = str(entry.get("object_sha", ""))

            regular_blob = (
                entry.get("mode") in {"100644", "100755"}
                and entry.get("object_type") == "blob"
                and entry.get("is_symlink") is not True
                and entry.get("is_submodule") is not True
                and _SHA1.fullmatch(object_sha) is not None
            )

            if regular_blob:
                git_blob_sha = object_sha
            else:
                unmatched.append(path)
                errors.append(
                    f"T16 test path is not an exact regular Git blob: {path}"
                )

        t16_sha256 = str(
            getattr(test_file, "sha256", "")
        )

        if not _SHA256.fullmatch(t16_sha256):
            t16_sha256 = ""
            errors.append(
                f"T16 SHA-256 is invalid or unavailable for: {path}"
            )

        size_bytes = getattr(test_file, "size_bytes", None)

        if (
            isinstance(size_bytes, bool)
            or not isinstance(size_bytes, int)
            or size_bytes < 0
        ):
            size_bytes = None
            errors.append(
                f"T16 byte size is invalid or unavailable for: {path}"
            )

        test_records.append({
            "path": path,
            "git_blob_sha": git_blob_sha,
            "t16_content_sha256": t16_sha256 or None,
            "byte_size": size_bytes,
            "source_kind": source_kind,
            "authority": _enum_value(
                getattr(test_file, "authority", "UNKNOWN")
            ),
            "risk": _enum_value(
                getattr(test_file, "risk", "UNKNOWN")
            ),
            "is_symlink": bool(
                getattr(test_file, "is_symlink", False)
            ),
            "git_provenance_status": (
                "EXACT_REGULAR_GIT_BLOB"
                if git_blob_sha
                else "UNMATCHED_OR_UNSAFE"
            ),
        })

    test_records.sort(
        key=lambda item: item["path"].casefold()
    )
    unmatched = sorted(
        set(unmatched),
        key=str.casefold,
    )

    sources = []
    t16_entry = entries.get(T16_REPOSITORY_OWNER_PATH)

    if t16_entry is not None:
        try:
            sources.append(
                source_ref_from_entry(
                    t16_entry,
                    source_commit_sha=context.source_commit_sha,
                    authority="EXISTING_T16_REPOSITORY_INTELLIGENCE_OWNER",
                )
            )
        except Exception:
            errors.append(
                "Exact T16 owner source reference is invalid."
            )
    else:
        errors.append(
            "Canonical T16 repository-intelligence owner is missing."
        )

    # Reuse the plan already produced by the exact-snapshot T19 owner.
    change_context = bundle.change_test_context
    plan = (
        change_context.t19_plan
        if change_context is not None
        else None
    )

    t19_outcome = bundle.owner_outcomes.get("T19")
    selection_status = (
        t19_outcome.status
        if t19_outcome is not None
        else "UNAVAILABLE"
    )

    selection: dict[str, Any] = {
        "status": selection_status,
        "owner": TEST_SELECTION_OWNER,
        "selection_invoked": False,
        "selected_test_paths": [],
        "test_execution_performed": False,
        "owner_outcome": (
            t19_outcome.to_dict()
            if t19_outcome is not None
            else None
        ),
    }

    if plan is not None:
        try:
            owners = bundle.state_context.owners
            owners.t19_validation.validate_selection_plan(plan)

            if plan.state_fingerprint != bundle.state_context.execution.source_state_sha256:
                raise ValueError(
                    "T19 plan state fingerprint differs from canonical T03 state."
                )

            if (
                change_context.t17_report is None
                or plan.impact_fingerprint
                != change_context.t17_report.fingerprint
            ):
                raise ValueError(
                    "T19 plan is not bound to the exact T17 report."
                )

            selection.update({
                "status": plan.decision.value,
                "selection_invoked": True,
                "selected_test_paths": [
                    item.path
                    for item in plan.selected_tests
                ],
                "selection_plan": plan.to_dict(),
                "candidate_count": plan.candidate_count,
                "plan_fingerprint": plan.plan_fingerprint,
                "state_fingerprint": plan.state_fingerprint,
                "impact_fingerprint": plan.impact_fingerprint,
                "test_execution_performed": False,
            })

            sources.extend(
                source_references(context, ("t19",))
            )

        except Exception as exc:
            selection["status"] = "FAILED"
            selection["selection_invoked"] = True
            selection["selected_test_paths"] = []
            errors.append(
                f"T19 result validation failed: {type(exc).__name__}: {exc}"
            )

    inventory = {
        "status": "AVAILABLE",
        "owner": "EXISTING_T16_RepositorySnapshot.test_files",
        "owner_source_path": T16_REPOSITORY_OWNER_PATH,
        "test_file_count": len(test_records),
        "t16_snapshot_reported_test_file_count": len(raw_test_files),
        "test_files": test_records,
        "git_blob_match_count": sum(
            item["git_blob_sha"] is not None
            for item in test_records
        ),
        "unmatched_t16_paths": unmatched,
        "metadata_only": True,
        "test_execution_proven": False,
        "test_results_inferred": False,
    }

    # Inventory and selection do not constitute actual test execution.
    return make_module_result(
        "test_intelligence",
        ModuleStatus.PARTIAL,
        records=({
            "inventory": inventory,
            "selection": selection,
        },),
        findings=(
            "The exact existing T16 RepositorySnapshot.test_files inventory is reused.",
            "Every inventoried test is joined to its exact current Git blob.",
            "The existing T19 selector receives real typed T03, T12 and T17 results.",
            "A selection plan does not prove tests executed or passed.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16_snapshot_fingerprint": getattr(
                snapshot,
                "fingerprint",
                None,
            ),
            "test_paths": [
                item["path"]
                for item in test_records
            ],
            "t19_plan_fingerprint": (
                plan.plan_fingerprint
                if plan is not None
                else None
            ),
        },
        errors=tuple(errors),
        metrics={
            "t16_test_inventory_available": True,
            "t16_test_file_count": len(test_records),
            "git_blob_match_count": inventory["git_blob_match_count"],
            "unmatched_t16_path_count": len(unmatched),
            "t19_selection_invoked": plan is not None,
            "test_execution_performed": False,
        },
    )


__all__ = ["build_test_intelligence"]
