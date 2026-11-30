"""Saved-file and delivery evidence verifier; no false readback claims."""
from __future__ import annotations

import hashlib
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)


def _git_blob_sha(content: bytes) -> str:
    return hashlib.sha1(
        f"blob {len(content)}\0".encode("ascii") + content
    ).hexdigest()


def build_delivery_verification(
    context: AtlasContext,
    *,
    readbacks: Sequence[Mapping[str, Any]] = (),
) -> ModuleResult:
    """Verify explicitly supplied connected-GitHub readback records.

    A record must include the complete file bytes as text, exact saved blob SHA,
    source commit SHA, and readback origin. A file being present in the current
    Atlas inventory does not, by itself, prove a newly requested delivery.
    """
    tracked: dict[str, Mapping[str, Any]] = {
        str(item["path"]): item
        for item in context.tracked_entries
    }

    verified: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for index, record in enumerate(readbacks):
        path_value = record.get("path")
        content = record.get("content")
        expected_blob_sha = record.get("blob_sha")
        source_commit_sha = record.get("source_commit_sha")
        origin = record.get("origin")

        try:
            path = normalize_repo_path(str(path_value or ""))
        except ValueError:
            rejected.append({
                "record_index": index,
                "reason": "INVALID_REPOSITORY_PATH",
            })
            continue

        if not isinstance(content, str):
            rejected.append({
                "path": path,
                "reason": "COMPLETE_TEXT_CONTENT_REQUIRED",
            })
            continue

        if origin != "CONNECTED_GITHUB_READBACK":
            rejected.append({
                "path": path,
                "reason": "CONNECTED_GITHUB_READBACK_ORIGIN_REQUIRED",
            })
            continue

        raw = content.encode("utf-8")
        actual_sha = _git_blob_sha(raw)

        if actual_sha != expected_blob_sha:
            rejected.append({
                "path": path,
                "reason": "READBACK_BLOB_SHA_MISMATCH",
                "actual_blob_sha": actual_sha,
            })
            continue

        if source_commit_sha not in {
            context.branch_tip_sha,
            context.source_commit_sha,
        }:
            rejected.append({
                "path": path,
                "reason": "READBACK_COMMIT_NOT_BOUND_TO_CURRENT_SOURCE",
            })
            continue

        tracked_entry = tracked.get(path)
        if tracked_entry is not None:
            tracked_sha = tracked_entry.get("object_sha")
            if tracked_sha != actual_sha:
                rejected.append({
                    "path": path,
                    "reason": "READBACK_DOES_NOT_MATCH_TRACKED_SOURCE_BLOB",
                    "tracked_blob_sha": tracked_sha,
                    "readback_blob_sha": actual_sha,
                })
                continue

        verified.append({
            "path": path,
            "blob_sha": actual_sha,
            "source_commit_sha": source_commit_sha,
            "origin": origin,
            "readback_status": "EXACT_CONTENT_AND_BLOB_SHA_MATCH",
            "tracked_in_source_snapshot": tracked_entry is not None,
        })

    if rejected:
        status = ModuleStatus.PARTIAL
    elif verified:
        status = ModuleStatus.CURRENT
    else:
        status = ModuleStatus.UNKNOWN

    data = {
        "verified_readbacks": verified,
        "rejected_readbacks": rejected,
        "readback_count": len(verified),
        "saved_file_sha_verification": (
            "VERIFIED" if verified and not rejected else "UNKNOWN"
        ),
        "test_and_ci_evidence": (
            "REQUIRES_EXACT_TEST_PATH_SHA_AND_WORKFLOW_RUN_ATTEMPT"
        ),
        "human_copy_paste_or_saved_state_assumed": False,
    }

    return make_module_result(
        "delivery_verification",
        status,
        records=(data,),
        findings=(
            "Only explicit connected-GitHub readback content with an exact blob SHA is accepted.",
            "A generated response or local syntax test is not treated as proof that a user saved the file.",
        ),
        sources=(),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "readback_count": len(readbacks),
        },
        metrics={
            "verified_readback_count": len(verified),
            "rejected_readback_count": len(rejected),
        },
    )


__all__ = ["build_delivery_verification"]
