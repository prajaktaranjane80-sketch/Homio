
"""Architecture, approved-reference, requirements and document-link adapter.

Only source-backed references are indexed. Relative links are resolved within
the repository boundary; deleted/untracked destinations remain unresolved and
are never replaced by a guessed path.
"""
from __future__ import annotations

import hashlib
import posixpath
import re
import subprocess
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
    is_sensitive_path,
    validate_relative_path,
)

MAX_DOCUMENT_BYTES = 1_000_000
MAX_TOTAL_DOCUMENT_BYTES = 40_000_000
MAX_DOCUMENT_REFERENCES = 20_000
MARKDOWN_LINK_RE = re.compile(r"\]\(<?([^\s)>]+)>?(?:\s+['\"][^)]*['\"])?\)")
BACKTICK_PATH_RE = re.compile(r"`([^`\r\n]{2,300})`")
PATH_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml",
    ".toml", ".md", ".rst", ".txt", ".sql", ".sh", ".bash", ".html", ".css",
}


def _state_list(value: Any, section: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"state.requirements.{section} must be a list")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        if isinstance(item, dict):
            record = dict(item)
            source_pointer = f"/requirements/{section}/{index}"
            declared_id = record.get("id")
            result.append({
                "requirement_id": declared_id if isinstance(declared_id, str) else None,
                "requirement_text": record.get("text", record.get("description", record.get("requirement"))),
                "requirement_record": record,
                "source_pointer": source_pointer,
                "traceability_status": "UNKNOWN",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })
        elif isinstance(item, str):
            result.append({
                "requirement_id": None,
                "requirement_text": item,
                "source_pointer": f"/requirements/{section}/{index}",
                "traceability_status": "UNKNOWN",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })
        else:
            result.append({
                "requirement_id": None,
                "requirement_text": None,
                "source_pointer": f"/requirements/{section}/{index}",
                "traceability_status": "UNKNOWN",
                "record_status": "UNSUPPORTED_RECORD_TYPE",
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
            })
    return result


def _read_document_blob(context: AtlasContext, path: str, expected_sha: str) -> bytes:
    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"Unable to read exact tracked document blob: {path}")
    raw = result.stdout
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
    if actual != expected_sha:
        raise ValueError(f"Document blob SHA mismatch: {path}")
    return raw


def _resolve_reference(source_path: str, raw_reference: str) -> tuple[str | None, str]:
    value = raw_reference.strip().strip("<>")
    if not value or value.startswith(("#", "mailto:", "javascript:")):
        return None, "NON_REPOSITORY_REFERENCE"
    parsed = urlsplit(value)
    if parsed.scheme in {"http", "https"}:
        return value, "EXTERNAL_URL"
    if parsed.scheme or value.startswith("//"):
        return None, "UNSUPPORTED_URI_SCHEME"
    target = value.split("#", 1)[0].split("?", 1)[0].strip()
    if not target:
        return None, "DOCUMENT_LOCAL_ANCHOR"
    if target.startswith("/"):
        candidate = target.lstrip("/")
    else:
        candidate = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))
    if candidate in {".", ".."} or candidate.startswith("../") or candidate.startswith("/"):
        return None, "REFERENCE_ESCAPES_REPOSITORY"
    try:
        validate_relative_path(candidate)
    except ValueError:
        return None, "UNSAFE_OR_NON_CANONICAL_REFERENCE"
    return candidate, "REPOSITORY_PATH"


