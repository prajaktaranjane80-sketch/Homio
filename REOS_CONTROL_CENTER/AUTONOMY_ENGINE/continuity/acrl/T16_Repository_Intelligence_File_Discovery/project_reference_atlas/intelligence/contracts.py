
"""Shared, dependency-light contracts for the HOMIO Project Reference Atlas.

This module defines data contracts only. It owns no repository scanner,
research cache, evidence registry, execution authority, or persistence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence


REPOSITORY_FULL_NAME = "prajaktaranjane80-sketch/Homio"
CANONICAL_BRANCH = "reos-development"
ATLAS_SCHEMA_VERSION = "2.0.0"
ATLAS_RELATIVE_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
STATE_RELATIVE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_RELATIVE_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
PLAN_RELATIVE_PATH = "REOS_CONTROL_CENTER/architecture/PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
GENERATION_PLAN_RELATIVE_PATH = "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan"

_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class AtlasError(RuntimeError):
    """Base error for Atlas contract and composition failures."""


class AtlasValidationError(AtlasError):
    """An input or output violates an explicit Atlas contract."""


class AtlasIntegrityError(AtlasError):
    """An exact source or deterministic fingerprint does not match."""


class AtlasSecurityError(AtlasError):
    """A path, source, or payload crosses a prohibited boundary."""


class AtlasOwnerUnavailableError(AtlasError):
    """A required existing owner cannot be loaded or safely called."""


class ModuleStatus(str, Enum):
    CURRENT = "CURRENT"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"
    UNAVAILABLE = "UNAVAILABLE"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AtlasStatus(str, Enum):
    CURRENT = "CURRENT"
    PARTIAL = "PARTIAL"
    BLOCKED = "BLOCKED"
    INVALID = "INVALID"


@dataclass(frozen=True, slots=True)
class SourceReference:
    """Immutable provenance for one source file or owner contract."""

    path: str
    blob_sha: str
    source_commit_sha: str
    authority: str
    status: ModuleStatus = ModuleStatus.CURRENT

    def validate(self) -> None:
        normalize_repo_path(self.path)
        if not _SHA1_RE.fullmatch(self.blob_sha):
            raise AtlasValidationError(f"Invalid Git blob SHA for {self.path}")
        if not _SHA1_RE.fullmatch(self.source_commit_sha):
            raise AtlasValidationError(f"Invalid source commit SHA for {self.path}")
        if not isinstance(self.authority, str) or not self.authority.strip():
            raise AtlasValidationError(f"Missing authority for {self.path}")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "path": self.path,
            "blob_sha": self.blob_sha,
            "source_commit_sha": self.source_commit_sha,
            "authority": self.authority,
            "status": self.status.value,
        }


@dataclass(frozen=True, slots=True)
class AtlasContext:
    """One immutable source snapshot shared by every Atlas adapter.

    ``tracked_entries`` is Git's complete tracked-tree inventory, not T16's
    filtered filesystem scan. ``t16_snapshot`` is the one existing T16
    discovery result reused by downstream adapters.
    """

    repository_root: Path
    repository: str
    branch: str
    branch_tip_sha: str
    source_commit_sha: str
    source_tree_sha: str
    state_blob_sha: str
    entrypoint_blob_sha: str
    plan_blob_sha: str | None
    tracked_entries: tuple[Mapping[str, Any], ...]
    t16_snapshot: Any
    t16_metadata: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    source_snapshot_fingerprint: str = ""

    def validate(self) -> None:
        root = Path(self.repository_root)
        if not root.is_dir():
            raise AtlasValidationError("Repository root must be an existing directory")
        if self.repository != REPOSITORY_FULL_NAME:
            raise AtlasValidationError("Unexpected canonical repository identity")
        if self.branch != CANONICAL_BRANCH:
            raise AtlasValidationError("Atlas source must be canonical reos-development")
        for name in ("branch_tip_sha", "source_commit_sha", "source_tree_sha"):
            value = getattr(self, name)
            if not _SHA1_RE.fullmatch(value):
                raise AtlasValidationError(f"{name} must be a 40-character Git SHA")
        for name in ("state_blob_sha", "entrypoint_blob_sha"):
            if not _SHA1_RE.fullmatch(getattr(self, name)):
                raise AtlasValidationError(f"{name} must be a 40-character Git blob SHA")
        if self.plan_blob_sha is not None and not _SHA1_RE.fullmatch(self.plan_blob_sha):
            raise AtlasValidationError("plan_blob_sha must be a Git blob SHA or None")
        if not isinstance(self.tracked_entries, tuple):
            raise AtlasValidationError("tracked_entries must be an immutable tuple")
        if not self.source_snapshot_fingerprint or not _SHA256_RE.fullmatch(
            self.source_snapshot_fingerprint
        ):
            raise AtlasValidationError("source_snapshot_fingerprint must be SHA-256")

    @property
    def tracked_paths(self) -> frozenset[str]:
        return frozenset(str(item["path"]) for item in self.tracked_entries)

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "repository": self.repository,
            "branch": self.branch,
            "branch_tip_sha": self.branch_tip_sha,
            "source_commit_sha": self.source_commit_sha,
            "source_tree_sha": self.source_tree_sha,
            "state_blob_sha": self.state_blob_sha,
            "entrypoint_blob_sha": self.entrypoint_blob_sha,
            "plan_blob_sha": self.plan_blob_sha,
            "tracked_entry_count": len(self.tracked_entries),
            "source_snapshot_fingerprint": self.source_snapshot_fingerprint,
        }


@dataclass(frozen=True, slots=True)
class ModuleResult:
    """Standard result envelope returned by every intelligence adapter."""

    module: str
    status: ModuleStatus
    records: tuple[Mapping[str, Any], ...] = ()
    findings: tuple[str, ...] = ()
    sources: tuple[SourceReference, ...] = ()
    input_fingerprint: str = ""
    output_fingerprint: str = ""
    errors: tuple[str, ...] = ()
    metrics: Mapping[str, int | float | str | bool] = field(default_factory=dict)

    def validate(self) -> None:
        if not isinstance(self.module, str) or not self.module.strip():
            raise AtlasValidationError("ModuleResult.module is required")
        if not isinstance(self.status, ModuleStatus):
            raise AtlasValidationError(f"Invalid status for module {self.module}")
        for name, value in (
            ("input_fingerprint", self.input_fingerprint),
            ("output_fingerprint", self.output_fingerprint),
        ):
            if value and not _SHA256_RE.fullmatch(value):
                raise AtlasValidationError(f"{self.module}.{name} must be SHA-256")
        for source in self.sources:
            source.validate()
        if self.status is ModuleStatus.CURRENT and self.errors:
            raise AtlasValidationError(
                f"Module {self.module} cannot be CURRENT while errors are present"
            )
        if self.status is ModuleStatus.FAILED and not self.errors:
            raise AtlasValidationError(
                f"Module {self.module} must explain a FAILED result"
            )

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "module": self.module,
            "status": self.status.value,
            "records": [json_safe(dict(item)) for item in self.records],
            "findings": list(self.findings),
            "sources": [item.to_dict() for item in self.sources],
            "input_fingerprint": self.input_fingerprint,
            "output_fingerprint": self.output_fingerprint,
            "errors": list(self.errors),
            "metrics": dict(self.metrics),
        }


def normalize_repo_path(value: str | Path) -> str:
    """Validate a canonical repository-relative POSIX path.

    Validate the original string before PurePosixPath normalizes it.
    PurePosixPath removes repeated separators and dot segments, which could
    otherwise turn a malformed owner reference into a claim on a real file.
    """
    raw = str(value)
    if not raw or "\x00" in raw:
        raise AtlasSecurityError("Repository path is empty or contains NUL")
    if "\\" in raw:
        raise AtlasSecurityError("Repository paths must use POSIX separators")

    path = PurePosixPath(raw)
    if path.is_absolute() or raw.startswith("/"):
        raise AtlasSecurityError("Absolute repository paths are forbidden")

    raw_parts = raw.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise AtlasSecurityError(
            "Repository path traversal or non-canonical segment is forbidden"
        )

    # A drive-qualified or drive-relative Windows path is never a canonical
    # repository-relative POSIX path, even when inspected on a Linux runner.
    if re.match(r"^[A-Za-z]:", raw_parts[0]):
        raise AtlasSecurityError(
            "Windows drive-qualified repository paths are forbidden"
        )

    normalized = path.as_posix()
    if normalized in {"", "."}:
        raise AtlasSecurityError("Repository path is invalid")
    return normalized


def canonical_json(value: Any) -> str:
    """Serialize JSON data deterministically; reject unsupported objects."""
    return json.dumps(
        json_safe(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def json_safe(value: Any) -> Any:
    """Convert supported data containers/enums/paths to strict JSON values."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return value.as_posix()
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise AtlasValidationError("Non-finite numbers are forbidden in Atlas data")
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise AtlasValidationError("Atlas JSON object keys must be strings")
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_safe(item) for item in value]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return json_safe(value.to_dict())
    raise AtlasValidationError(f"Unsupported Atlas JSON value: {type(value).__name__}")


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def make_module_result(
    module: str,
    status: ModuleStatus,
    *,
    records: Sequence[Mapping[str, Any]] = (),
    findings: Sequence[str] = (),
    sources: Sequence[SourceReference] = (),
    input_payload: Any = None,
    errors: Sequence[str] = (),
    metrics: Mapping[str, int | float | str | bool] | None = None,
) -> ModuleResult:
    input_fp = sha256_json(input_payload if input_payload is not None else {})
    output_payload = {
        "module": module,
        "status": status.value,
        "records": [json_safe(dict(item)) for item in records],
        "findings": list(findings),
        "sources": [item.to_dict() for item in sources],
        "errors": list(errors),
        "metrics": dict(metrics or {}),
    }
    result = ModuleResult(
        module=module,
        status=status,
        records=tuple(dict(item) for item in records),
        findings=tuple(findings),
        sources=tuple(sources),
        input_fingerprint=input_fp,
        output_fingerprint=sha256_json(output_payload),
        errors=tuple(errors),
        metrics=dict(metrics or {}),
    )
    result.validate()
    return result


def source_ref_from_entry(
    entry: Mapping[str, Any], *, source_commit_sha: str, authority: str
) -> SourceReference:
    source = SourceReference(
        path=str(entry.get("path", "")),
        blob_sha=str(entry.get("object_sha", entry.get("blob_sha", ""))),
        source_commit_sha=source_commit_sha,
        authority=authority,
        status=ModuleStatus.CURRENT,
    )
    source.validate()
    return source


__all__ = [
    "ATLAS_RELATIVE_PATH", "ATLAS_SCHEMA_VERSION", "AtlasContext", "AtlasError",
    "AtlasOwnerUnavailableError", "AtlasSecurityError", "AtlasStatus",
    "AtlasIntegrityError", "AtlasValidationError", "CANONICAL_BRANCH",
    "ENTRYPOINT_RELATIVE_PATH", "GENERATION_PLAN_RELATIVE_PATH",
    "ModuleResult", "ModuleStatus", "PLAN_RELATIVE_PATH",
    "REPOSITORY_FULL_NAME", "STATE_RELATIVE_PATH", "SourceReference",
    "canonical_json", "json_safe", "make_module_result", "normalize_repo_path",
    "sha256_json", "source_ref_from_entry",
]
