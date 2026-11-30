"""Research provenance and cache adapter; never creates a second cache."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

RESEARCH_ROOT = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research"
RESEARCH_OWNER_FILES = (
    "research_cache.py",
    "research_gate.py",
    "research_policy.py",
    "source_policy.json",
)
MAX_CACHE_BYTES = 20_000_000
MAX_POLICY_BYTES = 2_000_000


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for entry in context.tracked_entries:
        path = normalize_repo_path(str(entry.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = entry
    return result


def _read_exact_blob(
    context: AtlasContext,
    path: str,
    expected_sha: str,
    maximum_bytes: int,
) -> bytes:
    import subprocess
    import hashlib

    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"Unable to read research owner source: {path}")

    raw = result.stdout
    if len(raw) > maximum_bytes:
        raise ValueError(f"Research source exceeds byte limit: {path}")

    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()
    if actual != expected_sha:
        raise ValueError(f"Research source blob SHA mismatch: {path}")

    return raw


def _read_cache_file(path: Path) -> tuple[str, Any]:
    """Validate configured cache bytes before trusting the legacy cache owner.

    The existing ResearchCache may map corrupt JSON to an empty object.
    Therefore this boundary rejects corrupt or non-object JSON itself.
    """
    if not path.exists():
        return "NOT_FOUND", None
    if not path.is_file():
        return "INVALID_NOT_A_REGULAR_FILE", None
    if path.stat().st_size > MAX_CACHE_BYTES:
        return "INVALID_BYTE_LIMIT_EXCEEDED", None

    try:
        raw = path.read_bytes()
        if len(raw) > MAX_CACHE_BYTES:
            return "INVALID_BYTE_LIMIT_EXCEEDED", None
        value = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return "INVALID_CORRUPT_OR_UNREADABLE", None

    if not isinstance(value, dict):
        return "INVALID_ROOT_MUST_BE_OBJECT", None

    return "VALID_JSON_OBJECT", value


def build_research_intelligence(
    context: AtlasContext,
    *,
    cache_path: Path | str | None = None,
    requested_topics: Sequence[str] = (),
) -> ModuleResult:
    """Reconcile existing research policy/cache owners without inventing storage."""
    entries = _entry_map(context)
    owner_records: list[dict[str, Any]] = []
    sources: list[SourceReference] = []
    missing: list[str] = []

    for name in RESEARCH_OWNER_FILES:
        path = f"{RESEARCH_ROOT}/{name}"
        entry = entries.get(path)

        if entry is None:
            missing.append(path)
            continue

        blob_sha = str(entry.get("object_sha", ""))
        raw = _read_exact_blob(
            context,
            path,
            blob_sha,
            MAX_POLICY_BYTES,
        )

        record: dict[str, Any] = {
            "path": path,
            "blob_sha": blob_sha,
            "owner_role": (
                "EXISTING_RESEARCH_CACHE"
                if name == "research_cache.py"
                else "EXISTING_RESEARCH_POLICY_OR_GATE"
            ),
            "source_status": "TRACKED_EXACT_GIT_BLOB",
        }

        if name == "source_policy.json":
            try:
                policy = json.loads(raw.decode("utf-8-sig"))
                if not isinstance(policy, dict):
                    raise ValueError("Research source policy must be a JSON object")
                record["policy_parse_status"] = "VALID"
                record["policy_keys"] = sorted(policy)
            except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
                record["policy_parse_status"] = "INVALID"
                record["failure_type"] = type(exc).__name__
                missing.append(path + ":INVALID_POLICY")
        else:
            try:
                compile(raw.decode("utf-8-sig"), path, "exec")
                record["syntax_status"] = "VALID"
            except (UnicodeError, SyntaxError) as exc:
                record["syntax_status"] = "INVALID"
                record["failure_type"] = type(exc).__name__
                missing.append(path + ":INVALID_SOURCE")

        owner_records.append(record)
        sources.append(SourceReference(
            path=path,
            blob_sha=blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_HOMIO_RESEARCH_OWNER",
        ))

    cache_result: dict[str, Any] = {
        "configured": cache_path is not None,
        "storage_owner": (
            RESEARCH_ROOT + "/research_cache.py"
        ),
    }

    if cache_path is None:
        cache_result.update({
            "status": "UNKNOWN_NO_EXISTING_CACHE_PATH_SUPPLIED",
            "cache_created": False,
            "new_cache_created": False,
        })
    else:
        status, payload = _read_cache_file(Path(cache_path))
        cache_result.update({
            "status": status,
            "cache_created": False,
            "new_cache_created": False,
            "entry_count": len(payload) if isinstance(payload, dict) else None,
        })

    topics: list[dict[str, Any]] = []
    for topic in requested_topics:
        if not isinstance(topic, str) or not topic.strip():
            topics.append({
                "topic": None,
                "status": "INVALID_EMPTY_TOPIC",
            })
            continue

        topics.append({
            "topic": topic.strip(),
            "status": (
                "UNKNOWN_REQUIRES_EXISTING_RESEARCH_GATE_AND_EVIDENCE"
            ),
            "research_performed_by_atlas": False,
        })

    if missing:
        module_status = ModuleStatus.PARTIAL
    elif cache_path is None or topics:
        module_status = ModuleStatus.UNKNOWN
    elif cache_result["status"] != "VALID_JSON_OBJECT" and cache_path is not None:
        module_status = ModuleStatus.PARTIAL
    else:
        module_status = ModuleStatus.CURRENT

    data = {
        "existing_research_owners": owner_records,
        "missing_or_invalid_owner_sources": missing,
        "cache": cache_result,
        "topics": topics,
        "research_policy": {
            "policy_owner": "EXISTING_RESEARCH_GATE_AND_SOURCE_POLICY",
            "new_research_cache_created": False,
            "new_research_database_created": False,
            "corrupt_cache_is_not_empty_valid_cache": True,
        },
    }

    return make_module_result(
        "research_intelligence",
        module_status,
        records=(data,),
        findings=(
            "Existing ResearchCache, ResearchGate and source policy owners are retained.",
            "No durable cache path is invented and no new research store is created.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "cache_path_supplied": cache_path is not None,
            "requested_topic_count": len(requested_topics),
        },
        metrics={
            "research_owner_files_found": len(owner_records),
            "research_owner_files_missing_or_invalid": len(missing),
            "requested_topic_count": len(topics),
        },
    )


__all__ = ["build_research_intelligence"]
