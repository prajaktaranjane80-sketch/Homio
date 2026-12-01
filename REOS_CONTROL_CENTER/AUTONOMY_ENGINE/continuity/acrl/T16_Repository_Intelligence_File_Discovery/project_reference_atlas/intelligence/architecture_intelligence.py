
"""Source-bound architecture, requirements, and execution-context adapter.

Reuses T16's immutable Git snapshot and state.json as the sole task authority.
Traceability matches are exact and ambiguity is never guessed.
No repository code is executed and no source/test/CI verification is inferred.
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

STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"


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
        # Keep only the origin. Never retain path, query or fragment data:
        # those fields can contain signed tokens or user-specific values.
        host = parsed.hostname or ""
        try:
            if parsed.port:
                host = f"{host}:{parsed.port}"
        except ValueError:
            return None, "INVALID_EXTERNAL_URL", None

        return None, "EXTERNAL_URL_NOT_FETCHED", f"{parsed.scheme}://{host}"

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


def _traceability_index(value: Any) -> dict[str, Any]:
    """Index existing state.traceability records without inventing identifiers.

    The canonical requirement string is the join key. Duplicate exact-text
    records remain ambiguous and are never resolved by array order.
    """
    if value is None:
        value = []

    if not isinstance(value, list):
        raise ValueError("state.traceability must be a list when present")

    by_text: dict[str, list[dict[str, Any]]] = {}
    by_id: dict[str, list[dict[str, Any]]] = {}
    invalid: list[dict[str, Any]] = []

    for index, item in enumerate(value):
        pointer = f"/traceability/{index}"

        if not isinstance(item, Mapping):
            invalid.append({
                "source_pointer": pointer,
                "reason": "UNSUPPORTED_TRACEABILITY_RECORD_TYPE",
            })
            continue

        requirement_id = item.get("requirement_id")
        requirement_text = item.get("requirement")

        if not isinstance(requirement_id, str) or not requirement_id.strip():
            invalid.append({
                "source_pointer": pointer,
                "reason": "TRACEABILITY_REQUIREMENT_ID_MISSING",
            })
            continue

        if not isinstance(requirement_text, str) or not requirement_text.strip():
            invalid.append({
                "source_pointer": pointer,
                "requirement_id": requirement_id,
                "reason": "TRACEABILITY_REQUIREMENT_TEXT_MISSING",
            })
            continue

        record = {
            "requirement_id": requirement_id.strip(),
            "requirement": requirement_text,
            "status": item.get("status"),
            "architecture_ids": item.get("architecture_ids", []),
            "source_pointer": pointer,
        }

        by_text.setdefault(requirement_text, []).append(record)
        by_id.setdefault(requirement_id.strip(), []).append(record)

    return {
        "by_text": by_text,
        "by_id": by_id,
        "invalid_records": invalid,
        "record_count": len(value),
        "valid_record_count": sum(len(items) for items in by_id.values()),
    }


def _state_records(
    value: Any,
    section: str,
    *,
    traceability_index: Mapping[str, Any],
    approved_architecture_by_id: Mapping[str, Mapping[str, Any]],
    state_blob_sha: str,
) -> list[dict[str, Any]]:
    """Map state.requirements to exact state.traceability records."""
    if value is None:
        value = []

    if not isinstance(value, list):
        raise ValueError(
            f"state.requirements.{section} must be a list"
        )

    by_text = traceability_index.get("by_text", {})
    by_id = traceability_index.get("by_id", {})
    if not isinstance(by_text, Mapping) or not isinstance(by_id, Mapping):
        raise ValueError("Traceability index is malformed.")

    records: list[dict[str, Any]] = []

    for index, item in enumerate(value):
        pointer = f"/requirements/{section}/{index}"

        if isinstance(item, Mapping):
            raw_id = item.get("id", item.get("requirement_id"))
            requirement_id = (
                raw_id.strip()
                if isinstance(raw_id, str) and raw_id.strip()
                else None
            )
            requirement_text = item.get(
                "text",
                item.get("description", item.get("requirement")),
            )
            original_record: Mapping[str, Any] | None = item

        elif isinstance(item, str):
            requirement_id = None
            requirement_text = item
            original_record = None

        else:
            records.append({
                "requirement_id": None,
                "requirement_text": None,
                "source_pointer": pointer,
                "source_blob_sha": state_blob_sha,
                "traceability_status": "UNKNOWN_UNSUPPORTED_REQUIREMENT_RECORD",
                "architecture_ids": [],
                "architecture_refs": [],
                "unresolved_architecture_ids": [],
                "implementation_links": [],
                "test_links": [],
                "ci_evidence": [],
                "record_status": "UNSUPPORTED_RECORD_TYPE",
            })
            continue

        candidate_records: list[Mapping[str, Any]] = []

        if requirement_id is not None:
            candidates = by_id.get(requirement_id, [])
            if isinstance(candidates, list):
                candidate_records = candidates
        elif isinstance(requirement_text, str):
            candidates = by_text.get(requirement_text, [])
            if isinstance(candidates, list):
                candidate_records = candidates

        matched: Mapping[str, Any] | None = None
        traceability_status = "UNKNOWN_NO_EXACT_TRACEABILITY_MATCH"

        if len(candidate_records) > 1:
            traceability_status = "UNKNOWN_AMBIGUOUS_TRACEABILITY_MATCH"

        elif len(candidate_records) == 1:
            candidate = candidate_records[0]
            candidate_id = candidate.get("requirement_id")
            candidate_text = candidate.get("requirement")

            exact_text = (
                isinstance(requirement_text, str)
                and candidate_text == requirement_text
            )
            exact_id = (
                requirement_id is None
                or candidate_id == requirement_id
            )

            if exact_text and exact_id:
                matched = candidate
                requirement_id = candidate_id
                traceability_status = "PARTIAL_TRACEABILITY_RECORD_LINKED"
            else:
                traceability_status = (
                    "UNKNOWN_REQUIREMENT_ID_OR_TEXT_CONFLICT"
                )

        architecture_ids: list[str] = []
        architecture_refs: list[dict[str, Any]] = []
        unresolved_architecture_ids: list[str] = []

        if matched is not None:
            raw_architecture_ids = matched.get("architecture_ids", [])

            if not isinstance(raw_architecture_ids, list):
                traceability_status = (
                    "PARTIAL_INVALID_ARCHITECTURE_ID_COLLECTION"
                )
                raw_architecture_ids = []

            seen_ids: set[str] = set()

            for raw_architecture_id in raw_architecture_ids:
                if (
                    not isinstance(raw_architecture_id, str)
                    or not raw_architecture_id.strip()
                ):
                    traceability_status = (
                        "PARTIAL_INVALID_ARCHITECTURE_IDENTIFIER"
                    )
                    continue

                architecture_id = raw_architecture_id.strip()
                if architecture_id in seen_ids:
                    traceability_status = (
                        "PARTIAL_DUPLICATE_ARCHITECTURE_IDENTIFIER"
                    )
                    continue

                seen_ids.add(architecture_id)
                architecture_ids.append(architecture_id)

                approved = approved_architecture_by_id.get(
                    architecture_id
                )

                if approved is None:
                    unresolved_architecture_ids.append(architecture_id)
                    continue

                architecture_refs.append({
                    "id": architecture_id,
                    "name": approved.get("name"),
                    "status": approved.get("status"),
                    "source_path": STATE_PATH,
                    "source_blob_sha": state_blob_sha,
                    "authority": "CANONICAL_APPROVED_ARCHITECTURE_STATE",
                })

            if not architecture_ids:
                traceability_status = (
                    "PARTIAL_TRACEABILITY_RECORD_HAS_NO_ARCHITECTURE_IDS"
                )
            elif unresolved_architecture_ids:
                traceability_status = (
                    "PARTIAL_UNRESOLVED_ARCHITECTURE_IDS"
                )
            elif traceability_status == "PARTIAL_TRACEABILITY_RECORD_LINKED":
                traceability_status = (
                    "ARCHITECTURE_MAPPED_IMPLEMENTATION_TEST_CI_UNVERIFIED"
                )

        records.append({
            "requirement_id": requirement_id,
            "requirement_text": requirement_text,
            "requirement_record": (
                dict(original_record) if original_record is not None else None
            ),
            "source_pointer": pointer,
            "source_blob_sha": state_blob_sha,
            "traceability_record_source_pointer": (
                matched.get("source_pointer") if matched else None
            ),
            "traceability_source_blob_sha": (
                state_blob_sha if matched else None
            ),
            "traceability_authority_status": (
                matched.get("status") if matched else None
            ),
            "traceability_status": traceability_status,
            "architecture_ids": architecture_ids,
            "architecture_refs": architecture_refs,
            "unresolved_architecture_ids": unresolved_architecture_ids,
            "implementation_links": [],
            "implementation_verification_status": (
                "UNKNOWN_NO_EXACT_SAVED_SOURCE_EVIDENCE"
            ),
            "test_links": [],
            "test_verification_status": (
                "UNKNOWN_NO_EXACT_TEST_EXECUTION_EVIDENCE"
            ),
            "ci_evidence": [],
            "ci_verification_status": (
                "UNKNOWN_NO_REQUIREMENT_BOUND_RUN_ATTEMPT_EVIDENCE"
            ),
            "evidence_resolution_status": (
                "UNKNOWN_REQUIRES_REAL_T23_RESOLUTION_INPUTS"
            ),
            "requirement_id_invented": False,
        })

    return records


def _tracked_path_reference(
    value: Any,
    entries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    if not isinstance(value, str) or not value.strip():
        return {
            "path": None,
            "blob_sha": None,
            "status": "NOT_DECLARED_BY_STATE",
        }

    try:
        path = normalize_repo_path(value.strip())
    except (ValueError, AtlasSecurityError):
        return {
            "path": value,
            "blob_sha": None,
            "status": "INVALID_REPOSITORY_PATH",
        }

    entry = entries.get(path)
    if entry is None:
        return {
            "path": path,
            "blob_sha": None,
            "status": "NOT_TRACKED_IN_SOURCE_SNAPSHOT",
        }

    mode = str(entry.get("mode", ""))
    object_type = str(entry.get("object_type", ""))
    object_sha = str(entry.get("object_sha", ""))

    if mode not in {"100644", "100755"} or object_type != "blob":
        return {
            "path": path,
            "blob_sha": None,
            "status": "NOT_A_REGULAR_TRACKED_FILE",
        }

    return {
        "path": path,
        "blob_sha": object_sha,
        "status": "TRACKED_EXACT_GIT_BLOB",
    }


def _task_work_plan_candidate(
    current_subtask: str | None,
    entries: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Identify a task-plan filename candidate without granting it authority."""
    if not isinstance(current_subtask, str) or not current_subtask.strip():
        return {
            "path": None,
            "blob_sha": None,
            "status": "UNKNOWN_NO_CURRENT_SUBTASK",
            "authority": "NOT_AN_AUTHORITY_SOURCE",
        }

    suffix = current_subtask.rsplit("-", 1)[-1].casefold()
    candidates = [
        path
        for path in entries
        if PurePosixPath(path).name.casefold().endswith(
            f"{suffix} ka work plan"
        )
    ]

    if len(candidates) != 1:
        return {
            "path": None,
            "blob_sha": None,
            "status": (
                "UNKNOWN_NO_TASK_PLAN_FILENAME_MATCH"
                if not candidates
                else "UNKNOWN_AMBIGUOUS_TASK_PLAN_FILENAME_MATCH"
            ),
            "authority": "NOT_AN_AUTHORITY_SOURCE",
        }

    path = candidates[0]
    reference = _tracked_path_reference(path, entries)

    return {
        **reference,
        "status": (
            "TRACKED_CANDIDATE_NOT_REGISTERED_IN_STATE"
            if reference["status"] == "TRACKED_EXACT_GIT_BLOB"
            else reference["status"]
        ),
        "authority": "CANDIDATE_ONLY_STATE_JSON_REMAINS_TASK_AUTHORITY",
    }


