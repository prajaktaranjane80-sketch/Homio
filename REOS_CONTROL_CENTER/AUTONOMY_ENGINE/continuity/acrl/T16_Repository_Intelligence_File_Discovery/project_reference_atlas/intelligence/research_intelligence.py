"""Research adapter reusing the existing cache, policy and gate owners."""
from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
import sys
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


def _entries(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = item

    return result


def _read_exact_blob(
    context: AtlasContext,
    path: str,
    expected_sha: str,
    maximum_bytes: int,
) -> bytes:
    result = __import__("subprocess").run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=__import__("subprocess").PIPE,
        stderr=__import__("subprocess").PIPE,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise ValueError(f"Unable to read exact research owner blob: {path}")

    raw = result.stdout
    if len(raw) > maximum_bytes:
        raise ValueError(f"Research source exceeds byte limit: {path}")

    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()
    if actual != expected_sha:
        raise ValueError(f"Research source blob SHA mismatch: {path}")

    return raw


def _load_research_owners(root: Path) -> dict[str, Any]:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    cache_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.research.research_cache"
    )
    gate_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.research.research_gate"
    )
    policy_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.research.research_policy"
    )

    return {
        "ResearchCache": cache_module.ResearchCache,
        "ResearchGate": gate_module.ResearchGate,
        "ResearchRequirement": gate_module.ResearchRequirement,
        "ResearchEvidence": gate_module.ResearchEvidence,
        "normalize_sources": gate_module.normalize_sources,
        "research_requirement": policy_module.research_requirement,
    }


def _read_existing_cache(path: Path) -> tuple[str, dict[str, Any] | None, str | None]:
    """Validate cache bytes before invoking the legacy cache owner.

    The existing ResearchCache maps corrupt JSON to an empty object, so the
    adapter must check the bytes first and re-check them after every read.
    """
    if not path.exists():
        return "NOT_FOUND", None, None
    if not path.is_file():
        return "INVALID_NOT_A_REGULAR_FILE", None, None
    if not path.parent.is_dir():
        return "INVALID_PARENT_DIRECTORY_MISSING", None, None
    if path.stat().st_size > MAX_CACHE_BYTES:
        return "INVALID_BYTE_LIMIT_EXCEEDED", None, None

    try:
        raw = path.read_bytes()
        if len(raw) > MAX_CACHE_BYTES:
            return "INVALID_BYTE_LIMIT_EXCEEDED", None, None
        payload = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return "INVALID_CORRUPT_OR_UNREADABLE", None, None

    if not isinstance(payload, dict):
        return "INVALID_ROOT_MUST_BE_OBJECT", None, None

    digest = hashlib.sha256(raw).hexdigest()
    return "VALID_JSON_OBJECT", payload, digest


