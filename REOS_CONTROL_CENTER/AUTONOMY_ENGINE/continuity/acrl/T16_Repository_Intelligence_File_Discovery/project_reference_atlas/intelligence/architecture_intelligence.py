"""Source-bound architecture, requirements, and document-reference adapter.

This adapter reads exact Git blobs from the one repository snapshot supplied by
T16's Atlas boundary. It does not scan the worktree, execute project code, infer
missing owners, or promote external URLs to verified evidence.
"""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import subprocess
from pathlib import PurePosixPath
from typing import Any, Mapping
from urllib.parse import urlsplit

from .contracts import (
    AtlasContext,
    AtlasSecurityError,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

MAX_DOCUMENT_BYTES = 1_000_000
MAX_TOTAL_DOCUMENT_BYTES = 40_000_000
MAX_DOCUMENT_REFERENCES = 20_000
MARKDOWN_LINK_RE = re.compile(r"\]\(<?([^\s)>]+)>?(?:\s+['\"][^)]*['\"])?\)")
BACKTICK_PATH_RE = re.compile(r"`([^`\r\n]{2,300})`")
DOCUMENT_SUFFIXES = {".md", ".rst", ".txt"}
PATH_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml",
    ".toml", ".md", ".rst", ".txt", ".sql", ".sh", ".bash", ".html", ".css",
}
SENSITIVE_PARTS = {
    ".env", ".env.local", ".env.production", "secrets", "secret", "credentials",
    "credential", "private", "token-store", "id_rsa", "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".secret"}


def _is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.casefold()
    return bool(parts & SENSITIVE_PARTS) or name in SENSITIVE_PARTS or any(
        name.endswith(suffix) for suffix in SENSITIVE_SUFFIXES
    )


def _read_exact_blob(
    context: AtlasContext,
    path: str,
    expected_sha: str,
    limit: int,
) -> bytes:
    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"Unable to read exact tracked blob for {path}")

    raw = result.stdout
    if len(raw) > limit:
        raise ValueError(
            f"Exact source blob exceeds the configured byte limit: {path}"
        )

    actual_sha = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()
    if actual_sha != expected_sha:
        raise ValueError(f"Git blob identity mismatch for {path}")

    return raw


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for entry in context.tracked_entries:
        path = normalize_repo_path(str(entry.get("path", "")))
        if path in result:
            raise ValueError(
                f"Duplicate tracked path in repository snapshot: {path}"
            )
        result[path] = entry

    return result


def _resolve_reference(
    source_path: str,
    raw_reference: str,
) -> tuple[str | None, str, str | None]:
    value = raw_reference.strip().strip("<>")

    if not value or value.startswith(
        ("#", "mailto:", "javascript:", "data:")
    ):
        return None, "NON_REPOSITORY_REFERENCE", None

    parsed = urlsplit(value)

    if parsed.scheme in {"http", "https"}:
        # Keep only the origin. Query, fragment and path data can contain
        # signed tokens, credentials or user-specific identifiers.
        host = parsed.hostname or ""
        try:
            if parsed.port:
                host = f"{host}:{parsed.port}"
        except ValueError:
            return None, "INVALID_EXTERNAL_URL", None

        safe_url = f"{parsed.scheme}://{host}"
        return None, "EXTERNAL_URL_NOT_FETCHED", safe_url

    if parsed.scheme or value.startswith("//"):
        return None, "UNSUPPORTED_URI_SCHEME", None

    target = value.split("#", 1)[0].split("?", 1)[0].strip()
    if not target:
        return None, "DOCUMENT_LOCAL_ANCHOR", None

    if target.startswith("/"):
        candidate = target.lstrip("/")
    else:
        candidate = posixpath.normpath(
            posixpath.join(posixpath.dirname(source_path), target)
        )

    if (
        candidate in {".", ".."}
        or candidate.startswith("../")
        or candidate.startswith("/")
    ):
        return None, "REFERENCE_ESCAPES_REPOSITORY", None

    try:
        normalized = normalize_repo_path(candidate)
    except (ValueError, AtlasSecurityError):
        return None, "UNSAFE_OR_NON_CANONICAL_REFERENCE", None

    return normalized, "REPOSITORY_PATH", None