def _build_execution_context(
    state: Mapping[str, Any],
    entries: Mapping[str, Mapping[str, Any]],
    state_blob_sha: str,
) -> dict[str, Any]:
    """Project the live Control Center position into a read-only context record."""
    execution = state.get("execution", {})
    if not isinstance(execution, Mapping):
        execution = {}

    execution_plan = state.get("execution_plan", {})
    if not isinstance(execution_plan, Mapping):
        execution_plan = {}

    sequence = execution_plan.get("authoritative_sequence", [])
    if not isinstance(sequence, list):
        sequence = []

    current_gate = execution.get("current_gate")
    current_task = execution.get("current_task")
    current_subtask = execution.get("current_subtask")

    if not isinstance(current_gate, str) or not current_gate.strip():
        current_gate = None
    if not isinstance(current_task, str) or not current_task.strip():
        current_task = None
    if not isinstance(current_subtask, str) or not current_subtask.strip():
        current_subtask = None

    gate_plans = state.get("gate_plans", {})
    if not isinstance(gate_plans, Mapping):
        gate_plans = {}

    gate_plan = (
        gate_plans.get(current_gate, {})
        if current_gate is not None
        else {}
    )
    if not isinstance(gate_plan, Mapping):
        gate_plan = {}

    subtask_records = gate_plan.get("subtasks", [])
    if not isinstance(subtask_records, list):
        subtask_records = []

    current_record = next(
        (
            item for item in subtask_records
            if isinstance(item, Mapping)
            and item.get("id") == current_subtask
        ),
        None,
    )

    plan_path = gate_plan.get("technical_master")
    plan_reference = _tracked_path_reference(plan_path, entries)

    task_plan_candidate = _task_work_plan_candidate(
        current_subtask,
        entries,
    )

    current_plan = next(
        (
            dict(item)
            for item in sequence
            if isinstance(item, Mapping)
            and item.get("gate") == current_gate
            and item.get("status") == "CURRENT"
        ),
        None,
    )

    completed = [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "status": item.get("status"),
            "completed_at": item.get("completed_at"),
            "recorded_note": item.get("note"),
            "verification_claim": (
                "CONTROL_CENTER_RECORDED_DONE_NOT_REEXECUTED_BY_ATLAS"
            ),
        }
        for item in subtask_records
        if isinstance(item, Mapping)
        and item.get("status") == "DONE"
    ]

    remaining = [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "status": item.get("status"),
        }
        for item in subtask_records
        if isinstance(item, Mapping)
        and item.get("status") in {"CURRENT", "PENDING", "BLOCKED"}
    ]

    if isinstance(execution.get("current_acceptance_criteria"), list):
        criteria = execution["current_acceptance_criteria"]
    elif isinstance(current_record, Mapping) and isinstance(
        current_record.get("acceptance_criteria"), list
    ):
        criteria = current_record["acceptance_criteria"]
    else:
        criteria = []

    return {
        "status": (
            "AVAILABLE"
            if current_gate and current_task and current_subtask
            else "PARTIAL_MISSING_CURRENT_EXECUTION_IDENTITY"
        ),
        "authority": "REOS_CONTROL_CENTER/data/state.json",
        "state_blob_sha": state_blob_sha,
        "current_gate": current_gate,
        "current_task": current_task,
        "current_subtask": current_subtask,
        "current_subtask_status": (
            current_record.get("status")
            if isinstance(current_record, Mapping)
            else gate_plan.get("status")
        ),
        "gate_name": gate_plan.get("name"),
        "gate_status": gate_plan.get("status"),
        "gate_objective": gate_plan.get("objective"),
        "workstream": gate_plan.get("workstream"),
        "technical_sequence": gate_plan.get("technical_sequence"),
        "current_authoritative_plan": current_plan,
        "technical_master": plan_reference,
        "task_work_plan_candidate": task_plan_candidate,
        "acceptance_criteria": [
            item for item in criteria if isinstance(item, str)
        ],
        "completed_subtasks": completed,
        "remaining_subtasks": remaining,
        "execution_status": execution.get("status"),
        "next_step_source": execution.get("next_step_source"),
        "task_transition_authority": False,
        "state_mutated": False,
    }