def extract_document_references(context: AtlasContext) -> dict[str, Any]:
    entries = context.entry_by_path
    documents = [
        item for item in context.entries
        if item.is_regular_file
        and not is_sensitive_path(item.path)
        and PurePosixPath(item.path).suffix.casefold() in {".md", ".rst", ".txt"}
        and not item.path.startswith((".git/", "node_modules/"))
    ]
    tracked: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    external: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    total_bytes = 0
    truncated = False
    for entry in sorted(documents, key=lambda item: item.path.casefold()):
        if entry.size_bytes is not None and entry.size_bytes > MAX_DOCUMENT_BYTES:
            skipped.append({"path": entry.path, "reason": "PER_DOCUMENT_BYTE_BUDGET_EXCEEDED"})
            continue
        if total_bytes >= MAX_TOTAL_DOCUMENT_BYTES:
            skipped.append({"path": entry.path, "reason": "TOTAL_DOCUMENT_BYTE_BUDGET_EXCEEDED"})
            truncated = True
            continue
        raw = _read_document_blob(context, entry.path, entry.object_sha)
        if len(raw) > MAX_DOCUMENT_BYTES:
            skipped.append({"path": entry.path, "reason": "ACTUAL_DOCUMENT_BYTE_BUDGET_EXCEEDED"})
            continue
        total_bytes += len(raw)
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeError:
            skipped.append({"path": entry.path, "reason": "UNSUPPORTED_DOCUMENT_ENCODING"})
            continue
        matches: list[tuple[str, int, str]] = []
        for pattern in (MARKDOWN_LINK_RE, BACKTICK_PATH_RE):
            for match in pattern.finditer(content):
                candidate_text = match.group(1).strip()
                suffix = PurePosixPath(candidate_text.split("#", 1)[0].split("?", 1)[0]).suffix.casefold()
                if pattern is BACKTICK_PATH_RE and "/" not in candidate_text and suffix not in PATH_SUFFIXES:
                    continue
                line_number = content.count("\n", 0, match.start()) + 1
                matches.append((candidate_text, line_number, "MARKDOWN_LINK" if pattern is MARKDOWN_LINK_RE else "BACKTICK_PATH"))
        for raw_reference, line_number, reference_kind in matches:
            if len(tracked) + len(unresolved) + len(external) >= MAX_DOCUMENT_REFERENCES:
                truncated = True
                break
            target, kind = _resolve_reference(entry.path, raw_reference)
            source_identity = {
                "source_path": entry.path,
                "source_blob_sha": entry.object_sha,
                "line_number": line_number,
                "reference_kind": reference_kind,
                "raw_reference": raw_reference,
            }
            if kind == "EXTERNAL_URL" and target:
                external.append({
                    **source_identity,
                    "url": target,
                    "freshness_status": "UNKNOWN_EXTERNAL_URL_NOT_FETCHED",
                })
                continue
            if kind != "REPOSITORY_PATH" or target is None:
                if kind not in {"NON_REPOSITORY_REFERENCE", "DOCUMENT_LOCAL_ANCHOR"}:
                    unresolved.append({**source_identity, "reason": kind, "target_path": None})
                continue
            target_entry = entries.get(target)
            if target_entry is None:
                unresolved.append({
                    **source_identity,
                    "target_path": target,
                    "reason": "UNRESOLVED_TRACKED_REFERENCE_NOT_GUESSED",
                })
                continue
            tracked.append({
                **source_identity,
                "target_path": target,
                "target_blob_sha": target_entry.object_sha,
                "target_mode": target_entry.mode,
                "resolution_status": "TRACKED_EXACT_PATH_AND_SHA",
            })
    tracked.sort(key=lambda item: (item["source_path"].casefold(), item["line_number"], item["target_path"].casefold()))
    unresolved.sort(key=lambda item: (item["source_path"].casefold(), item["line_number"], item["raw_reference"]))
    external.sort(key=lambda item: (item["source_path"].casefold(), item["line_number"], item["url"]))
    return {
        "tracked": tracked,
        "unresolved": unresolved,
        "external": external,
        "skipped_documents": skipped,
        "source_document_count": len(documents),
        "scanned_document_count": len(documents) - len(skipped),
        "scanned_bytes": total_bytes,
        "reference_limit": MAX_DOCUMENT_REFERENCES,
        "truncated": truncated,
        "status": "PARTIAL" if unresolved or skipped or truncated or external else "COMPLETE",
    }


def build_architecture_intelligence(
    context: AtlasContext,
    ownership_result: ModuleResult | None = None,
) -> ModuleResult:
    paths = context.entry_by_path
    architecture_paths = [
        path for path in sorted(paths)
        if any(token in path.casefold() for token in (
            "/architecture/", "/plans/", "blueprint", "architecture", "implementation_plan"
        ))
        and path != "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
    ]
    architecture_state = context.state.get("architecture", {})
    if not isinstance(architecture_state, dict):
        architecture_state = {}
    approved = architecture_state.get("approved", [])
    pending = architecture_state.get("pending", [])
    if not isinstance(approved, list) or not isinstance(pending, list):
        raise ValueError("state architecture approved/pending values must be lists")
    approved_records = [
        {"id": item.get("id"), "name": item.get("name"), "status": item.get("status"),
         "source_path": "REOS_CONTROL_CENTER/data/state.json",
         "source_blob_sha": context.state_blob_sha}
        for item in approved if isinstance(item, dict)
    ]
    requirements_state = context.state.get("requirements", {})
    if not isinstance(requirements_state, dict):
        requirements_state = {}
    business_requirements = _state_list(requirements_state.get("business", []), "business")
    technical_requirements = _state_list(requirements_state.get("technical", []), "technical")

    document_references = extract_document_references(context)
    architecture = {
        "approved_architecture": approved_records,
        "pending_architecture_count": len(pending),
        "architecture_locked": bool(architecture_state.get("locked", False)),
        "tracked_architecture_documents": [
            {"path": path, "blob_sha": paths[path].object_sha,
             "mode": paths[path].mode, "source_status": "TRACKED"}
            for path in architecture_paths
        ],
        "architecture_owner_keys": ["acrl_t02", "acrl_t05", "acrl_t10"],
        "authority_note": "state.json remains the sole execution/task status authority; this index is derived and source-SHA-bound.",
    }
    requirements = {
        "source_path": "REOS_CONTROL_CENTER/data/state.json",
        "source_blob_sha": context.state_blob_sha,
        "business": business_requirements,
        "technical": technical_requirements,
        "traceability_status": "UNKNOWN_UNTIL_IMPLEMENTATION_TEST_AND_CI_LINKS_ARE_VERIFIED",
        "requirement_ids_invented": False,
    }
    warnings: list[str] = []
    status = ModuleStatus.COMPLETE
    if any(item.get("requirement_id") is None for item in business_requirements + technical_requirements):
        status = ModuleStatus.PARTIAL
        warnings.append("Requirements without explicit IDs retain stable JSON-pointer provenance; no project requirement IDs were invented.")
    if document_references["status"] != "COMPLETE":
        status = ModuleStatus.PARTIAL
        warnings.append("Unresolved, external or skipped document links remain explicit; no deleted or external destination was guessed or marked fresh.")
    return make_module_result(
        "architecture_intelligence", status,
        {"architecture": architecture, "requirements": requirements,
         "documentation_references": document_references},
        sources=(context.source_ref("REOS_CONTROL_CENTER/data/state.json", "approved architecture and requirement authority"),),
        warnings=tuple(warnings),
    )


__all__ = ["build_architecture_intelligence", "extract_document_references"]
