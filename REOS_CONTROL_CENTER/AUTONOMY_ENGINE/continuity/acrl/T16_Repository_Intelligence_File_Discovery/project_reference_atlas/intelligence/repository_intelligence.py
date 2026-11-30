"""Git-authoritative repository snapshot adapter for HOMIO Project Atlas.

Git's tracked tree is the complete inventory authority. One existing T16 scan
is reused for classification/topology. This adapter creates no parallel file
scanner and never imports or executes project source files.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse

from .contracts import (
    ATLAS_RELATIVE_PATH,
    ENTRYPOINT_RELATIVE_PATH,
    GENERATION_PLAN_RELATIVE_PATH,
    PLAN_RELATIVE_PATH,
    REPOSITORY_FULL_NAME,
    STATE_RELATIVE_PATH,
    AtlasContext,
    AtlasOwnerUnavailableError,
    AtlasSecurityError,
    AtlasValidationError,
    ModuleResult,
    ModuleStatus,
    make_module_result,
    normalize_repo_path,
    sha256_json,
)

_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")


class RepositoryIntelligenceError(RuntimeError):
    """Base error for the Atlas repository adapter."""


class GitCommandError(RepositoryIntelligenceError):
    """A required read-only Git command failed."""


class RepositoryIdentityError(RepositoryIntelligenceError):
    """The checked-out repository or branch is not the canonical source."""


class RepositorySnapshotError(RepositoryIntelligenceError):
    """The source snapshot is incomplete, dirty, or internally inconsistent."""


def _run_git(root: Path, args: list[str], *, input_bytes: bytes | None = None) -> bytes:
    command = ["git", "-C", str(root), *args]
    try:
        completed = subprocess.run(
            command,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitCommandError(f"Unable to execute read-only Git command: {args[0]}") from exc
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        raise GitCommandError(f"Git command failed ({args[0]}): {detail[:800]}")
    return completed.stdout


def _git_text(root: Path, *args: str) -> str:
    try:
        return _run_git(root, list(args)).decode("utf-8", errors="strict").strip()
    except UnicodeError as exc:
        raise RepositorySnapshotError("Git returned non-UTF-8 repository identity data") from exc


def _normalize_remote(value: str) -> str:
    raw = value.strip()
    if raw.startswith("git@github.com:"):
        name = raw.split(":", 1)[1]
    elif raw.startswith("ssh://git@github.com/"):
        name = raw.split("github.com/", 1)[1]
    else:
        parsed = urlparse(raw)
        if parsed.hostname and parsed.hostname.lower() == "github.com":
            name = parsed.path.lstrip("/")
        else:
            raise RepositoryIdentityError("origin is not the canonical GitHub repository")
    name = name.removesuffix(".git").strip("/")
    if name.lower() != REPOSITORY_FULL_NAME.lower():
        raise RepositoryIdentityError(f"Unexpected origin repository: {name}")
    return REPOSITORY_FULL_NAME


def _tree_entries(root: Path, commit_sha: str) -> list[dict[str, Any]]:
    raw = _run_git(root, ["ls-tree", "-r", "-z", "--full-tree", commit_sha])
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for chunk in raw.split(b"\0"):
        if not chunk:
            continue
        try:
            metadata, path_bytes = chunk.split(b"\t", 1)
            mode_b, object_type_b, object_sha_b = metadata.split(b" ", 2)
            path = path_bytes.decode("utf-8", errors="strict")
            mode = mode_b.decode("ascii")
            object_type = object_type_b.decode("ascii")
            object_sha = object_sha_b.decode("ascii")
        except (ValueError, UnicodeError) as exc:
            raise RepositorySnapshotError("Git tree contains an unsupported or malformed path entry") from exc
        path = normalize_repo_path(path)
        if path in seen:
            raise RepositorySnapshotError(f"Duplicate Git tree path: {path}")
        seen.add(path)
        if object_type not in {"blob", "commit"}:
            raise RepositorySnapshotError(f"Unsupported Git tree object type: {object_type}")
        if not _SHA1_RE.fullmatch(object_sha):
            raise RepositorySnapshotError(f"Invalid Git object identity for {path}")
        entries.append({
            "path": path,
            "mode": mode,
            "object_type": object_type,
            "object_sha": object_sha,
            "is_symlink": mode == "120000",
            "is_submodule": mode == "160000" or object_type == "commit",
        })
    entries.sort(key=lambda item: item["path"].casefold())
    return entries


def _object_sizes(root: Path, entries: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    shas = sorted({str(item["object_sha"]) for item in entries if item["object_type"] == "blob"})
    if not shas:
        return {}
    request = ("\n".join(shas) + "\n").encode("ascii")
    raw = _run_git(
        root,
        ["cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        input_bytes=request,
    )
    sizes: dict[str, int] = {}
    for line in raw.decode("ascii", errors="strict").splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[1] != "blob":
            raise RepositorySnapshotError("Git object size response is malformed")
        try:
            sizes[parts[0]] = int(parts[2])
        except ValueError as exc:
            raise RepositorySnapshotError("Git returned a non-integer object size") from exc
    if set(sizes) != set(shas):
        raise RepositorySnapshotError("Git omitted one or more tracked blob sizes")
    return sizes


def _source_commit(root: Path, branch_tip_sha: str) -> str:
    """Skip only publisher commits whose complete diff is the Atlas output file."""
    commits = _git_text(root, "rev-list", "--first-parent", branch_tip_sha).splitlines()
    for commit in commits:
        if not _SHA1_RE.fullmatch(commit):
            raise RepositorySnapshotError("Git returned an invalid first-parent commit SHA")
        changed_raw = _run_git(
            root,
            ["diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", commit],
        )
        changed: set[str] = set()
        for item in changed_raw.split(b"\0"):
            if item:
                try:
                    changed.add(normalize_repo_path(item.decode("utf-8", errors="strict")))
                except (UnicodeError, AtlasSecurityError) as exc:
                    raise RepositorySnapshotError("Commit contains an unsafe/non-UTF-8 path") from exc
        if changed == {ATLAS_RELATIVE_PATH}:
            continue
        return commit
    raise RepositorySnapshotError("No non-Atlas source commit exists on the first-parent history")


def _blob_at(
    root: Path,
    path: str,
    entries: Iterable[Mapping[str, Any]],
) -> tuple[str, bytes] | None:
    match = next((item for item in entries if item["path"] == path), None)
    if match is None:
        return None
    if match["object_type"] != "blob" or match["is_symlink"]:
        raise RepositorySnapshotError(f"Required source is not a regular tracked blob: {path}")
    data = _run_git(root, ["cat-file", "blob", str(match["object_sha"])])
    return str(match["object_sha"]), data


def _load_t16_snapshot(root: Path) -> tuple[Any, dict[str, dict[str, Any]]]:
    """Load one T16 snapshot and expose its classifications without rescanning."""
    control_center = root / "REOS_CONTROL_CENTER"
    if str(control_center) not in sys.path:
        sys.path.insert(0, str(control_center))
    try:
        from AUTONOMY_ENGINE.continuity.acrl.T16_Repository_Intelligence_File_Discovery.repository_intelligence import (
            RepositoryIntelligenceEngine,
        )
        snapshot = RepositoryIntelligenceEngine(root).discover()
    except Exception as exc:
        raise AtlasOwnerUnavailableError(
            "Existing T16 RepositoryIntelligenceEngine could not produce its required snapshot "
            f"({type(exc).__name__})"
        ) from exc

    metadata: dict[str, dict[str, Any]] = {}
    for item in snapshot.files:
        path = normalize_repo_path(item.relative_path)
        metadata[path] = {
            "source_kind": getattr(item.source_kind, "value", str(item.source_kind)),
            "authority_classification": getattr(item.authority, "value", str(item.authority)),
            "risk_classification": getattr(item.risk, "value", str(item.risk)),
            "t16_size_bytes": int(item.size_bytes),
            "t16_content_sha256": str(item.sha256),
            "is_symlink": bool(item.is_symlink),
        }
    return snapshot, metadata


def _classify_entry(
    entry: Mapping[str, Any],
    metadata: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    path = str(entry["path"])
    observed = metadata.get(path)
    if entry["is_submodule"]:
        return {
            "category": "SUBMODULE",
            "source_kind": "UNKNOWN",
            "authority_classification": "UNKNOWN",
            "risk_classification": "UNKNOWN",
            "classification_evidence": "GITLINK_REQUIRES_EXPLICIT_SUBMODULE_OWNER",
        }
    if entry["is_symlink"]:
        return {
            "category": "SYMLINK",
            "source_kind": "UNKNOWN",
            "authority_classification": "UNKNOWN",
            "risk_classification": "UNKNOWN",
            "classification_evidence": "SYMLINK_TARGET_NOT_FOLLOWED",
        }
    if observed is None:
        return {
            "category": "UNCLASSIFIED",
            "source_kind": "UNKNOWN",
            "authority_classification": "UNKNOWN",
            "risk_classification": "UNKNOWN",
            "classification_evidence": "NOT_PRESENT_IN_T16_SNAPSHOT_OR_EXCLUDED",
        }
    kind = str(observed["source_kind"])
    risk = str(observed["risk_classification"])
    category = (
        "TEST" if kind == "TEST"
        else "DOCUMENT" if kind == "DOCUMENTATION"
        else "CODE" if kind in {"PYTHON", "TYPESCRIPT", "SHELL", "WEB", "SOURCE"}
        else "CONFIG" if kind == "CONFIGURATION"
        else "DATA" if kind == "DATA"
        else kind
    )
    return {
        "category": category,
        "source_kind": kind,
        "authority_classification": str(observed["authority_classification"]),
        "risk_classification": risk,
        "classification_evidence": "T16_EXISTING_CLASSIFIER",
    }


class RepositoryIntelligenceAdapter:
    """Build one complete Git inventory plus one reusable T16 snapshot."""

    def __init__(
        self,
        repository_root: Path | str,
        *,
        expected_branch: str = "reos-development",
    ) -> None:
        self.root = Path(repository_root).resolve()
        self.expected_branch = expected_branch
        if not self.root.is_dir():
            raise RepositoryIdentityError("Repository root is not an existing directory")

    def build_context(self) -> tuple[AtlasContext, ModuleResult]:
        root = self.root
        top_level = Path(_git_text(root, "rev-parse", "--show-toplevel")).resolve()
        if top_level != root:
            raise RepositoryIdentityError("Repository root does not match Git worktree root")

        repository = _normalize_remote(_git_text(root, "remote", "get-url", "origin"))
        branch = _git_text(root, "branch", "--show-current")
        if branch != self.expected_branch or branch != "reos-development":
            raise RepositoryIdentityError("Atlas generation requires checked-out reos-development")

        status = _run_git(root, ["status", "--porcelain=v1", "--untracked-files=all"])
        if status.strip():
            raise RepositorySnapshotError("Atlas generation requires a clean Git worktree")

        branch_tip = _git_text(root, "rev-parse", "HEAD")
        if not _SHA1_RE.fullmatch(branch_tip):
            raise RepositorySnapshotError("Invalid current branch HEAD SHA")

        source_commit = _source_commit(root, branch_tip)
        source_tree = _git_text(root, "rev-parse", f"{source_commit}^{{tree}}")
        if not _SHA1_RE.fullmatch(source_tree):
            raise RepositorySnapshotError("Invalid source tree SHA")

        raw_entries = _tree_entries(root, source_commit)
        excluded_self = [item for item in raw_entries if item["path"] == ATLAS_RELATIVE_PATH]
        tracked = [item for item in raw_entries if item["path"] != ATLAS_RELATIVE_PATH]
        if not tracked:
            raise RepositorySnapshotError("Git tracked inventory unexpectedly empty")
        sizes = _object_sizes(root, tracked)

        required: dict[str, tuple[str, bytes]] = {}
        for path in (STATE_RELATIVE_PATH, ENTRYPOINT_RELATIVE_PATH):
            value = _blob_at(root, path, raw_entries)
            if value is None:
                raise RepositorySnapshotError(f"Required authoritative file is missing: {path}")
            required[path] = value

        state_sha, state_bytes = required[STATE_RELATIVE_PATH]
        entrypoint_sha, entrypoint_bytes = required[ENTRYPOINT_RELATIVE_PATH]

        try:
            state_payload = json.loads(state_bytes.decode("utf-8-sig"))
            entrypoint_text = entrypoint_bytes.decode("utf-8-sig")
            ast.parse(entrypoint_text, filename=ENTRYPOINT_RELATIVE_PATH)
        except (UnicodeError, json.JSONDecodeError, SyntaxError) as exc:
            raise RepositorySnapshotError("Canonical state or EntryPoint cannot be safely parsed") from exc

        if not isinstance(state_payload, dict):
            raise RepositorySnapshotError("Canonical state.json root must be an object")

        plan_blob = _blob_at(root, PLAN_RELATIVE_PATH, raw_entries)
        generation_plan_blob = _blob_at(root, GENERATION_PLAN_RELATIVE_PATH, raw_entries)
        plan_sha = plan_blob[0] if plan_blob else None
        if plan_sha is None or generation_plan_blob is None:
            raise RepositorySnapshotError(
                "One or both Atlas implementation plans are missing from the source commit"
            )

        t16_snapshot, t16_metadata = _load_t16_snapshot(root)

        normalized_entries: list[dict[str, Any]] = []
        for item in tracked:
            category = _classify_entry(item, t16_metadata)
            normalized_entries.append({
                **item,
                "byte_size": sizes.get(item["object_sha"]),
                **category,
                "owner": {
                    "status": "UNKNOWN",
                    "owner_id": None,
                    "source_path": None,
                    "source_blob_sha": None,
                },
                "domains": [],
            })

        source_payload = {
            "repository": repository,
            "branch": branch,
            "source_commit_sha": source_commit,
            "source_tree_sha": source_tree,
            "state_blob_sha": state_sha,
            "entrypoint_blob_sha": entrypoint_sha,
            "plan_blob_sha": plan_sha,
            "tracked_entries": normalized_entries,
            "excluded_generated_paths": [ATLAS_RELATIVE_PATH],
        }

        source_fingerprint = sha256_json(source_payload)
        context = AtlasContext(
            repository_root=root,
            repository=repository,
            branch=branch,
            branch_tip_sha=branch_tip,
            source_commit_sha=source_commit,
            source_tree_sha=source_tree,
            state_blob_sha=state_sha,
            entrypoint_blob_sha=entrypoint_sha,
            plan_blob_sha=plan_sha,
            tracked_entries=tuple(normalized_entries),
            t16_snapshot=t16_snapshot,
            t16_metadata=t16_metadata,
            source_snapshot_fingerprint=source_fingerprint,
        )
        context.validate()

        result = make_module_result(
            "repository_intelligence",
            ModuleStatus.CURRENT,
            records=normalized_entries,
            findings=(
                "Git tracked tree is the complete inventory authority.",
                "Atlas self-output is explicitly excluded from semantic indexing.",
                "T16 discovery was executed once and its snapshot is reused by downstream adapters.",
                "Submodules and symlinks remain explicit unresolved boundaries.",
            ),
            input_payload={
                "source_commit_sha": source_commit,
                "source_tree_sha": source_tree,
            },
            metrics={
                "tracked_entry_count": len(normalized_entries),
                "t16_classified_entry_count": len(t16_metadata),
                "symlink_count": sum(bool(x["is_symlink"]) for x in normalized_entries),
                "submodule_count": sum(bool(x["is_submodule"]) for x in normalized_entries),
                "unclassified_count": sum(
                    x["category"] == "UNCLASSIFIED" for x in normalized_entries
                ),
                "atlas_self_exclusion_count": len(excluded_self) if excluded_self else 1,
            },
        )
        return context, result


def build_repository_context(
    repository_root: Path | str,
    *,
    expected_branch: str = "reos-development",
) -> tuple[AtlasContext, ModuleResult]:
    return RepositoryIntelligenceAdapter(
        repository_root,
        expected_branch=expected_branch,
    ).build_context()


__all__ = [
    "GitCommandError",
    "RepositoryIdentityError",
    "RepositoryIntelligenceAdapter",
    "RepositoryIntelligenceError",
    "RepositorySnapshotError",
    "build_repository_context",
]