def _safe_record_summary(
    record: Any,
    *,
    source_normalizer: Any,
) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        return {
            "entry_found": False,
            "record_status": "UNKNOWN_INVALID_CACHE_RECORD",
        }

    sources_value = record.get("sources", ())
    if not isinstance(sources_value, (list, tuple)):
        sources_value = ()

    sources = source_normalizer(sources_value)
    topics_value = record.get("topics", record.get("matched_topics", ()))
    if not isinstance(topics_value, (list, tuple)):
        topics_value = ()

    topics = tuple(
        item.strip()
        for item in topics_value
        if isinstance(item, str) and item.strip()
    )

    # Do not copy research content into Atlas.
    canonical_summary = {
        "status": record.get("status"),
        "verified": record.get("verified") is True,
        "freshness_status": record.get("freshness_status", "UNKNOWN"),
        "retrieved_at": record.get("retrieved_at"),
        "source_count": len(sources),
        "topic_count": len(topics),
        "source_fingerprint": hashlib.sha256(
            json.dumps(
                list(sources),
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
    }
    canonical_summary["record_fingerprint"] = hashlib.sha256(
        json.dumps(
            canonical_summary,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()

    return {
        "entry_found": True,
        **canonical_summary,
    }


def build_research_intelligence(
    context: AtlasContext,
    *,
    cache_path: Path | str | None = None,
    requested_topics: Sequence[str] = (),
) -> ModuleResult:
    """Index research owners and read an existing cache without creating it."""
    entries = _entries(context)
    owner_records: list[dict[str, Any]] = []
    sources: list[SourceReference] = []
    missing: list[str] = []

    for filename in RESEARCH_OWNER_FILES:
        path = f"{RESEARCH_ROOT}/{filename}"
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
            "source_status": "TRACKED_EXACT_GIT_BLOB",
        }

        if filename == "source_policy.json":
            try:
                policy = json.loads(raw.decode("utf-8-sig"))
                if not isinstance(policy, dict):
                    raise ValueError("source_policy.json root must be an object")
                record["policy_tiers"] = sorted(
                    key for key in policy
                    if key.startswith("tier_")
                )
                record["policy_rule_present"] = isinstance(
                    policy.get("rule"),
                    str,
                )
                record["policy_parse_status"] = "VALID"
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

    cache_path_status = (
        "NOT_CONFIGURED"
        if cache_path is None
        else "CONFIGURED_EXTERNAL_RUNTIME_CACHE"
    )
    cache_summary: dict[str, Any] = {
        "configured": cache_path is not None,
        "path_published": False,
        "cache_created": False,
        "new_research_database_created": False,
        "owner": RESEARCH_ROOT + "/research_cache.py",
    }

    cache_payload: dict[str, Any] | None = None
    cache_digest: str | None = None

    if cache_path is None:
        cache_status = "UNKNOWN_NO_EXISTING_CACHE_PATH_SUPPLIED"
    else:
        cache_status, cache_payload, cache_digest = _read_existing_cache(
            Path(cache_path)
        )

    cache_summary.update({
        "status": cache_status,
        "cache_file_sha256": cache_digest,
        "entry_count": (
            len(cache_payload)
            if isinstance(cache_payload, dict)
            else None
        ),
    })

    topic_results: list[dict[str, Any]] = []
    cache_owner_invoked = False
    gate_owner_invoked = False
    runtime_errors: list[str] = []

    if cache_path is not None and cache_status == "VALID_JSON_OBJECT":
        try:
            owners = _load_research_owners(context.repository_root)
            cache_file = Path(cache_path)

            # The parent directory and file already exist; no cache is created.
            cache_owner = owners["ResearchCache"](cache_file)
            gate_owner = owners["ResearchGate"]()
            cache_owner_invoked = True

            for topic in requested_topics:
                if not isinstance(topic, str) or not topic.strip():
                    topic_results.append({
                        "topic": None,
                        "status": "INVALID_EMPTY_TOPIC",
                    })
                    continue

                normalized_topic = topic.strip()
                decision = owners["research_requirement"](normalized_topic)
                cached_record = cache_owner.get(normalized_topic)

                # Protect against mutation between the raw validation and
                # the existing ResearchCache.get() call.
                after = cache_file.read_bytes()
                after_digest = hashlib.sha256(after).hexdigest()
                if after_digest != cache_digest:
                    topic_results.append({
                        "topic": normalized_topic,
                        "status": "UNKNOWN_CACHE_CHANGED_DURING_READ",
                    })
                    continue

                summary = _safe_record_summary(
                    cached_record,
                    source_normalizer=owners["normalize_sources"],
                )

                sources_value = (
                    cached_record.get("sources", ())
                    if isinstance(cached_record, Mapping)
                    else ()
                )
                topics_value = (
                    cached_record.get(
                        "topics",
                        cached_record.get("matched_topics", ()),
                    )
                    if isinstance(cached_record, Mapping)
                    else ()
                )

                if not isinstance(sources_value, (list, tuple)):
                    sources_value = ()
                if not isinstance(topics_value, (list, tuple)):
                    topics_value = ()

                normalized_sources = owners["normalize_sources"](
                    sources_value
                )
                normalized_topics = tuple(
                    item.strip()
                    for item in topics_value
                    if isinstance(item, str) and item.strip()
                )

                cache_verified = (
                    isinstance(cached_record, Mapping)
                    and cached_record.get("verified") is True
                    and cached_record.get("freshness_status") == "CURRENT"
                )

                requirement = owners["ResearchRequirement"](
                    required=decision.required,
                    # The existing source policy contains no minimum-source
                    # field; do not invent one.
                    minimum_sources=0,
                    required_topics=tuple(decision.reasons),
                )
                evidence = owners["ResearchEvidence"](
                    sources=normalized_sources,
                    topics=normalized_topics,
                    verified=cache_verified,
                    metadata={
                        "cache_record_fingerprint": summary.get(
                            "record_fingerprint"
                        )
                    },
                )

                gate_result = gate_owner.evaluate(
                    requirement,
                    evidence,
                )
                gate_owner_invoked = True

                topic_results.append({
                    "topic": normalized_topic,
                    "research_required": decision.required,
                    "research_reasons": list(decision.reasons),
                    "cache": summary,
                    "gate": {
                        "allowed": gate_result.allowed,
                        "reason": gate_result.reason,
                        "source_count": gate_result.source_count,
                        "missing_topics": list(gate_result.missing_topics),
                    },
                    "freshness_claim": (
                        "CURRENT"
                        if cache_verified
                        else "UNKNOWN_OR_NOT_CURRENT"
                    ),
                })

        except Exception as exc:
            runtime_errors.append(
                f"Existing research owner failed: {type(exc).__name__}."
            )

    else:
        for topic in requested_topics:
            topic_results.append({
                "topic": topic if isinstance(topic, str) else None,
                "status": "UNKNOWN_CACHE_UNAVAILABLE_OR_UNVALIDATED",
            })

    if runtime_errors:
        status = ModuleStatus.FAILED
    elif missing:
        status = ModuleStatus.PARTIAL
    elif cache_path is None or cache_status != "VALID_JSON_OBJECT":
        status = ModuleStatus.UNKNOWN
    elif requested_topics and not gate_owner_invoked:
        status = ModuleStatus.PARTIAL
    elif not requested_topics:
        status = ModuleStatus.UNKNOWN
    else:
        status = ModuleStatus.PARTIAL

    data = {
        "existing_research_owners": owner_records,
        "missing_or_invalid_owner_sources": missing,
        "cache": cache_summary,
        "topics": topic_results,
        "research_policy": {
            "policy_owner": "EXISTING_RESEARCH_GATE_AND_SOURCE_POLICY",
            "research_cache_owner": "EXISTING_RESEARCH_CACHE",
            "cache_owner_invoked": cache_owner_invoked,
            "gate_owner_invoked": gate_owner_invoked,
            "new_cache_created": False,
            "new_database_created": False,
            "corrupt_cache_is_not_empty_valid_cache": True,
            "minimum_source_threshold_invented": False,
        },
    }

    return make_module_result(
        "research_intelligence",
        status,
        records=(data,),
        findings=(
            "Existing ResearchCache, research_requirement and ResearchGate owners are reused.",
            "Cache bytes are validated before the legacy cache reader is invoked.",
            "Research cache paths are never invented, and Atlas never writes to the cache.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "cache_path_supplied": cache_path is not None,
            "requested_topics": list(requested_topics),
        },
        errors=tuple(runtime_errors),
        metrics={
            "research_owner_files_found": len(owner_records),
            "research_owner_files_missing_or_invalid": len(missing),
            "requested_topic_count": len(topic_results),
            "cache_owner_invoked": cache_owner_invoked,
            "research_gate_invoked": gate_owner_invoked,
        },
    )


__all__ = ["build_research_intelligence"]