def extract_document_references(context: AtlasContext) -> dict[str, Any]:
    """Resolve Markdown/text references against exact tracked Git objects."""
    entries = _entry_map(context)

    documents = [
        (path, item)
        for path, item in entries.items()
        if str(item.get("mode", "")) in {"100644", "100755"}
        and not _is_sensitive_path(path)
        and PurePosixPath(path).suffix.casefold() in DOCUMENT_SUFFIXES
        and not path.startswith((".git/", "node_modules/"))
    ]

    tracked: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    external: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    scanned_bytes = 0
    truncated = False

    for source_path, entry in sorted(
        documents,
        key=lambda item: item[0].casefold(),
    ):
        declared_size = entry.get("byte_size")

        if isinstance(declared_size, int) and declared_size > MAX_DOCUMENT_BYTES:
            skipped.append({
                "path": source_path,
                "reason": "PER_DOCUMENT_BYTE_BUDGET_EXCEEDED",
            })
            continue

        if scanned_bytes >= MAX_TOTAL_DOCUMENT_BYTES:
            skipped.append({
                "path": source_path,
                "reason": "TOTAL_DOCUMENT_BYTE_BUDGET_EXCEEDED",
            })
            truncated = True
            continue

        blob_sha = str(entry.get("object_sha", ""))
        raw = _read_exact_blob(
            context,
            source_path,
            blob_sha,
            MAX_DOCUMENT_BYTES,
        )
        scanned_bytes += len(raw)

        try:
            content = raw.decode("utf-8-sig")
        except UnicodeError:
            skipped.append({
                "path": source_path,
                "reason": "UNSUPPORTED_DOCUMENT_ENCODING",
            })
            continue

        matches: list[tuple[str, int, str]] = []

        for pattern, kind in (
            (MARKDOWN_LINK_RE, "MARKDOWN_LINK"),
            (BACKTICK_PATH_RE, "BACKTICK_PATH"),
        ):
            for match in pattern.finditer(content):
                raw_target = match.group(1).strip()
                suffix = PurePosixPath(
                    raw_target.split("#", 1)[0].split("?", 1)[0]
                ).suffix.casefold()

                if (
                    kind == "BACKTICK_PATH"
                    and "/" not in raw_target
                    and suffix not in PATH_SUFFIXES
                ):
                    continue

                line_number = content.count("\n", 0, match.start()) + 1
                matches.append((raw_target, line_number, kind))

        for raw_target, line_number, kind in matches:
            if (
                len(tracked) + len(unresolved) + len(external)
                >= MAX_DOCUMENT_REFERENCES
            ):
                truncated = True
                break

            target, resolution, safe_external = _resolve_reference(
                source_path,
                raw_target,
            )
            provenance = {
                "source_path": source_path,
                "source_blob_sha": blob_sha,
                "line_number": line_number,
                "reference_kind": kind,
            }

            if resolution == "EXTERNAL_URL_NOT_FETCHED":
                external.append({
                    **provenance,
                    "url": safe_external,
                    "freshness_status": "UNKNOWN_NOT_FETCHED",
                })
                continue

            if resolution in {
                "NON_REPOSITORY_REFERENCE",
                "DOCUMENT_LOCAL_ANCHOR",
            }:
                continue

            if target is None:
                unresolved.append({
                    **provenance,
                    "reason": resolution,
                    "target_path": None,
                })
                continue

            target_entry = entries.get(target)
            if target_entry is None:
                unresolved.append({
                    **provenance,
                    "target_path": target,
                    "reason": "UNRESOLVED_TRACKED_REFERENCE_NOT_GUESSED",
                })
                continue

            if _is_sensitive_path(target):
                unresolved.append({
                    **provenance,
                    "target_path": target,
                    "reason": "SENSITIVE_TARGET_REDACTED",
                })
                continue

            tracked.append({
                **provenance,
                "target_path": target,
                "target_blob_sha": target_entry.get("object_sha"),
                "target_mode": target_entry.get("mode"),
                "resolution_status": "TRACKED_EXACT_PATH_AND_SHA",
            })

    sort_key = lambda item: (
        item["source_path"].casefold(),
        item["line_number"],
        str(item.get("target_path", item.get("url", ""))).casefold(),
    )
    tracked.sort(key=sort_key)
    unresolved.sort(key=sort_key)
    external.sort(key=sort_key)

    return {
        "tracked": tracked,
        "unresolved": unresolved,
        "external": external,
        "skipped_documents": skipped,
        "source_document_count": len(documents),
        "scanned_document_count": len(documents) - len(skipped),
        "scanned_bytes": scanned_bytes,
        "reference_limit": MAX_DOCUMENT_REFERENCES,
        "truncated": truncated,
        "status": (
            "PARTIAL"
            if unresolved or skipped or truncated or external
            else "COMPLETE"
        ),
    }


def _state_records(value: Any, section: str) -> list[dict[str, Any]]:
    if value is None:
        return []

    if not isinstance(value, list):
        raise ValueError(
            f"state.requirements.{section} must be a list"
        )

    records: list[dict[str, Any]] = []

    for index, item in enumerate(value):
        pointer = f"/requirements/{section}/{index}"

        if isinstance(item, dict):
            records.append({
                "requirement_id": (
                    item.get("id")
                    if isinstance(item.get("id"), str)
                    else None
                ),
                "requirement_text": item.get(
                    "text",
                    item.get("description", item.get("requirement")),
                ),
                "requirement_record": item,
                "source_pointer": pointer,
                "traceability_status": "UNKNOWN",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })
        elif isinstance(item, str):
            records.append({
                "requirement_id": None,
                "requirement_text": item,
                "source_pointer": pointer,
                "traceability_status": "UNKNOWN",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })
        else:
            records.append({
                "requirement_id": None,
                "requirement_text": None,
                "source_pointer": pointer,
                "traceability_status": "UNKNOWN",
                "record_status": "UNSUPPORTED_RECORD_TYPE",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })

    return records