def build_architecture_intelligence(
    context: AtlasContext,
    ownership_result: ModuleResult | None = None,
) -> ModuleResult:
    """Build architecture, exact requirement traceability and task context."""
    entries = _entry_map(context)

    state_bytes = _read_exact_blob(
        context,
        STATE_PATH,
        context.state_blob_sha,
        20_000_000,
    )
    state = json.loads(state_bytes.decode("utf-8-sig"))

    if not isinstance(state, dict):
        raise ValueError("Canonical state.json root must be an object")

    architecture_state = state.get("architecture", {})
    if not isinstance(architecture_state, dict):
        raise ValueError("state.architecture must be an object")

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
            "source_path": STATE_PATH,
            "source_blob_sha": context.state_blob_sha,
        }
        for item in approved
        if isinstance(item, Mapping)
        and isinstance(item.get("id"), str)
    ]

    approved_by_id: dict[str, Mapping[str, Any]] = {}
    for item in approved_records:
        architecture_id = item.get("id")
        if isinstance(architecture_id, str):
            if architecture_id in approved_by_id:
                raise ValueError(
                    f"Duplicate approved architecture identifier: {architecture_id}"
                )
            approved_by_id[architecture_id] = item

    requirements_state = state.get("requirements", {})
    if not isinstance(requirements_state, Mapping):
        raise ValueError("state.requirements must be an object")

    traceability_index = _traceability_index(state.get("traceability", []))

    business = _state_records(
        requirements_state.get("business", []),
        "business",
        traceability_index=traceability_index,
        approved_architecture_by_id=approved_by_id,
        state_blob_sha=context.state_blob_sha,
    )
    technical = _state_records(
        requirements_state.get("technical", []),
        "technical",
        traceability_index=traceability_index,
        approved_architecture_by_id=approved_by_id,
        state_blob_sha=context.state_blob_sha,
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

    all_requirements = business + technical
    matched_count = sum(
        1
        for item in all_requirements
        if item.get("traceability_record_source_pointer") is not None
    )
    unresolved_architecture_count = sum(
        len(item.get("unresolved_architecture_ids", []))
        for item in all_requirements
    )
    ambiguous_count = sum(
        item.get("traceability_status")
        == "UNKNOWN_AMBIGUOUS_TRACEABILITY_MATCH"
        for item in all_requirements
    )
    unlinked_count = len(all_requirements) - matched_count

    requirement_traceability = {
        "source_path": STATE_PATH,
        "source_blob_sha": context.state_blob_sha,
        "traceability_source_pointer": "/traceability",
        "canonical_traceability_record_count": (
            traceability_index["valid_record_count"]
        ),
        "invalid_traceability_record_count": len(
            traceability_index["invalid_records"]
        ),
        "business_requirement_count": len(business),
        "technical_requirement_count": len(technical),
        "matched_requirement_count": matched_count,
        "unmatched_requirement_count": unlinked_count,
        "ambiguous_requirement_match_count": ambiguous_count,
        "unresolved_architecture_reference_count": (
            unresolved_architecture_count
        ),
        "requirements": all_requirements,
        "invalid_traceability_records": traceability_index["invalid_records"],
        "mapping_policy": (
            "EXACT_REQUIREMENT_TEXT_OR_EXPLICIT_ID_ONLY_NO_SEMANTIC_GUESSING"
        ),
        "implementation_test_ci_links_invented": False,
    }

    requirements = {
        "source_path": STATE_PATH,
        "source_blob_sha": context.state_blob_sha,
        "business": business,
        "technical": technical,
        "traceability": requirement_traceability,
        "traceability_status": (
            "ARCHITECTURE_MAPPED_IMPLEMENTATION_TEST_CI_UNVERIFIED"
            if (
                matched_count > 0
                and unlinked_count == 0
                and unresolved_architecture_count == 0
                and ambiguous_count == 0
            )
            else "PARTIAL_OR_UNKNOWN_REQUIREMENT_TRACEABILITY"
        ),
        "requirement_ids_invented": False,
    }

    execution_context = _build_execution_context(
        state,
        entries,
        context.state_blob_sha,
    )

    warnings: list[str] = []
    status = ModuleStatus.CURRENT

    if unlinked_count:
        status = ModuleStatus.PARTIAL
        warnings.append(
            f"{unlinked_count} requirement record(s) have no unique exact match "
            "in canonical state.traceability."
        )

    if ambiguous_count:
        status = ModuleStatus.PARTIAL
        warnings.append(
            f"{ambiguous_count} requirement record(s) have ambiguous traceability matches."
        )

    if unresolved_architecture_count:
        status = ModuleStatus.PARTIAL
        warnings.append(
            f"{unresolved_architecture_count} architecture reference(s) "
            "are not present in the approved architecture list."
        )

    if traceability_index["invalid_records"]:
        status = ModuleStatus.PARTIAL
        warnings.append(
            "Invalid traceability records remain explicit and were not used."
        )

    if document_references["status"] != "COMPLETE":
        status = ModuleStatus.PARTIAL
        warnings.append(
            "Unresolved, external, skipped or truncated document "
            "references remain explicit."
        )

    if execution_context["status"] != "AVAILABLE":
        status = ModuleStatus.PARTIAL
        warnings.append(
            "Current execution identity is incomplete in canonical state.json."
        )

    records = ({
        "architecture": architecture,
        "requirements": requirements,
        "execution_context": execution_context,
        "documentation_references": document_references,
    },)

    return make_module_result(
        "architecture_intelligence",
        status,
        records=records,
        findings=tuple(warnings) or (
            "Architecture, requirement traceability and execution context "
            "are bound to exact canonical Git blobs.",
        ),
        sources=(SourceReference(
            path=STATE_PATH,
            blob_sha=context.state_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="CANONICAL_STATE_SOURCE_FOR_ARCHITECTURE_REQUIREMENTS_AND_EXECUTION",
        ),),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "ownership": owner_summary,
            "traceability_record_count": traceability_index["valid_record_count"],
            "execution_context_status": execution_context["status"],
        },
        metrics={
            "architecture_document_count": len(architecture_paths),
            "business_requirement_count": len(business),
            "technical_requirement_count": len(technical),
            "traceability_matched_requirement_count": matched_count,
            "traceability_unmatched_requirement_count": unlinked_count,
            "ambiguous_traceability_match_count": ambiguous_count,
            "unresolved_architecture_reference_count": (
                unresolved_architecture_count
            ),
            "tracked_document_references": len(document_references["tracked"]),
            "unresolved_document_references": len(document_references["unresolved"]),
        },
    )


__all__ = [
    "_build_execution_context",
    "_state_records",
    "_traceability_index",
    "build_architecture_intelligence",
    "extract_document_references",
]
