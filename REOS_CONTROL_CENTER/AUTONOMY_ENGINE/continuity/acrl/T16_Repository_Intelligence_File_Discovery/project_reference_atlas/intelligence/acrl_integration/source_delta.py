
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..contracts import (
    ATLAS_RELATIVE_PATH,
    ATLAS_SCHEMA_VERSION,
    AtlasContext,
    normalize_repo_path,
)
from ..integrity_validation import atlas_fingerprint


def _git(
    root: Path,
    *args: str,
    check: bool = True,
) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=120,
    )

    if check and result.returncode != 0:
        raise RuntimeError(
            f"Read-only Git operation failed: {args[0]}"
        )

    return result.stdout if result.returncode == 0 else b""


def _parse_name_status_z(
    raw: bytes,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    tokens = raw.split(b"\0")
    changed: set[str] = set()
    deleted: set[str] = set()
    index = 0

    while index < len(tokens):
        if not tokens[index]:
            index += 1
            continue

        status = tokens[index].decode(
            "ascii",
            errors="strict",
        )
        index += 1

        count = 2 if status.startswith(("R", "C")) else 1
        values = tokens[index:index + count]
        index += count

        if len(values) != count:
            raise ValueError(
                "Incomplete Git name-status record."
            )

        paths = tuple(
            normalize_repo_path(
                item.decode("utf-8", errors="strict")
            )
            for item in values
        )

        if status.startswith("D"):
            deleted.update(paths)
        elif status.startswith("R"):
            deleted.add(paths[0])
            changed.add(paths[-1])
        elif status.startswith("C"):
            changed.add(paths[-1])
        else:
            changed.update(paths)

    changed.discard(ATLAS_RELATIVE_PATH)
    deleted.discard(ATLAS_RELATIVE_PATH)

    return (
        tuple(sorted(changed, key=str.casefold)),
        tuple(sorted(deleted, key=str.casefold)),
    )


@dataclass(frozen=True, slots=True)
class SourceDelta:
    status: str
    previous_source_commit_sha: str | None
    current_source_commit_sha: str
    changed_paths: tuple[str, ...]
    deleted_paths: tuple[str, ...]
    path_blob_shas: Mapping[str, str]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "previous_source_commit_sha": self.previous_source_commit_sha,
            "current_source_commit_sha": self.current_source_commit_sha,
            "changed_paths": list(self.changed_paths),
            "deleted_paths": list(self.deleted_paths),
            "path_blob_shas": dict(self.path_blob_shas),
            "reason": self.reason,
        }


def _previous_source_baseline(
    context: AtlasContext,
) -> str | None:
    root = Path(context.repository_root)

    result = _git(
        root,
        "rev-parse",
        f"{context.branch_tip_sha}:{ATLAS_RELATIVE_PATH}",
        check=False,
    )

    if not result:
        return None

    blob_sha = result.decode("ascii").strip()

    raw = _git(
        root,
        "cat-file",
        "blob",
        blob_sha,
        check=False,
    )

    if not raw:
        return None

    try:
        atlas = json.loads(
            raw.decode("utf-8-sig")
        )
    except (UnicodeError, json.JSONDecodeError):
        return None

    if not isinstance(atlas, Mapping):
        return None

    if atlas.get("repository") != context.repository:
        return None

    # Bind this check to the exact checked-in schema contract. The old
    # literal "2.0" silently rejected the canonical schema value "2.0.0",
    # disabling source-delta discovery and therefore T17/T19 invocation.
    if atlas.get("atlas_schema_version") != ATLAS_SCHEMA_VERSION:
        return None

    integrity = atlas.get("integrity")
    if not isinstance(integrity, Mapping):
        return None

    if integrity.get("sha256") != atlas_fingerprint(atlas):
        return None

    baseline = atlas.get("source_baseline")
    if not isinstance(baseline, Mapping):
        return None

    previous = baseline.get("source_commit_sha")

    if (
        not isinstance(previous, str)
        or len(previous) != 40
        or any(char not in "0123456789abcdef" for char in previous)
    ):
        return None

    return previous


def discover_source_delta(
    context: AtlasContext,
) -> SourceDelta:
    root = Path(context.repository_root)

    entries = {
        str(item["path"]): item
        for item in context.tracked_entries
        if item.get("object_type") == "blob"
        and item.get("mode") in {"100644", "100755"}
    }

    path_blob_shas = {
        path: str(item["object_sha"])
        for path, item in entries.items()
    }

    previous = _previous_source_baseline(context)

    if previous is None:
        return SourceDelta(
            status="UNKNOWN_NO_VERIFIED_PREVIOUS_ATLAS_BASELINE",
            previous_source_commit_sha=None,
            current_source_commit_sha=context.source_commit_sha,
            changed_paths=(),
            deleted_paths=(),
            path_blob_shas=path_blob_shas,
            reason=(
                "No previous integrity-valid Atlas source baseline exists."
            ),
        )

    if previous == context.source_commit_sha:
        return SourceDelta(
            status="NO_SOURCE_DELTA",
            previous_source_commit_sha=previous,
            current_source_commit_sha=context.source_commit_sha,
            changed_paths=(),
            deleted_paths=(),
            path_blob_shas=path_blob_shas,
            reason=(
                "The verified previous Atlas baseline equals the "
                "current source commit. No fabricated changes are supplied."
            ),
        )

    ancestry = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "merge-base",
            "--is-ancestor",
            previous,
            context.source_commit_sha,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=60,
    )

    if ancestry.returncode != 0:
        return SourceDelta(
            status="UNKNOWN_BASELINE_NOT_ANCESTOR",
            previous_source_commit_sha=previous,
            current_source_commit_sha=context.source_commit_sha,
            changed_paths=(),
            deleted_paths=(),
            path_blob_shas=path_blob_shas,
            reason=(
                "Previous baseline is not an ancestor of current source."
            ),
        )

    raw_diff = _git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--find-renames",
        previous,
        context.source_commit_sha,
    )

    changed, deleted = _parse_name_status_z(raw_diff)

    # T17 receives only paths that exist as regular files in the
    # current Git tree. Deleted paths are preserved separately.
    current_changed = tuple(
        path
        for path in changed
        if path in entries
    )

    return SourceDelta(
        status="CURRENT",
        previous_source_commit_sha=previous,
        current_source_commit_sha=context.source_commit_sha,
        changed_paths=current_changed,
        deleted_paths=deleted,
        path_blob_shas=path_blob_shas,
        reason=(
            "Exact changed/deleted paths were derived from the "
            "verified previous Atlas source commit."
        ),
    )
