"""Test inventory adapter reusing T16's existing immutable snapshot.

This module never scans the repository, executes tests, or selects tests.
Selection remains with T19 and requires independently validated T03/T12/T17
inputs that are not part of ordinary Atlas composition.
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
    source_ref_from_entry,
)

T16_REPOSITORY_OWNER_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/repository_intelligence.py"
)
TEST_SELECTION_OWNER = "EXISTING_T19_TEST_SELECTION"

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
        path = normalize_repo_path(str(entry.get("path", "")))
        if path in entries:
            raise ValueError(f"Duplicate Git inventory path: {path}")
        entries[path] = entry
    return entries


def _selection_record() -> dict[str, Any]:
    return {
        "status": "UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED",
        "owner": TEST_SELECTION_OWNER,
        "required_contexts": ["T03", "T12", "T17"],
        "supplied_contexts": [],
        "selected_test_paths": [],
        "selection_invoked": False,
        "test_execution_performed": False,
        "reason": (
            "Validated T03, T12 and T17 inputs were not supplied to Atlas "
            "composition; no test selection or execution is inferred."
        ),
    }


def _unknown_result(
    context: AtlasContext,
    *,
    reason: str,
) -> ModuleResult:
    data = {
        "inventory": {
            "status": "UNKNOWN_T16_TEST_INVENTORY_UNAVAILABLE",
            "owner": "EXISTING_T16_RepositorySnapshot.test_files",
            "owner_source_path": T16_REPOSITORY_OWNER_PATH,
            "test_file_count": None,
            "test_files": [],
            "unmatched_t16_paths": [],
            "unavailable_reason": reason,
            "metadata_only": True,
            "test_execution_proven": False,
        },
        "selection": _selection_record(),
    }
    return make_module_result(
        "test_intelligence",
        ModuleStatus.UNKNOWN,
        records=(data,),
        findings=(
            "No second test-file scanner is created; the existing T16 snapshot is the only inventory owner.",
            "T16 test-file metadata was unavailable, so no zero-test claim is made.",
            "T19 test selection and test execution remain unverified.",
        ),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16_snapshot_fingerprint": getattr(
                context.t16_snapshot, "fingerprint", None
            ),
            "inventory_owner_path": T16_REPOSITORY_OWNER_PATH,
            "availability": "UNAVAILABLE",
        },
        metrics={
            "t16_test_inventory_available": False,
            "t16_test_file_count": "UNKNOWN",
            "git_blob_match_count": 0,
            "unmatched_t16_path_count": 0,
            "t19_selection_invoked": False,
            "test_execution_performed_by_adapter": False,
        },
    )


def build_test_intelligence(context: AtlasContext) -> ModuleResult:
    """Project T16's existing test-file inventory into the Atlas.

    The adapter reads only the already-created ``RepositorySnapshot.test_files``
    collection. It joins each path to the exact Git tree entry for provenance;
    it does not read file contents, walk the filesystem, or run tests.
    """
    snapshot = context.t16_snapshot
    try:
        raw_test_files = getattr(snapshot, "test_files", None)
    except Exception:
        return _unknown_result(
            context,
            reason="The existing T16 test_files property could not be read safely.",
        )

    if not isinstance(raw_test_files, (tuple, list)):
        return _unknown_result(
            context,
            reason=(
                "The supplied T16 snapshot does not expose its canonical "
                "test_files tuple; another inventory is not substituted."
            ),
        )

    entries = _tracked_entry_map(context)
    test_records: list[dict[str, Any]] = []
    unmatched: list[str] = []
    errors: list[str] = []
    seen_paths: set[str] = set()

    for test_file in raw_test_files:
        raw_path = getattr(test_file, "relative_path", None)
        if not isinstance(raw_path, str) or not raw_path:
            errors.append("T16 returned a test entry without a valid relative_path.")
            continue

        try:
            path = normalize_repo_path(raw_path)
        except Exception:
            errors.append("T16 returned an unsafe test-file path.")
            continue

        if path in seen_paths:
            errors.append(f"T16 returned a duplicate test-file path: {path}")
            continue
        seen_paths.add(path)

        source_kind = _enum_value(getattr(test_file, "source_kind", "UNKNOWN"))
        if source_kind != "TEST":
            errors.append(f"T16 test_files entry has a non-TEST classification: {path}")

        git_entry = entries.get(path)
        git_blob_sha: str | None = None
        if git_entry is None:
            unmatched.append(path)
            errors.append(f"T16 test path is absent from the exact Git tree: {path}")
        else:
            mode = str(git_entry.get("mode", ""))
            object_type = str(git_entry.get("object_type", ""))
            object_sha = str(git_entry.get("object_sha", ""))
            regular_blob = (
                mode in {"100644", "100755"}
                and object_type == "blob"
                and git_entry.get("is_symlink") is not True
                and git_entry.get("is_submodule") is not True
                and _SHA1.fullmatch(object_sha) is not None
            )
            if regular_blob:
                git_blob_sha = object_sha
            else:
                unmatched.append(path)
                errors.append(
                    f"T16 test path does not map to an exact regular Git blob: {path}"
                )

        t16_sha256 = str(getattr(test_file, "sha256", ""))
        if not _SHA256.fullmatch(t16_sha256):
            errors.append(f"T16 did not provide a valid SHA-256 for: {path}")
            t16_sha256 = ""

        size_bytes = getattr(test_file, "size_bytes", None)
        if not isinstance(size_bytes, int) or isinstance(size_bytes, bool) or size_bytes < 0:
            size_bytes = None
            errors.append(f"T16 did not provide a valid byte size for: {path}")

        test_records.append({
            "path": path,
            "git_blob_sha": git_blob_sha,
            "t16_content_sha256": t16_sha256 or None,
            "byte_size": size_bytes,
            "source_kind": source_kind,
            "authority": _enum_value(getattr(test_file, "authority", "UNKNOWN")),
            "risk": _enum_value(getattr(test_file, "risk", "UNKNOWN")),
            "is_symlink": bool(getattr(test_file, "is_symlink", False)),
            "git_provenance_status": (
                "EXACT_REGULAR_GIT_BLOB" if git_blob_sha else "UNMATCHED_OR_UNSAFE"
            ),
        })

    test_records.sort(key=lambda item: item["path"].casefold())
    unmatched = sorted(set(unmatched), key=str.casefold)

    sources: list[SourceReference] = []
    owner_entry = entries.get(T16_REPOSITORY_OWNER_PATH)
    if owner_entry is not None:
        try:
            sources.append(source_ref_from_entry(
                owner_entry,
                source_commit_sha=context.source_commit_sha,
                authority="EXISTING_T16_REPOSITORY_INTELLIGENCE_OWNER",
            ))
        except Exception:
            errors.append("The exact tracked T16 repository-intelligence owner reference is invalid.")
    else:
        errors.append("The tracked T16 repository-intelligence owner source is missing.")

    inventory = {
        "status": "AVAILABLE",
        "owner": "EXISTING_T16_RepositorySnapshot.test_files",
        "owner_source_path": T16_REPOSITORY_OWNER_PATH,
        "test_file_count": len(test_records),
        "t16_snapshot_reported_test_file_count": len(raw_test_files),
        "test_files": test_records,
        "git_blob_match_count": sum(
            1 for item in test_records if item["git_blob_sha"] is not None
        ),
        "unmatched_t16_paths": unmatched,
        "metadata_only": True,
        "test_execution_proven": False,
        "test_results_inferred": False,
    }

    # Test selection is intentionally not performed without validated
    # T03/T12/T17 inputs, so this combined module cannot claim CURRENT.
    status = ModuleStatus.PARTIAL
    data = {
        "inventory": inventory,
        "selection": _selection_record(),
    }

    return make_module_result(
        "test_intelligence",
        status,
        records=(data,),
        findings=(
            "The existing T16 RepositorySnapshot.test_files collection is reused without a second scan.",
            "T16 test metadata is joined to exact regular Git blobs; source contents are not copied.",
            "Inventory presence does not prove that tests executed or passed.",
            "T19 test selection remains UNKNOWN until validated T03, T12 and T17 inputs are supplied.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16_snapshot_fingerprint": getattr(snapshot, "fingerprint", None),
            "t16_test_paths": [item["path"] for item in test_records],
            "inventory_owner_path": T16_REPOSITORY_OWNER_PATH,
        },
        errors=tuple(errors),
        metrics={
            "t16_test_inventory_available": True,
            "t16_test_file_count": len(test_records),
            "git_blob_match_count": inventory["git_blob_match_count"],
            "unmatched_t16_path_count": len(unmatched),
            "t19_selection_invoked": False,
            "test_execution_performed_by_adapter": False,
        },
    )


__all__ = ["build_test_intelligence"]
