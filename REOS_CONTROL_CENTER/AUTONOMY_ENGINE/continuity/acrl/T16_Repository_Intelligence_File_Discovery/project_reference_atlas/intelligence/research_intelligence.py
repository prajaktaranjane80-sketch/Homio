"""Research adapter reusing the existing HOMIO research and evidence owners."""

from __future__ import annotations

from datetime import datetime
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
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
from .acrl_integration.owner_loader import prepare_import_paths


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
    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=30,
    )

    if result.returncode != 0:
        raise ValueError(
            f"Unable to read exact research owner blob: {path}"
        )

    raw = result.stdout

    if len(raw) > maximum_bytes:
        raise ValueError(
            f"Research source exceeds byte limit: {path}"
        )

    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual != expected_sha:
        raise ValueError(
            f"Research source blob SHA mismatch: {path}"
        )

    return raw


def _load_research_owners(root: Path) -> dict[str, Any]:
    root_text = str(root.resolve())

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


def _read_existing_cache(
    path: Path,
) -> tuple[str, dict[str, Any] | None, str | None]:
    """Check cache bytes before the existing ResearchCache reader is called."""

    if path.is_symlink():
        return "INVALID_SYMLINK", None, None

    if not path.exists():
        return "NOT_FOUND", None, None

    if not path.is_file():
        return "INVALID_NOT_A_REGULAR_FILE", None, None

    try:
        if path.stat().st_size > MAX_CACHE_BYTES:
            return "INVALID_BYTE_LIMIT_EXCEEDED", None, None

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


