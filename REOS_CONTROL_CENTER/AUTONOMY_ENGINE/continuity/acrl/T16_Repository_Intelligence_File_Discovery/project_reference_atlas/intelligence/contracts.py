
"""Shared, dependency-light contracts for the HOMIO Project Reference Atlas.

This module contains value types and pure validation helpers only.  It does
not discover files, read project state, invoke ACRL owners, publish artifacts,
or authorize work.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ModuleStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    STALE = "STALE"
    FAILED = "FAILED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AtlasGenerationError(RuntimeError):
    """Raised when a trustworthy Atlas cannot be generated."""


class AtlasModuleError(AtlasGenerationError):
    """A module failed without being silently converted into empty data."""

    def __init__(self, module_name: str, message: str) -> None:
        self.module_name = module_name
        super().__init__(f"{module_name}: {message}")


@dataclass(frozen=True, slots=True)
class SourceReference:
    path: str
    blob_sha: str
    role: str
    line_start: int | None = None
    line_end: int | None = None

    def __post_init__(self) -> None:
        validate_relative_path(self.path)
        if not SHA1_RE.fullmatch(self.blob_sha):
            raise ValueError(f"Invalid Git blob SHA for {self.path}")
        if not self.role.strip():
            raise ValueError("SourceReference.role must not be blank")
        if self.line_start is not None and self.line_start < 1:
            raise ValueError("line_start must be >= 1")
        if self.line_end is not None and self.line_end < 1:
            raise ValueError("line_end must be >= 1")
        if (self.line_start is not None and self.line_end is not None
                and self.line_end < self.line_start):
            raise ValueError("line_end cannot precede line_start")

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "blob_sha": self.blob_sha,
            "role": self.role,
            "line_start": self.line_start,
            "line_end": self.line_end,
        }


@dataclass(frozen=True, slots=True)
class GitTreeEntry:
    path: str
    mode: str
    object_type: str
    object_sha: str
    size_bytes: int | None

    def __post_init__(self) -> None:
        validate_relative_path(self.path)
        if not re.fullmatch(r"[0-7]{6}", self.mode):
            raise ValueError(f"Invalid Git file mode for {self.path}")
        if self.object_type not in {"blob", "commit", "tree"}:
            raise ValueError(f"Unsupported Git object type for {self.path}")
        if not SHA1_RE.fullmatch(self.object_sha):
            raise ValueError(f"Invalid Git object SHA for {self.path}")
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError(f"Invalid Git object size for {self.path}")

    @property
    def is_symlink(self) -> bool:
        return self.mode == "120000"

    @property
    def is_submodule(self) -> bool:
        return self.object_type == "commit" or self.mode == "160000"

    @property
    def is_regular_file(self) -> bool:
        return self.object_type == "blob" and self.mode in {"100644", "100755"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "mode": self.mode,
            "object_type": self.object_type,
            "object_sha": self.object_sha,
            "size_bytes": self.size_bytes,
            "is_symlink": self.is_symlink,
            "is_submodule": self.is_submodule,
        }


@dataclass(slots=True)
class AtlasContext:
    root: Path
    repository_full_name: str
    branch: str
    commit_sha: str
    tree_sha: str
    entries: tuple[GitTreeEntry, ...]
    state: Mapping[str, Any]
    state_blob_sha: str
    entrypoint_source: str
    entrypoint_blob_sha: str
    t16_snapshot: Any | None = None
    t16_status: Mapping[str, Any] = field(default_factory=dict)
    previous_atlas: Mapping[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.root = self.root.resolve()
        if not SHA1_RE.fullmatch(self.commit_sha):
            raise ValueError("AtlasContext.commit_sha is not a Git SHA")
        if not SHA1_RE.fullmatch(self.tree_sha):
            raise ValueError("AtlasContext.tree_sha is not a Git SHA")
        if not SHA1_RE.fullmatch(self.state_blob_sha):
            raise ValueError("AtlasContext.state_blob_sha is not a Git SHA")
        if not SHA1_RE.fullmatch(self.entrypoint_blob_sha):
            raise ValueError("AtlasContext.entrypoint_blob_sha is not a Git SHA")
        paths = [entry.path for entry in self.entries]
        if len(paths) != len(set(paths)):
            raise ValueError("Git tree contains duplicate repository paths")

    @property
    def entry_by_path(self) -> dict[str, GitTreeEntry]:
        return {entry.path: entry for entry in self.entries}

    def source_ref(self, path: str, role: str, *,
                   line_start: int | None = None,
                   line_end: int | None = None) -> SourceReference:
        entry = self.entry_by_path.get(path)
        if entry is None or not entry.is_regular_file:
            raise AtlasGenerationError(
                f"Cannot attach source provenance to untracked/non-regular path: {path}"
            )
        return SourceReference(path, entry.object_sha, role, line_start, line_end)


@dataclass(frozen=True, slots=True)
class ModuleResult:
    module_name: str
    status: ModuleStatus
    data: Mapping[str, Any]
    sources: tuple[SourceReference, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.module_name.strip():
            raise ValueError("ModuleResult.module_name must not be blank")
        if self.status == ModuleStatus.FAILED and not self.errors:
            raise ValueError("FAILED ModuleResult must include an error")
        calculated = stable_fingerprint(self.data)
        if self.fingerprint and self.fingerprint != calculated:
            raise ValueError("ModuleResult fingerprint does not match data")
        object.__setattr__(self, "fingerprint", calculated)

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_name": self.module_name,
            "status": self.status.value,
            "data": dict(self.data),
            "sources": [source.to_dict() for source in self.sources],
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "fingerprint": self.fingerprint,
        }


def validate_relative_path(value: str) -> str:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("Repository path must be a non-empty string")
    if "\\" in value:
        raise ValueError("Repository paths must use POSIX separators")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"Unsafe repository-relative path: {value!r}")
    if path.as_posix() != value:
        raise ValueError(f"Non-canonical repository path: {value!r}")
    return value


def git_object_sha(raw: bytes, object_type: str = "blob") -> str:
    header = f"{object_type} {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def stable_fingerprint(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    suffix = PurePosixPath(path).suffix.casefold()
    sensitive_names = {
        ".env", ".env.local", ".env.production", "secret", "secrets",
        "credential", "credentials", "private", "token-store", "id_rsa",
    }
    sensitive_suffixes = {".pem", ".key", ".p12", ".pfx", ".secret"}
    return bool(parts & sensitive_names) or suffix in sensitive_suffixes


def make_module_result(
    module_name: str,
    status: ModuleStatus,
    data: Mapping[str, Any],
    *,
    sources: tuple[SourceReference, ...] = (),
    warnings: tuple[str, ...] = (),
    errors: tuple[str, ...] = (),
) -> ModuleResult:
    return ModuleResult(module_name, status, dict(data), sources, warnings, errors)