def build_architecture_intelligence(
    context: AtlasContext,
    ownership_result: ModuleResult | None = None,
) -> ModuleResult:
    """Build architecture and requirements metadata from canonical state + Git tree."""
    entries = _entry_map(context)

    state_bytes = _read_exact_blob(
        context,
        "REOS_CONTROL_CENTER/data/state.json",
        context.state_blob_sha,
        20_000_000,
    )
    state = json.loads(state_bytes.decode("utf-8-sig"))

    if not isinstance(state, dict):
        raise ValueError("Canonical state.json root must be an object")

    architecture_state = state.get("architecture", {})
    if not isinstance(architecture_state, dict):
        architecture_state = {}

    approved = architecture_state.get("approved", [])
    pending = architecture_state.get("pending", [])

    if not isinstance(approved, list) or not isinstance(pending, list):
        raise ValueError(
            "state.architecture.approved and pending must be lists"
        )

    approved_records = [
        {
            "id": item.get("id"),
            "name": item.get("name"),
            "status": item.get("status"),
            "source_path": "REOS_CONTROL_CENTER/data/state.json",
            "source_blob_sha": context.state_blob_sha,
        }
        for item in approved
        if isinstance(item, dict)
    ]

    requirements_state = state.get("requirements", {})
    if not isinstance(requirements_state, dict):
        requirements_state = {}

    business = _state_records(
        requirements_state.get("business", []),
        "business",
    )
    technical = _state_records(
        requirements_state.get("technical", []),
        "technical",
    )

    architecture_paths = [
        path
        for path in sorted(entries)
        if not _is_sensitive_path(path)
        and any(
            token in path.casefold()
            for token in (
                "/architecture/",
                "/plans/",
                "blueprint",
                "architecture",
                "implementation_plan",
            )
        )
        and path != "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
    ]

    document_references = extract_document_references(context)

    owner_summary = {
        "status": ownership_result.status.value if ownership_result else "UNKNOWN",
        "owner_module": ownership_result.module if ownership_result else None,
        "source_output_fingerprint": (
            ownership_result.output_fingerprint if ownership_result else None
        ),
    }

    architecture = {
        "approved_architecture": approved_records,
        "pending_architecture_count": len(pending),
        "architecture_locked": bool(architecture_state.get("locked", False)),
        "tracked_architecture_documents": [
            {
                "path": path,
                "blob_sha": entries[path].get("object_sha"),
                "mode": entries[path].get("mode"),
                "source_status": "TRACKED",
            }
            for path in architecture_paths
        ],
        "architecture_owner_keys": ["acrl_t02", "acrl_t05", "acrl_t10"],
        "ownership_intelligence": owner_summary,
        "authority_note": (
            "state.json remains the sole execution/task status authority; "
            "this index is derived and source-SHA-bound."
        ),
    }

    requirements = {
        "source_path": "REOS_CONTROL_CENTER/data/state.json",
        "source_blob_sha": context.state_blob_sha,
        "business": business,
        "technical": technical,
        "traceability_status": (
            "UNKNOWN_UNTIL_IMPLEMENTATION_TEST_AND_CI_LINKS_ARE_VERIFIED"
        ),
        "requirement_ids_invented": False,
    }

    warnings: list[str] = []
    status = ModuleStatus.CURRENT

    if any(
        item.get("requirement_id") is None
        for item in business + technical
    ):
        status = ModuleStatus.PARTIAL
        warnings.append(
            "Requirements without declared IDs retain JSON-pointer "
            "provenance; no IDs were invented."
        )

    if document_references["status"] != "COMPLETE":
        status = ModuleStatus.PARTIAL
        warnings.append(
            "Unresolved, external, skipped or truncated document "
            "references remain explicit."
        )

    records = ({
        "architecture": architecture,
        "requirements": requirements,
        "documentation_references": document_references,
    },)

    return make_module_result(
        "architecture_intelligence",
        status,
        records=records,
        findings=tuple(warnings) or (
            "Architecture and requirement references are bound to exact canonical Git blobs.",
        ),
        sources=(SourceReference(
            path="REOS_CONTROL_CENTER/data/state.json",
            blob_sha=context.state_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="CANONICAL_STATE_SOURCE_FOR_ARCHITECTURE_AND_REQUIREMENTS",
        ),),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "ownership": owner_summary,
        },
        metrics={
            "architecture_document_count": len(architecture_paths),
            "business_requirement_count": len(business),
            "technical_requirement_count": len(technical),
            "tracked_document_references": len(document_references["tracked"]),
            "unresolved_document_references": len(document_references["unresolved"]),
        },
    )


__all__ = [
    "build_architecture_intelligence",
    "extract_document_references",
]