def _owner_input_identity(
    owner_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Bind research reuse to exact existing research-owner file versions."""

    result = []

    for item in owner_records:
        path = item.get("path")
        blob_sha = item.get("blob_sha")

        if (
            isinstance(path, str)
            and path
            and isinstance(blob_sha, str)
            and len(blob_sha) == 40
        ):
            result.append({
                "path": path,
                "blob_sha": blob_sha,
                "authority": "EXISTING_HOMIO_RESEARCH_OWNER",
            })

    return sorted(result, key=lambda item: item["path"])


def _repository_root() -> Path:
    """Resolve the actual repository root instead of relying on cwd."""

    module_path = Path(__file__).resolve()

    for parent in module_path.parents:
        if (
            parent / "REOS_CONTROL_CENTER/data/state.json"
        ).is_file():
            return parent

    raise FileNotFoundError(
        "Canonical HOMIO repository root could not be resolved."
    )


def _t23_validate_source_identity(
    record: Mapping[str, Any],
) -> tuple[str, ...]:
    """Validate each cached source through the existing T23 contract."""

    repository_root = _repository_root()

    # Use the existing T16 owner loader's canonical path preparation.
    # It establishes both REOS_CONTROL_CENTER.* and AUTONOMY_ENGINE.*
    # import roots, matching the established ACRL integration convention.
    prepare_import_paths(repository_root)

    from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl.T23_Reference_Evidence_Resolution_Engine.evidence_identity import (
        fingerprint,
    )

    from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl.T23_Reference_Evidence_Resolution_Engine.evidence_models import (
        EvidenceAuthority,
        EvidenceReference,
        EvidenceStatus,
        EvidenceType,
    )

    from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl.T23_Reference_Evidence_Resolution_Engine.evidence_policy import (
        EvidencePolicy,
    )

    from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl.T23_Reference_Evidence_Resolution_Engine.evidence_validation import (
        validate_evidence,
    )

    source_identity = record.get("source_identity")
    record_fingerprint = record.get("record_fingerprint")
    finding = record.get("finding")

    if (
        not isinstance(source_identity, (list, tuple))
        or not source_identity
        or not isinstance(finding, Mapping)
        or not isinstance(record_fingerprint, str)
        or len(record_fingerprint) != 64
    ):
        raise ValueError(
            "Reusable finding has incomplete T23 provenance inputs."
        )

    policy = EvidencePolicy()

    status = (
        EvidenceStatus.CURRENT
        if record.get("freshness_status") == "CURRENT"
        else EvidenceStatus.STALE
    )

    source_labels: list[str] = []

    for sequence, source in enumerate(source_identity, start=1):
        if not isinstance(source, Mapping):
            raise ValueError(
                "Cached source identity must be an object."
            )

        source_name = next(
            (
                source.get(key)
                for key in (
                    "url",
                    "uri",
                    "reference",
                    "path",
                    "source_id",
                    "id",
                    "source_name",
                )
                if isinstance(source.get(key), str)
                and source[key].strip()
            ),
            None,
        )

        if not isinstance(source_name, str):
            raise ValueError(
                "Cached source identity has no URL, reference or path."
            )

        content_fingerprint = fingerprint({
            "finding": dict(finding),
            "source": dict(source),
        })

        evidence_id = (
            "RESEARCH-"
            + fingerprint({
                "finding_id": record.get("finding_id"),
                "source": dict(source),
            })[:32]
        )

        evidence = EvidenceReference(
            evidence_id=evidence_id,
            subject=str(
                record.get("finding_id")
                or record.get("query_fingerprint")
                or "RESEARCH_FINDING"
            ),
            evidence_type=EvidenceType.GENERAL,
            authority=EvidenceAuthority.GENERAL_EVIDENCE,
            status=status,
            source_layer="RESEARCH_CACHE",
            source_name=source_name,
            content_fingerprint=content_fingerprint,
            sequence=sequence,
            immutable=True,
            canonical=False,
            metadata_fingerprint=record_fingerprint,
        )

        validate_evidence(evidence, policy)
        source_labels.append(source_name)

    return tuple(sorted(set(source_labels)))


def _record_summary(
    record: Any,
    *,
    source_normalizer: Any,
) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        return {
            "entry_found": False,
            "record_status": "UNKNOWN_INVALID_CACHE_RECORD",
        }

    finding = record.get("finding")

    if not isinstance(finding, Mapping):
        finding = {}

    source_identity = record.get("source_identity")

    if not isinstance(source_identity, (list, tuple)):
        source_identity = ()

    labels = []

    for source in source_identity:
        if not isinstance(source, Mapping):
            continue

        label = next(
            (
                source.get(key)
                for key in (
                    "url",
                    "uri",
                    "reference",
                    "path",
                    "source_id",
                    "id",
                    "source_name",
                )
                if isinstance(source.get(key), str)
                and source[key].strip()
            ),
            None,
        )

        if isinstance(label, str):
            labels.append(label)

    normalized_labels = source_normalizer(labels)

    return {
        "entry_found": True,
        "finding_id": record.get("finding_id"),
        "query_fingerprint": record.get("query_fingerprint"),
        "scope": record.get("scope"),
        "scope_fingerprint": record.get("scope_fingerprint"),
        "source_identity": list(source_identity),
        "source_count": len(normalized_labels),
        "retrieved_at": record.get("retrieved_at"),
        "freshness_status": record.get(
            "freshness_status",
            "UNKNOWN",
        ),
        "freshness_rule": record.get("freshness_rule"),
        "expires_at": record.get("expires_at"),
        "validation_status": record.get(
            "validation_status",
            "UNKNOWN",
        ),
        "validation_provenance": record.get(
            "validation_provenance"
        ),
        "evidence_fingerprint": record.get("evidence_fingerprint"),
        "record_fingerprint": record.get("record_fingerprint"),
        "finding": {
            "conclusion": finding.get("conclusion"),
            "decision_supported": finding.get("decision_supported"),
            "verification_method": finding.get("verification_method"),
        },
    }


def _build_gate_evidence(
    record: Mapping[str, Any],
    *,
    lookup_status: str,
    source_labels: Sequence[str],
    source_normalizer: Any,
    evidence_factory: Any,
) -> Any:
    finding = record.get("finding")

    if not isinstance(finding, Mapping):
        finding = {}

    topics = record.get("topics")

    if not isinstance(topics, (list, tuple)):
        topics = (record.get("category", ""),)

    provenance = record.get("validation_provenance")

    if not isinstance(provenance, Mapping):
        provenance = {}

    freshness_status = record.get(
        "freshness_status",
        "UNKNOWN",
    )

    if lookup_status == "STALE":
        freshness_status = "STALE"

    metadata = {
        "source_identity": record.get("source_identity", ()),
        "source_fingerprint": record.get("source_fingerprint"),
        "scope": record.get("scope"),
        "scope_fingerprint": record.get("scope_fingerprint"),
        "retrieved_at": record.get("retrieved_at"),
        "freshness_status": freshness_status,
        "freshness_rule": record.get("freshness_rule"),
        "expires_at": record.get("expires_at"),
        "validation_provenance": dict(provenance),
        "validation_status": record.get(
            "validation_status",
            "UNKNOWN",
        ),
        "evidence_fingerprint": record.get("evidence_fingerprint"),
        "record_fingerprint": record.get("record_fingerprint"),
    }

    return evidence_factory(
        sources=source_normalizer(source_labels),
        topics=tuple(
            item.strip()
            for item in topics
            if isinstance(item, str) and item.strip()
        ),
        verified=(
            provenance.get("status") == "VERIFIED"
            and record.get("validation_status") == "VERIFIED"
        ),
        metadata=metadata,
    )


def build_research_intelligence(
    context: AtlasContext,
    *,
    cache_path: Path | str | None = None,
    requested_topics: Sequence[str] = (),
    requested_scope: Mapping[str, Any] | str | None = None,
    invalidated_paths: Sequence[str] = (),
    now: datetime | str | None = None,
) -> ModuleResult:
    """Invoke existing research owners against a supplied cache only.

    ``invalidated_paths`` receives validated changed paths from the existing
    T14 ResumeAssessment. This adapter does not implement a second dependency
    graph or research cache.
    """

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
                    raise ValueError(
                        "source_policy.json root must be an object"
                    )

                record["policy_tiers"] = sorted(
                    key
                    for key in policy
                    if key.startswith("tier_")
                )

                record["policy_rule_present"] = isinstance(
                    policy.get("rule"),
                    str,
                )

                record["policy_parse_status"] = "VALID"

            except (
                UnicodeError,
                json.JSONDecodeError,
                ValueError,
            ) as exc:
                record["policy_parse_status"] = "INVALID"
                record["failure_type"] = type(exc).__name__
                missing.append(path + ":INVALID_POLICY")

        else:
            try:
                compile(
                    raw.decode("utf-8-sig"),
                    path,
                    "exec",
                )

                record["syntax_status"] = "VALID"

            except (UnicodeError, SyntaxError) as exc:
                record["syntax_status"] = "INVALID"
                record["failure_type"] = type(exc).__name__
                missing.append(path + ":INVALID_SOURCE")

        owner_records.append(record)

        sources.append(
            SourceReference(
                path=path,
                blob_sha=blob_sha,
                source_commit_sha=context.source_commit_sha,
                authority="EXISTING_HOMIO_RESEARCH_OWNER",
            )
        )

    cache_summary: dict[str, Any] = {
        "configured": cache_path is not None,
        "path_published": False,
        "cache_created": False,
        "new_research_database_created": False,
        "owner": RESEARCH_ROOT + "/research_cache.py",
        "status": (
            "NOT_CONFIGURED"
            if cache_path is None
            else "NOT_CHECKED"
        ),
        "cache_file_sha256": None,
        "entry_count": None,
        "invalidation": {
            "authority": (
                "T14_Repository_Intelligence_Context."
                "ResumeAssessment.invalidated_paths"
            ),
            "invalidated_count": 0,
            "invalidated_finding_ids": [],
            "retained_count": None,
        },
    }

    cache_payload: dict[str, Any] | None = None
    cache_digest: str | None = None

    if cache_path is None:
        cache_status = "NOT_CONFIGURED"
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

    if (
        cache_path is not None
        and cache_status == "VALID_JSON_OBJECT"
        and not missing
    ):
        try:
            owners = _load_research_owners(
                context.repository_root
            )

            cache_file = Path(cache_path)
            cache_owner = owners["ResearchCache"](cache_file)
            gate_owner = owners["ResearchGate"]()

            default_scope: Mapping[str, Any] = {
                "repository": context.repository,
                "branch": context.branch,
            }

            active_scope = (
                default_scope
                if requested_scope is None
                else requested_scope
            )

            input_source_identity = _owner_input_identity(
                owner_records
            )

            if invalidated_paths:
                invalidation = cache_owner.invalidate_changed_sources(
                    tuple(invalidated_paths)
                )

                cache_owner_invoked = True

                cache_summary["invalidation"] = {
                    "authority": (
                        "T14_Repository_Intelligence_Context."
                        "ResumeAssessment.invalidated_paths"
                    ),
                    **invalidation,
                }

                current_raw = cache_file.read_bytes()
                cache_digest = hashlib.sha256(current_raw).hexdigest()

                cache_summary["cache_file_sha256"] = cache_digest

            for topic in requested_topics:
                if not isinstance(topic, str) or not topic.strip():
                    topic_results.append({
                        "topic": None,
                        "status": "INVALID_EMPTY_TOPIC",
                    })
                    continue

                normalized_topic = topic.strip()

                decision = owners["research_requirement"](
                    normalized_topic
                )

                category = (
                    decision.reasons[0]
                    if decision.reasons
                    else "general"
                )

                lookup = cache_owner.get_reusable(
                    query=normalized_topic,
                    category=category,
                    scope=active_scope,
                    input_source_identity=input_source_identity,
                    requirement_id=None,
                    now=now,
                )

                cache_owner_invoked = True

                lookup_status = lookup.get(
                    "status",
                    "INVALID",
                )

                cached_record = lookup.get("record")

                after = cache_file.read_bytes()
                after_digest = hashlib.sha256(after).hexdigest()

                cache_unchanged = after_digest == cache_digest

                if not cache_unchanged:
                    lookup_status = (
                        "UNKNOWN_CACHE_CHANGED_DURING_READ"
                    )
                    cached_record = None

                evidence = None
                source_labels: tuple[str, ...] = ()
                t23_status = "NOT_RUN"
                t23_reason = None

                if isinstance(cached_record, Mapping):
                    try:
                        source_labels = _t23_validate_source_identity(
                            cached_record
                        )

                        t23_status = "VALIDATED"

                        evidence = _build_gate_evidence(
                            cached_record,
                            lookup_status=lookup_status,
                            source_labels=source_labels,
                            source_normalizer=owners["normalize_sources"],
                            evidence_factory=owners["ResearchEvidence"],
                        )

                    except Exception as exc:
                        # Preserve the real exception so the Atlas result
                        # does not hide the failing owner/import boundary.
                        t23_status = "INVALID"
                        t23_reason = (
                            f"{type(exc).__name__}: {exc}"
                        )
                        evidence = None

                requirement = owners["ResearchRequirement"](
                    required=decision.required,
                    # source_policy.json has no configured minimum-source
                    # count. Do not invent one.
                    minimum_sources=0,
                    required_topics=tuple(decision.reasons),
                    require_current_freshness=decision.required,
                    require_validation_provenance=decision.required,
                    require_source_identity=decision.required,
                    required_scope_fingerprint=(
                        cached_record.get("scope_fingerprint")
                        if isinstance(cached_record, Mapping)
                        else None
                    ),
                )

                gate_result = gate_owner.evaluate(
                    requirement,
                    evidence,
                    evaluated_at=now,
                )

                gate_owner_invoked = True

                if not decision.required:
                    topic_status = "NOT_REQUIRED"
                elif t23_status == "INVALID":
                    topic_status = "PROVENANCE_INVALID"
                elif lookup_status == "STALE":
                    topic_status = "STALE"
                elif lookup_status == "INVALID":
                    topic_status = "INVALID"
                elif lookup_status != "REUSED":
                    topic_status = lookup_status
                elif gate_result.allowed:
                    topic_status = "REUSED"
                else:
                    topic_status = "GATE_REJECTED"

                summary = _record_summary(
                    cached_record,
                    source_normalizer=owners["normalize_sources"],
                )

                topic_results.append({
                    "topic": normalized_topic,
                    "category": category,
                    "research_required": decision.required,
                    "research_reasons": list(decision.reasons),
                    "status": topic_status,
                    "cache_lookup_status": lookup_status,
                    "cache": summary,
                    "t23": {
                        "status": t23_status,
                        "reason": t23_reason,
                        "validated_source_count": len(source_labels),
                    },
                    "gate": {
                        "allowed": gate_result.allowed,
                        "reason": gate_result.reason,
                        "source_count": gate_result.source_count,
                        "missing_topics": list(
                            gate_result.missing_topics
                        ),
                    },
                    "freshness_claim": (
                        "CURRENT"
                        if (
                            lookup_status == "REUSED"
                            and gate_result.allowed
                        )
                        else "STALE_OR_NOT_PROVEN"
                    ),
                })

        except Exception as exc:
            runtime_errors.append(
                "Existing research owner failed: "
                f"{type(exc).__name__}: {exc}"
            )

    else:
        for topic in requested_topics:
            topic_results.append({
                "topic": topic if isinstance(topic, str) else None,
                "status": "UNKNOWN_CACHE_UNAVAILABLE_OR_UNVALIDATED",
            })

    if cache_path is not None and Path(cache_path).is_file():
        try:
            final_raw = Path(cache_path).read_bytes()

            cache_summary["cache_file_sha256"] = hashlib.sha256(
                final_raw
            ).hexdigest()

            final_payload = json.loads(
                final_raw.decode("utf-8-sig")
            )

            cache_summary["entry_count"] = (
                len(final_payload)
                if isinstance(final_payload, dict)
                else None
            )

        except (OSError, UnicodeError, json.JSONDecodeError):
            cache_summary["status"] = (
                "INVALID_CHANGED_OR_CORRUPT_AT_READBACK"
            )

    if runtime_errors:
        status = ModuleStatus.FAILED

    elif missing:
        status = ModuleStatus.PARTIAL

    elif cache_status.startswith("INVALID"):
        status = ModuleStatus.PARTIAL

    elif cache_path is None or cache_status != "VALID_JSON_OBJECT":
        status = ModuleStatus.UNKNOWN

    elif not requested_topics:
        status = ModuleStatus.UNKNOWN

    elif all(
        item.get("status") in {"REUSED", "NOT_REQUIRED"}
        for item in topic_results
    ):
        status = ModuleStatus.CURRENT

    else:
        status = ModuleStatus.PARTIAL

    data = {
        "existing_research_owners": owner_records,
        "missing_or_invalid_owner_sources": missing,
        "cache": cache_summary,
        "topics": topic_results,
        "research_policy": {
            "policy_owner": (
                "EXISTING_RESEARCH_POLICY_AND_SOURCE_POLICY"
            ),
            "research_cache_owner": "EXISTING_RESEARCH_CACHE",
            "research_gate_owner": "EXISTING_RESEARCH_GATE",
            "cache_owner_invoked": cache_owner_invoked,
            "gate_owner_invoked": gate_owner_invoked,
            "t23_evidence_validation_used": any(
                item.get("t23", {}).get("status") == "VALIDATED"
                for item in topic_results
                if isinstance(item, Mapping)
            ),
            "t14_invalidated_paths_consumed": bool(invalidated_paths),
            "new_cache_created": False,
            "new_database_created": False,
            "corrupt_cache_is_not_empty_valid_cache": True,
            "minimum_source_threshold_invented": False,
            "cache_path_published": False,
        },
    }

    return make_module_result(
        "research_intelligence",
        status,
        records=(data,),
        findings=(
            "Existing ResearchCache, ResearchGate and ResearchPolicy owners are reused.",
            "Reusable findings are bound to query, scope and exact owner source identity.",
            "Freshness and validation provenance are checked independently of a verified boolean.",
            "T14 validated changed paths can invalidate only dependent research records.",
            "T23 validates each reused source identity through its existing evidence contract.",
            "Atlas stores a short verified conclusion and provenance, not complete source pages.",
            "No cache path is invented and Atlas never creates a new research database.",
        ),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": (
                context.source_snapshot_fingerprint
            ),
            "cache_path_supplied": cache_path is not None,
            "requested_topics": list(requested_topics),
            "requested_scope": (
                dict(requested_scope)
                if isinstance(requested_scope, Mapping)
                else requested_scope
            ),
            "invalidated_path_count": len(invalidated_paths),
        },
        errors=tuple(runtime_errors),
        metrics={
            "research_owner_files_found": len(owner_records),
            "research_owner_files_missing_or_invalid": len(missing),
            "requested_topic_count": len(topic_results),
            "cache_owner_invoked": cache_owner_invoked,
            "research_gate_invoked": gate_owner_invoked,
            "t23_source_validation_invoked": any(
                item.get("t23", {}).get("status") == "VALIDATED"
                for item in topic_results
                if isinstance(item, Mapping)
            ),
            "invalidated_research_finding_count": cache_summary[
                "invalidation"
            ].get("invalidated_count", 0),
        },
    )


__all__ = ["build_research_intelligence"]
