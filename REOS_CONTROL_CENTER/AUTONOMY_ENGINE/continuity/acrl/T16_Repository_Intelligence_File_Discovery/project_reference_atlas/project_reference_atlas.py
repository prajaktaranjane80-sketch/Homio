#!/usr/bin/env python3
"""Compose the HOMIO / REOS Project Reference Atlas from existing owners.

This module is a read-only composition layer over the existing T16 and ACRL
intelligence owners. It creates no parallel scanner, registry, research store,
workflow engine, task manager, approval mechanism, or authority boundary.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from intelligence.architecture_intelligence import build_architecture_intelligence
from intelligence.change_impact_intelligence import build_change_impact_intelligence
from intelligence.ci_intelligence import build_ci_intelligence
from intelligence.contract_intelligence import build_contract_intelligence
from intelligence.continuity_intelligence import build_continuity_intelligence
from intelligence.contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
    AtlasContext,
    AtlasStatus,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from intelligence.dependency_intelligence import build_dependency_intelligence
from intelligence.delivery_verification import build_delivery_verification
from intelligence.evidence_intelligence import build_evidence_intelligence
from intelligence.integrity_validation import atlas_fingerprint, build_integrity_validation
from intelligence.ownership_intelligence import build_ownership_intelligence
from intelligence.quality_intelligence import build_quality_intelligence
from intelligence.repository_intelligence import build_repository_context
from intelligence.research_intelligence import build_research_intelligence
from intelligence.test_intelligence import build_test_intelligence

SOURCE_BRANCH = "reos-development"
ATLAS_RELATIVE_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
PLAN_PATH = "REOS_CONTROL_CENTER/architecture/PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
GENERATION_PLAN_PATH = "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan"
SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
GENERATOR_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/project_reference_atlas/"
    "project_reference_atlas.py"
)

SENSITIVE_PARTS = {
    ".env", ".env.local", ".env.production", "secrets", "secret",
    "credentials", "credential", "private", "token-store", "id_rsa",
    "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".secret"}
MAX_OUTPUT_BYTES = 100_000_000
MAX_ENTRYPOINT_BYTES = 20_000_000
MAX_STATIC_AST_NODES = 100_000
MAX_STATIC_DEPTH = 40
REGISTRY_NAMES = (
    "DOCUMENT_REGISTRY",
    "WORKSTREAM_ROUTING",
    "SOURCE_OF_TRUTH",
    "ACRL_OWNER_ROUTING",
    "ENGINEERING_SKILL_ROUTING",
)


class AtlasGenerationError(RuntimeError):
    """Generation cannot safely proceed from the current source snapshot."""


def _git_text(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, check=False, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AtlasGenerationError("A required read-only Git command could not run.") from exc
    if result.returncode != 0:
        raise AtlasGenerationError(
            "A required read-only Git command failed: " + " ".join(args[:2])
        )
    return result.stdout.strip()


def _read_exact_blob(context: AtlasContext, path: str, blob_sha: str, limit: int) -> bytes:
    if not isinstance(blob_sha, str) or len(blob_sha) != 40:
        raise AtlasGenerationError(f"Invalid Git blob identity for {path}.")
    try:
        result = subprocess.run(
            ["git", "cat-file", "blob", blob_sha],
            cwd=context.repository_root, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AtlasGenerationError(f"Unable to read the exact Git blob for {path}.") from exc
    if result.returncode != 0:
        raise AtlasGenerationError(f"Unable to read the exact Git blob for {path}.")
    raw = result.stdout
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
    if actual != blob_sha:
        raise AtlasGenerationError(f"Git blob SHA mismatch for {path}.")
    if len(raw) > limit:
        raise AtlasGenerationError(f"The exact Git blob exceeds its safe read limit: {path}.")
    return raw


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    entries: dict[str, Mapping[str, Any]] = {}
    for entry in context.tracked_entries:
        path = str(entry.get("path", ""))
        if not path or path in entries:
            raise AtlasGenerationError("The immutable Git inventory has an empty or duplicate path.")
        entries[path] = entry
    return entries


def _is_sensitive_path(path: str) -> bool:
    """Identify credential-bearing paths before names enter the Atlas."""
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.casefold()
    environment_file = any(part == ".env" or part.startswith(".env.") for part in parts)
    credential_file = name in {".npmrc", ".pypirc", ".netrc", ".dockerconfigjson"}
    return (
        environment_file
        or credential_file
        or bool(parts & SENSITIVE_PARTS)
        or name in SENSITIVE_PARTS
        or any(name.endswith(suffix) for suffix in SENSITIVE_SUFFIXES)
    )


def _public_inventory(
    context: AtlasContext,
    repository_result: ModuleResult,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_records = list(repository_result.records)
    if len(source_records) != len(context.tracked_entries):
        raise AtlasGenerationError("T16 classification count differs from Git's complete tracked inventory.")

    public: list[dict[str, Any]] = []
    categories: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    authorities: Counter[str] = Counter()
    redacted = 0
    expected_entries = _entry_map(context)
    seen_paths: set[str] = set()
    for source in source_records:
        item = dict(source)
        path = str(item.get("path", ""))
        if not path or path in seen_paths:
            raise AtlasGenerationError("T16 returned an empty or duplicate inventory path.")
        seen_paths.add(path)
        expected = expected_entries.get(path)
        if expected is None:
            raise AtlasGenerationError(f"T16 inventory contains a path outside the immutable Git snapshot: {path}.")
        for field in ("object_sha", "mode", "object_type"):
            if item.get(field) != expected.get(field):
                raise AtlasGenerationError(f"T16 inventory {field} does not match the exact Git tree entry: {path}.")
        if item.get("byte_size") != expected.get("byte_size"):
            if "byte_size" in item and "byte_size" in expected:
                raise AtlasGenerationError(f"T16 inventory byte size does not match the exact Git blob metadata: {path}.")
        if set(item).issuperset({"is_symlink", "is_submodule"}):
            if bool(item.get("is_symlink")) != bool(expected.get("is_symlink")) or bool(item.get("is_submodule")) != bool(expected.get("is_submodule")):
                raise AtlasGenerationError(f"T16 inventory link/submodule flags do not match the Git tree: {path}.")
        if _is_sensitive_path(path):
            redacted += 1
            digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:20]
            item["path"] = f"REDACTED/SENSITIVE/{digest}"
            item["sensitive_path_redacted"] = True
            item["risk_classification"] = "SENSITIVE"
            item["classification_evidence"] = (
                "SENSITIVE_PATH_REDACTION_POLICY;"
                + str(item.get("classification_evidence", "UNKNOWN"))
            )
            item["owner"] = {
                "status": "UNKNOWN", "owner_id": None,
                "source_path": None, "source_blob_sha": None,
            }
            item["domains"] = []
        else:
            item["sensitive_path_redacted"] = False
        categories[str(item.get("category", "UNCLASSIFIED"))] += 1
        kinds[str(item.get("source_kind", "UNKNOWN"))] += 1
        authorities[str(item.get("authority_classification", "UNKNOWN"))] += 1
        public.append(item)
    if seen_paths != set(expected_entries):
        raise AtlasGenerationError("T16 inventory does not contain every exact Git-tracked path.")
    public.sort(key=lambda row: str(row["path"]).casefold())
    indexes = {
        "by_category": dict(sorted(categories.items())),
        "by_source_kind": dict(sorted(kinds.items())),
        "by_authority": dict(sorted(authorities.items())),
        "sensitive_path_records_redacted": redacted,
        "self_output_exclusion": {
            "path": ATLAS_RELATIVE_PATH,
            "excluded_from_source_inventory": True,
            "reason": "GENERATED_OUTPUT_MUST_NOT_HASH_ITSELF",
        },
    }
    return public, indexes


def _module_data(result: ModuleResult | Mapping[str, Any] | None) -> dict[str, Any]:
    if result is None:
        return {}
    if isinstance(result, Mapping):
        rows = result.get("records", [])
    else:
        rows = result.records
    return dict(rows[0]) if isinstance(rows, (list, tuple)) and rows and isinstance(rows[0], Mapping) else {}


def _module_by_name(results: Sequence[ModuleResult], name: str) -> ModuleResult | None:
    return next((item for item in results if item.module == name), None)


def _status_text(value: Any) -> str:
    return value.value if isinstance(value, ModuleStatus) else str(value or "UNKNOWN")


def _overall_status(results: Sequence[ModuleResult]) -> str:
    if any(item.status in {ModuleStatus.FAILED, ModuleStatus.BLOCKED} for item in results):
        return AtlasStatus.BLOCKED.value
    if all(item.status is ModuleStatus.CURRENT for item in results):
        return AtlasStatus.CURRENT.value
    return AtlasStatus.PARTIAL.value


def _safe_static_value(
    node: ast.AST,
    assignments: Mapping[str, ast.AST],
    *,
    depth: int = 0,
    seen: frozenset[str] = frozenset(),
    budget: list[int] | None = None,
) -> tuple[bool, Any, str | None]:
    """Resolve bounded literals and safe mapping references without eval/exec."""
    if budget is None:
        budget = [MAX_STATIC_AST_NODES]
    budget[0] -= 1
    if budget[0] < 0:
        return False, None, "STATIC_NODE_BUDGET_EXCEEDED"
    if depth > MAX_STATIC_DEPTH:
        return False, None, "STATIC_NESTING_LIMIT_EXCEEDED"

    if isinstance(node, ast.Constant):
        if node.value is None or isinstance(node.value, (str, int, float, bool)):
            if isinstance(node.value, float) and (
                node.value != node.value or abs(node.value) == float("inf")
            ):
                return False, None, "NON_FINITE_NUMBER_REJECTED"
            return True, node.value, None
        return False, None, "UNSUPPORTED_CONSTANT_TYPE"

    if isinstance(node, ast.Name):
        if node.id in seen:
            return False, None, "CYCLIC_STATIC_REFERENCE"
        referenced = assignments.get(node.id)
        if referenced is None:
            return False, None, "DYNAMIC_OR_EXTERNAL_NAME"
        return _safe_static_value(
            referenced,
            assignments,
            depth=depth + 1,
            seen=seen | {node.id},
            budget=budget,
        )

    if isinstance(node, ast.Subscript):
        if isinstance(node.value, ast.Name):
            base_name = node.value.id
            if base_name in seen:
                return False, None, "CYCLIC_STATIC_REFERENCE"
            referenced = assignments.get(base_name)
            if referenced is None:
                return False, None, "DYNAMIC_OR_EXTERNAL_NAME"
            if isinstance(referenced, (ast.Dict, ast.Name)):
                container, _ = _registry_static_value(
                    referenced,
                    assignments,
                    name_stack=seen | {base_name},
                    depth=depth + 1,
                    budget=budget,
                )
                container_ok = True
                container_reason = None
            else:
                container_ok, container, container_reason = _safe_static_value(
                    referenced,
                    assignments,
                    depth=depth + 1,
                    seen=seen | {base_name},
                    budget=budget,
                )
        elif isinstance(node.value, ast.Dict):
            container, _ = _registry_static_value(
                node.value,
                assignments,
                name_stack=seen,
                depth=depth + 1,
                budget=budget,
            )
            container_ok = True
            container_reason = None
        else:
            container_ok, container, container_reason = _safe_static_value(
                node.value,
                assignments,
                depth=depth + 1,
                seen=seen,
                budget=budget,
            )

        if not container_ok:
            return False, None, container_reason

        key_ok, key, key_reason = _safe_static_value(
            node.slice,
            assignments,
            depth=depth + 1,
            seen=seen,
            budget=budget,
        )
        if not key_ok or not isinstance(key, (str, int, float, bool)):
            return False, None, key_reason or "UNSAFE_STATIC_SUBSCRIPT_KEY"

        if isinstance(container, Mapping):
            normalized_key = str(key)
            if normalized_key not in container:
                return False, None, "STATIC_REFERENCE_KEY_NOT_FOUND"
            return True, container[normalized_key], None

        if isinstance(container, (list, tuple)) and isinstance(key, int) and not isinstance(key, bool):
            if -len(container) <= key < len(container):
                return True, container[key], None
            return False, None, "STATIC_SEQUENCE_INDEX_OUT_OF_RANGE"

        return False, None, "UNSUPPORTED_STATIC_SUBSCRIPT_TARGET"

    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values: list[Any] = []
        for child in node.elts:
            ok, value, reason = _safe_static_value(
                child,
                assignments,
                depth=depth + 1,
                seen=seen,
                budget=budget,
            )
            if not ok:
                return False, None, reason
            values.append(value)
        if isinstance(node, ast.Tuple):
            return True, tuple(values), None
        if isinstance(node, ast.Set):
            try:
                return True, sorted(set(values), key=lambda value: repr(value)), None
            except TypeError:
                return False, None, "UNHASHABLE_STATIC_SET_MEMBER"
        return True, values, None

    if isinstance(node, ast.Dict):
        result: dict[str, Any] = {}
        for key_node, value_node in zip(node.keys, node.values):
            if key_node is None:
                return False, None, "DICTIONARY_UNPACKING_NOT_RESOLVED"
            key_ok, key, key_reason = _safe_static_value(
                key_node,
                assignments,
                depth=depth + 1,
                seen=seen,
                budget=budget,
            )
            value_ok, value, value_reason = _safe_static_value(
                value_node,
                assignments,
                depth=depth + 1,
                seen=seen,
                budget=budget,
            )
            if not key_ok or not isinstance(key, (str, int, float, bool)):
                return False, None, key_reason or "UNSAFE_STATIC_DICTIONARY_KEY"
            if not value_ok:
                return False, None, value_reason
            normalized_key = str(key)
            if normalized_key in result:
                return False, None, "DUPLICATE_STATIC_DICTIONARY_KEY"
            result[normalized_key] = value
        return True, result, None

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        ok, value, reason = _safe_static_value(
            node.operand,
            assignments,
            depth=depth + 1,
            seen=seen,
            budget=budget,
        )
        if ok and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True, -value if isinstance(node.op, ast.USub) else value, None
        return False, None, reason or "UNSUPPORTED_UNARY_EXPRESSION"

    return False, None, "DYNAMIC_EXPRESSION_NOT_EXECUTED"


def _registry_static_value(
    node: ast.AST,
    assignments: Mapping[str, ast.AST],
    *,
    name_stack: frozenset[str] = frozenset(),
    entry_path: str = "",
    depth: int = 0,
    budget: list[int] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Resolve a static lower bound while isolating every unresolved child."""
    if budget is None:
        budget = [MAX_STATIC_AST_NODES]
    budget[0] -= 1
    if budget[0] < 0:
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": "STATIC_NODE_BUDGET_EXCEEDED",
        }]
    if depth > MAX_STATIC_DEPTH:
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": "STATIC_NESTING_LIMIT_EXCEEDED",
        }]

    if isinstance(node, ast.Name):
        if node.id in name_stack or node.id not in assignments:
            return {}, [{
                "entry_key": entry_path or None,
                "line": getattr(node, "lineno", None),
                "expression_type": type(node).__name__,
                "reason": "CYCLIC_OR_UNRESOLVED_STATIC_NAME",
            }]
        return _registry_static_value(
            assignments[node.id],
            assignments,
            name_stack=name_stack | {node.id},
            entry_path=entry_path or node.id,
            depth=depth + 1,
            budget=budget,
        )

    if not isinstance(node, ast.Dict):
        ok, value, reason = _safe_static_value(
            node,
            assignments,
            depth=depth + 1,
            seen=name_stack,
            budget=budget,
        )
        if ok and isinstance(value, dict):
            return value, []
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": reason or "REGISTRY_ROOT_IS_NOT_A_STATIC_DICTIONARY",
        }]

    resolved: dict[str, Any] = {}
    unresolved: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for key_node, value_node in zip(node.keys, node.values):
        budget[0] -= 1
        if budget[0] < 0:
            unresolved.append({
                "entry_key": entry_path or None,
                "line": (
                    getattr(key_node, "lineno", None)
                    if key_node is not None
                    else getattr(value_node, "lineno", None)
                ),
                "expression_type": "Dict",
                "reason": "STATIC_NODE_BUDGET_EXCEEDED",
            })
            break

        if key_node is None:
            unresolved.append({
                "entry_key": entry_path or None,
                "line": getattr(value_node, "lineno", None),
                "expression_type": "DictUnpack",
                "reason": "DICTIONARY_UNPACKING_NOT_EXECUTED",
            })
            continue

        key_ok, key, key_reason = _safe_static_value(
            key_node,
            assignments,
            seen=name_stack,
            budget=budget,
        )
        if not key_ok or not isinstance(key, (str, int, float, bool)):
            unresolved.append({
                "entry_key": entry_path or None,
                "line": getattr(key_node, "lineno", None),
                "expression_type": type(key_node).__name__,
                "reason": key_reason or "UNSAFE_REGISTRY_KEY",
            })
            continue

        normalized_key = str(key)
        child_path = f"{entry_path}.{normalized_key}" if entry_path else normalized_key
        if normalized_key in seen_keys:
            unresolved.append({
                "entry_key": child_path,
                "line": getattr(key_node, "lineno", None),
                "expression_type": type(key_node).__name__,
                "reason": "DUPLICATE_REGISTRY_KEY_REJECTED",
            })
            continue
        seen_keys.add(normalized_key)

        if isinstance(value_node, ast.Dict):
            child_value, child_unknown = _registry_static_value(
                value_node,
                assignments,
                name_stack=name_stack,
                entry_path=child_path,
                depth=depth + 1,
                budget=budget,
            )
            if child_value or not child_unknown:
                resolved[normalized_key] = child_value
            unresolved.extend(child_unknown)
            continue

        if isinstance(value_node, ast.Name):
            value_ok, value, value_reason = _safe_static_value(
                value_node,
                assignments,
                seen=name_stack,
                budget=budget,
            )
            if value_ok:
                resolved[normalized_key] = value
                continue

            referenced = assignments.get(value_node.id)
            if isinstance(referenced, (ast.Dict, ast.Name)):
                child_value, child_unknown = _registry_static_value(
                    value_node,
                    assignments,
                    name_stack=name_stack,
                    entry_path=child_path,
                    depth=depth + 1,
                    budget=budget,
                )
                if child_value or not child_unknown:
                    resolved[normalized_key] = child_value
                unresolved.extend(child_unknown)
            else:
                unresolved.append({
                    "entry_key": child_path,
                    "line": getattr(value_node, "lineno", None),
                    "expression_type": type(value_node).__name__,
                    "reason": value_reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                })
            continue

        if isinstance(value_node, (ast.List, ast.Tuple)):
            sequence: list[Any] = []
            for index, child in enumerate(value_node.elts):
                ok, child_result, reason = _safe_static_value(
                    child,
                    assignments,
                    seen=name_stack,
                    budget=budget,
                )
                if ok:
                    sequence.append(child_result)
                else:
                    sequence.append({
                        "$unresolved_expression": type(child).__name__,
                        "$reason": reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                    })
                    unresolved.append({
                        "entry_key": f"{child_path}[{index}]",
                        "line": getattr(child, "lineno", None),
                        "expression_type": type(child).__name__,
                        "reason": reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                    })
            resolved[normalized_key] = sequence
            continue

        value_ok, value, value_reason = _safe_static_value(
            value_node,
            assignments,
            seen=name_stack,
            budget=budget,
        )
        if value_ok:
            resolved[normalized_key] = value
        else:
            unresolved.append({
                "entry_key": child_path,
                "line": getattr(value_node, "lineno", None),
                "expression_type": type(value_node).__name__,
                "reason": value_reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
            })

    return dict(sorted(resolved.items())), unresolved


def _redact_registry_secrets(value: Any, key: str | None = None) -> Any:
    """Prevent secret-like registry fields from becoming durable Atlas data."""
    if key is not None:
        lowered = key.casefold().replace("-", "_")
        if any(token in lowered for token in ("secret", "password", "credential", "api_key", "token", "private_key")):
            return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(child_key): _redact_registry_secrets(child, str(child_key)) for child_key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_registry_secrets(child) for child in value]
    if isinstance(value, str):
        stripped = value.strip()
        lowered_value = stripped.casefold()
        if (
            stripped.startswith(("ghp_", "github_pat_", "gho_", "ghu_", "ghs_", "ghr_", "xoxb-", "xoxp-", "sk-", "AIza"))
            or "-----begin" in lowered_value and "private key-----" in lowered_value
            or re.search(r"://[^/@:]+:[^/@]+@", stripped) is not None
            or (stripped.startswith("eyJ") and stripped.count(".") == 2)
        ):
            return "[REDACTED]"
    return value

def _registry_entry_provenance(
    node: ast.AST,
    assignments: Mapping[str, ast.AST],
    *,
    registry_name: str,
    source_path: str,
    source_blob_sha: str,
) -> list[dict[str, Any]]:
    """Return exact EntryPoint blob and line provenance for every static entry."""
    records: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    visited_aliases: set[tuple[str, str]] = set()
    budget = [MAX_STATIC_AST_NODES]

    def walk(
        candidate: ast.AST,
        prefix: str = "",
        root_key: str | None = None,
        depth: int = 0,
    ) -> None:
        budget[0] -= 1
        if budget[0] < 0 or depth > MAX_STATIC_DEPTH:
            return

        if isinstance(candidate, ast.Name):
            marker = (candidate.id, prefix)
            if marker in visited_aliases or candidate.id not in assignments:
                return
            visited_aliases.add(marker)
            walk(
                assignments[candidate.id],
                prefix,
                root_key,
                depth + 1,
            )
            return

        if not isinstance(candidate, ast.Dict):
            return

        local_seen: set[str] = set()
        for key_node, value_node in zip(candidate.keys, candidate.values):
            budget[0] -= 1
            if budget[0] < 0:
                return
            if key_node is None:
                continue

            key_ok, key, _ = _safe_static_value(
                key_node,
                assignments,
                budget=budget,
            )
            if not key_ok or not isinstance(key, (str, int, float, bool)):
                continue

            normalized_key = str(key)
            if normalized_key in local_seen:
                continue
            local_seen.add(normalized_key)

            entry_path = f"{prefix}.{normalized_key}" if prefix else normalized_key
            entry_root = root_key if root_key is not None else normalized_key
            key_line = getattr(key_node, "lineno", None)
            value_line = getattr(value_node, "lineno", None)
            line = value_line or key_line

            if entry_path not in seen_paths and isinstance(line, int):
                records.append({
                    "registry": registry_name,
                    "entry_key": entry_path,
                    "root_key": entry_root,
                    "source_path": source_path,
                    "source_blob_sha": source_blob_sha,
                    "line": line,
                    "key_line": key_line,
                    "value_line": value_line,
                    "expression_type": type(value_node).__name__,
                })
                seen_paths.add(entry_path)

            if isinstance(value_node, (ast.Dict, ast.Name)):
                walk(
                    value_node,
                    entry_path,
                    entry_root,
                    depth + 1,
                )

    walk(node)
    return records

def _extract_entrypoint_registries(context: AtlasContext) -> dict[str, Any]:
    """Extract the registry's safe static lower bound from its exact Git blob."""
    raw = _read_exact_blob(
        context,
        ENTRYPOINT_PATH,
        context.entrypoint_blob_sha,
        MAX_ENTRYPOINT_BYTES,
    )
    try:
        tree = ast.parse(raw.decode("utf-8-sig"), filename=ENTRYPOINT_PATH)
    except (UnicodeError, SyntaxError) as exc:
        raise AtlasGenerationError(
            "EntryPoint cannot be parsed safely for static registry extraction."
        ) from exc

    assignments: dict[str, ast.AST] = {}
    assignment_nodes: dict[str, list[ast.AST]] = {}
    assignment_environments: dict[int, dict[str, ast.AST]] = {}

    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            value_node = statement.value
            target_names = [
                target.id
                for target in statement.targets
                if isinstance(target, ast.Name)
            ]
        elif (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.value is not None
        ):
            value_node = statement.value
            target_names = [statement.target.id]
        else:
            continue

        if not target_names:
            continue

        # Python evaluates an assignment's right-hand side before binding its
        # targets. Preserve that exact preceding environment for static names.
        environment = dict(assignments)
        assignment_environments[id(value_node)] = environment
        for name in dict.fromkeys(target_names):
            assignment_nodes.setdefault(name, []).append(value_node)
            assignments[name] = value_node

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_STATIC_AST_NODES:
        unresolved = [
            {
                "entry_key": None,
                "line": None,
                "expression_type": "Module",
                "reason": "STATIC_AST_NODE_BUDGET_EXCEEDED",
            }
            for _ in REGISTRY_NAMES
        ]
        return {
            "source_path": ENTRYPOINT_PATH,
            "source_blob_sha": context.entrypoint_blob_sha,
            "extraction_method": "BOUNDED_AST_STATIC_ANALYSIS_NO_EVAL_NO_EXEC",
            "registries": {
                name: {
                    "status": "UNKNOWN_STATIC_AST_NODE_BUDGET_EXCEEDED",
                    "entries": {},
                    "unresolved_entries": [dict(unresolved[index])],
                    "assignment_count": len(assignment_nodes.get(name, [])),
                    "entries_are_authoritative": False,
                    "entry_provenance": [],
                }
                for index, name in enumerate(REGISTRY_NAMES)
            },
            "unresolved_entries": [
                {"registry": name, **dict(unresolved[index])}
                for index, name in enumerate(REGISTRY_NAMES)
            ],
            "dynamic_expressions_executed": False,
        }

    output: dict[str, Any] = {}
    unresolved_total: list[dict[str, Any]] = []

    for registry_name in REGISTRY_NAMES:
        nodes = assignment_nodes.get(registry_name, [])
        if not nodes:
            missing = {
                "entry_key": None,
                "line": None,
                "expression_type": "Name",
                "reason": "MISSING_REGISTRY_ASSIGNMENT",
            }
            output[registry_name] = {
                "status": "UNKNOWN_MISSING_OR_DUPLICATE_ASSIGNMENT",
                "entries": {},
                "unresolved_entries": [missing],
                "assignment_count": 0,
                "entries_are_authoritative": False,
                "entry_provenance": [],
            }
            unresolved_total.append({"registry": registry_name, **missing})
            continue

        entries: dict[str, Any] = {}
        unresolved: list[dict[str, Any]] = []
        entry_provenance: list[dict[str, Any]] = []
        seen_provenance: set[tuple[str, int]] = set()

        for assignment_index, assignment_node in enumerate(nodes):
            environment = assignment_environments.get(id(assignment_node), {})
            candidate_entries, candidate_unknown = _registry_static_value(
                assignment_node,
                environment,
            )

            accepted_keys: set[str] = set()
            for entry_key, entry_value in candidate_entries.items():
                if entry_key in entries:
                    unresolved.append({
                        "entry_key": entry_key,
                        "line": getattr(assignment_node, "lineno", None),
                        "expression_type": type(assignment_node).__name__,
                        "reason": "DUPLICATE_REGISTRY_KEY_REJECTED",
                    })
                    continue
                entries[entry_key] = entry_value
                accepted_keys.add(entry_key)

            unresolved.extend(candidate_unknown)

            for item in _registry_entry_provenance(
                assignment_node,
                environment,
                registry_name=registry_name,
                source_path=ENTRYPOINT_PATH,
                source_blob_sha=context.entrypoint_blob_sha,
            ):
                root_key = item.get("root_key")
                identity = (
                    str(item.get("entry_key") or ""),
                    int(item.get("line") or 0),
                )
                if root_key in accepted_keys and identity not in seen_provenance:
                    entry_provenance.append(item)
                    seen_provenance.add(identity)

            if len(nodes) > 1 and assignment_index > 0:
                unresolved.append({
                    "entry_key": None,
                    "line": getattr(assignment_node, "lineno", None),
                    "expression_type": type(assignment_node).__name__,
                    "assignment_index": assignment_index + 1,
                    "reason": "MULTIPLE_REGISTRY_ASSIGNMENTS_STATIC_LOWER_BOUND",
                })

        if registry_name == "ACRL_OWNER_ROUTING":
            owner_routes: dict[str, list[str]] = {}

            for route_key, owner_id in list(entries.items()):
                if not isinstance(owner_id, str) or not owner_id.strip():
                    source_line = next(
                        (
                            item["line"]
                            for item in entry_provenance
                            if item.get("entry_key") == route_key
                        ),
                        None,
                    )
                    entries.pop(route_key, None)
                    unresolved.append({
                        "entry_key": route_key,
                        "owner_id": owner_id,
                        "line": source_line,
                        "expression_type": "StaticOwnerRoute",
                        "reason": "INVALID_OWNER_ID_REJECTED",
                    })
                    continue

                owner_routes.setdefault(
                    owner_id.strip().casefold(),
                    [],
                ).append(route_key)

            for owner_identity, route_keys in sorted(owner_routes.items()):
                if len(route_keys) < 2:
                    continue

                owner_value = next(
                    (
                        entries[route_key]
                        for route_key in route_keys
                        if route_key in entries
                    ),
                    owner_identity,
                )

                for route_key in sorted(route_keys):
                    source_line = next(
                        (
                            item["line"]
                            for item in entry_provenance
                            if item.get("entry_key") == route_key
                        ),
                        None,
                    )
                    entries.pop(route_key, None)
                    unresolved.append({
                        "entry_key": route_key,
                        "owner_id": owner_value,
                        "line": source_line,
                        "expression_type": "StaticOwnerRoute",
                        "reason": "DUPLICATE_OWNER_ID_REJECTED",
                    })

        entries = dict(sorted(entries.items()))
        unresolved = sorted(
            unresolved,
            key=lambda item: (
                str(item.get("entry_key") or ""),
                str(item.get("reason") or ""),
                int(item.get("line") or 0),
            ),
        )
        entry_provenance = sorted(
            entry_provenance,
            key=lambda item: (
                str(item.get("entry_key") or ""),
                int(item.get("line") or 0),
            ),
        )

        output[registry_name] = {
            "status": "PARTIAL" if unresolved else "STATIC_ENTRIES_RESOLVED",
            "entries": _redact_registry_secrets(entries),
            "unresolved_entries": unresolved,
            "assignment_count": len(nodes),
            "entries_are_authoritative": len(nodes) == 1 and not unresolved,
            "entry_provenance": entry_provenance,
        }
        unresolved_total.extend(
            {"registry": registry_name, **item}
            for item in unresolved
        )

    return {
        "source_path": ENTRYPOINT_PATH,
        "source_blob_sha": context.entrypoint_blob_sha,
        "extraction_method": "BOUNDED_AST_STATIC_ANALYSIS_NO_EVAL_NO_EXEC",
        "registries": output,
        "unresolved_entries": unresolved_total,
        "dynamic_expressions_executed": False,
    }


def _build_compliance_traceability(
    requirements: Mapping[str, Any] | None,
    evidence_data: Any,
    *,
    expected_source_commit_sha: str | None = None,
    tracked_blob_shas: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build conservative requirement -> implementation -> tests -> CI links.

    Verification requires exact, current Git object identities and exact run
    identities. When this helper is used without a validated source baseline,
    no implementation/test/CI link can be promoted to VERIFIED.
    """
    source_path = requirements.get("source_path") if isinstance(requirements, Mapping) else None
    source_sha = requirements.get("source_blob_sha") if isinstance(requirements, Mapping) else None
    expected_commit = expected_source_commit_sha if isinstance(expected_source_commit_sha, str) else None
    blob_index = dict(tracked_blob_shas or {})
    sha_pattern = re.compile(r"^[0-9a-f]{40}$")
    rows: list[dict[str, Any]] = []

    def valid_run_identity(candidate: Mapping[str, Any]) -> bool:
        run_id = candidate.get("run_id")
        attempt = candidate.get("run_attempt")
        return (
            (isinstance(run_id, (int, str)) and not isinstance(run_id, bool) and str(run_id).isdigit() and int(run_id) > 0)
            and (isinstance(attempt, (int, str)) and not isinstance(attempt, bool) and str(attempt).isdigit() and int(attempt) > 0)
        )

    def proven_links(value: Any, layer: str) -> list[dict[str, Any]]:
        if not isinstance(value, list) or expected_commit is None or not sha_pattern.fullmatch(expected_commit):
            return []
        accepted: list[dict[str, Any]] = []
        for candidate in value:
            if not isinstance(candidate, Mapping) or candidate.get("status") != "VERIFIED":
                continue
            path = candidate.get("path") if layer != "ci" else candidate.get("workflow_path")
            blob_sha = candidate.get("blob_sha") if layer != "ci" else candidate.get("workflow_blob_sha")
            if (
                not isinstance(path, str) or not path
                or not isinstance(blob_sha, str) or not sha_pattern.fullmatch(blob_sha)
                or candidate.get("source_commit_sha") != expected_commit
                or blob_index.get(path) != blob_sha
            ):
                continue
            if layer == "implementation":
                pass
            elif layer == "tests":
                head_sha = candidate.get("head_sha")
                if (
                    not valid_run_identity(candidate)
                    or not isinstance(head_sha, str)
                    or not sha_pattern.fullmatch(head_sha)
                    or head_sha != expected_commit
                ):
                    continue
            elif layer == "ci":
                head_sha = candidate.get("head_sha")
                if (
                    not valid_run_identity(candidate)
                    or not isinstance(head_sha, str)
                    or not sha_pattern.fullmatch(head_sha)
                    or head_sha != expected_commit
                ):
                    continue
            accepted.append(dict(candidate))
        return accepted

    for group in (\"business\", \"technical\"):
        values = requirements.get(group, []) if isinstance(requirements, Mapping) else []
        if not isinstance(values, list):
            continue
        for index, source in enumerate(values):
            if not isinstance(source, Mapping):
                continue
            implementation_links = source.get(\"implementation_links\", [])
            test_links = source.get(\"test_links\", [])
            ci_evidence = source.get(\"ci_evidence\", [])
            implementations = proven_links(implementation_links, \"implementation\")
            tests = proven_links(test_links, \"tests\")
            ci = proven_links(ci_evidence, \"ci\")

            implementation_status = \"VERIFIED\" if implementations else (\"UNKNOWN\" if not implementation_links else \"PARTIAL\")
            test_status = \"VERIFIED\" if tests else (\"UNKNOWN\" if not test_links else \"PARTIAL\")
            ci_status = \"VERIFIED\" if ci else (\"UNKNOWN\" if not ci_evidence else \"PARTIAL\")

            architecture_refs = source.get(\"architecture_refs\", [])
            exact_architecture_refs = []
            if isinstance(architecture_refs, list) and isinstance(source_path, str) and sha_pattern.fullmatch(str(source_sha or \"\")):
                exact_architecture_refs = [
                    dict(item) for item in architecture_refs
                    if isinstance(item, Mapping)
                    and item.get(\"source_path\") == source_path
                    and item.get(\"source_blob_sha\") == source_sha
                    and isinstance(item.get(\"id\"), str)
                    and item.get(\"id\")
                ]
            unresolved_architecture = source.get(\"unresolved_architecture_ids\", [])
            architecture_status = (
                \"VERIFIED\"
                if exact_architecture_refs and not unresolved_architecture
                else (\"PARTIAL\" if architecture_refs else \"UNKNOWN\")
            )
            layer_statuses = (architecture_status, implementation_status, test_status, ci_status)
            all_verified = all(item == \"VERIFIED\" for item in layer_statuses)
            row_status = \"VERIFIED\" if all_verified else (\"PARTIAL\" if any(item in {\"VERIFIED\", \"PARTIAL\"} for item in layer_statuses) else \"UNKNOWN\")
            requirement_id = source.get(\"requirement_id\", source.get(\"id\"))
            rows.append({
                \"requirement_id\": requirement_id,
                \"requirement_text\": source.get(\"requirement_text\", source.get(\"text\", source.get(\"requirement\"))),
                \"requirement_group\": group,
                \"source\": {
                    \"path\": source_path,
                    \"blob_sha\": source_sha,
                    \"source_pointer\": source.get(\"source_pointer\", f\"/requirements/{group}/{index}\"),
                },
                \"architecture\": {\"status\": architecture_status, \"records\": exact_architecture_refs},
                \"implementation\": {\"status\": implementation_status, \"records\": implementations},
                \"tests\": {\"status\": test_status, \"records\": tests},
                \"ci\": {\"status\": ci_status, \"records\": ci},
                \"status\": row_status,
                \"verification_policy\": \"EXACT_CURRENT_SOURCE_BLOB_AND_RUN_IDENTITY_REQUIRED_NO_SEMANTIC_GUESSING\",
            })

    status = \"VERIFIED\" if rows and all(row[\"status\"] == \"VERIFIED\" for row in rows) else (\"UNKNOWN\" if not rows or all(row[\"status\"] == \"UNKNOWN\" for row in rows) else \"PARTIAL\")
    return {
        \"status\": status,
        \"records\": rows,
        \"record_count\": len(rows),
        \"verified_count\": sum(row[\"status\"] == \"VERIFIED\" for row in rows),
        \"unknown_count\": sum(row[\"status\"] == \"UNKNOWN\" for row in rows),
        \"evidence_adapter_supplied\": evidence_data is not None,
        \"missing_links_remain_unknown\": True,
        \"implementation_test_ci_links_invented\": False,
    }


def _build_external_dependencies(session_context: Mapping[str, Any] | None, existing_records: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    """Describe external dependencies without asserting live verification."""
    current_task = str((session_context or {}).get(\"current_subtask\", \"\")) if isinstance(session_context, Mapping) else \"\"
    supplied = [dict(item) for item in (existing_records or ()) if isinstance(item, Mapping)]
    records: list[dict[str, Any]] = []
    by_id = {str(item.get(\"dependency_id\")): item for item in supplied if item.get(\"dependency_id\")}
    defaults = (
        (\"postgresql_target\", \"PostgreSQL target database\", \"Existing backend persistence owner\", \"Authenticated connection and migration/recovery integration tests\", True),
        (\"redis_shared_state\", \"Redis shared coordination state\", \"Existing backend cache/rate-limit owner\", \"Authenticated Redis integration and concurrency tests\", True),
        (\"github_reader\", \"Connected GitHub repository read access\", \"ChatGPT GitHub connector and repository permissions\", \"Read exact branch HEAD and file blob through connected GitHub\", False),
        (\"chatgpt_new_chat_acceptance\", \"Real ChatGPT new-chat retrieval and behavior\", \"ChatGPT product runtime and connected GitHub experience\", \"Fresh chat reads EntryPoint, state and Atlas and completes behavioral acceptance\", False),
    )
    for dependency_id, name, owner, method, required in defaults:
        prior = by_id.get(dependency_id, {})
        accepted = bool(
            prior.get(\"status\") == \"VERIFIED\"
            and isinstance(prior.get(\"last_verified_at\"), str)
            and prior.get(\"last_verified_at\")
            and isinstance(prior.get(\"evidence_reference\"), (str, Mapping))
            and prior.get(\"evidence_reference\")
            and isinstance(prior.get(\"owner\"), str)
            and prior.get(\"owner\")
            and isinstance(prior.get(\"verification_method\"), str)
            and prior.get(\"verification_method\")
            and isinstance(prior.get(\"freshness_policy\"), str)
            and prior.get(\"freshness_policy\")
        )
        records.append({
            \"dependency_id\": dependency_id,
            \"name\": name,
            \"owner\": prior.get(\"owner\", owner),
            \"verification_method\": prior.get(\"verification_method\", method),
            \"last_verified_at\": prior.get(\"last_verified_at\") if accepted else None,
            \"evidence_reference\": prior.get(\"evidence_reference\") if accepted else None,
            \"status\": \"VERIFIED\" if accepted else \"UNKNOWN\",
            \"freshness_policy\": prior.get(\"freshness_policy\", \"Must be revalidated for the applicable task and after relevant configuration or permission changes.\"),
            \"required_for_current_task\": bool(required and current_task.startswith(\"BACKEND-001-B4\")),
            \"secret_values_stored\": False,
            \"verification_boundary\": \"REPOSITORY_SCAN_CANNOT_PROVE_EXTERNAL_LIVE_SERVICE_STATE\",
        })
    return {
        \"status\": \"VERIFIED\" if records and all(item[\"status\"] == \"VERIFIED\" for item in records) else \"UNKNOWN\",
        \"records\": records,
        \"secret_values_stored\": False,
        \"live_external_state_inferred\": False,
    }


def _build_session_pack(
    context: Any,
    session_context: Mapping[str, Any] | None,
    *,
    test_data: Mapping[str, Any] | None,
    ci_data: Mapping[str, Any] | None,
    quality_data: Mapping[str, Any] | None,
    external_dependencies: Mapping[str, Any] | None,
    failure_data: Mapping[str, Any] | None = None,
    freshness_data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    \"\"\"Create compact, read-only resume context; never authorizes or mutates.\"\"\"
    session = dict(session_context or {})
    test_data = dict(test_data or {})
    ci_data = dict(ci_data or {})
    quality_data = dict(quality_data or {})
    selection = test_data.get(\"selection\", {}) if isinstance(test_data.get(\"selection\", {}), Mapping) else {}
    run_evidence = ci_data.get(\"run_evidence\", {}) if isinstance(ci_data.get(\"run_evidence\", {}), Mapping) else {}
    source_identity = {
        \"repository\": getattr(context, \"repository\", REPOSITORY_FULL_NAME),
        \"branch\": getattr(context, \"branch\", SOURCE_BRANCH),
        \"branch_tip_sha\": getattr(context, \"branch_tip_sha\", None),
        \"source_commit_sha\": getattr(context, \"source_commit_sha\", None),
        \"source_tree_sha\": getattr(context, \"source_tree_sha\", None),
        \"state_json_blob_sha\": getattr(context, \"state_blob_sha\", None),
        \"entrypoint_blob_sha\": getattr(context, \"entrypoint_blob_sha\", None),
        \"source_snapshot_fingerprint\": getattr(context, \"source_snapshot_fingerprint\", None),
    }
    task = {
        \"current_gate\": session.get(\"current_gate\"),
        \"current_task\": session.get(\"current_task\"),
        \"current_subtask\": session.get(\"current_subtask\"),
        \"current_subtask_status\": session.get(\"current_subtask_status\"),
        \"execution_status\": session.get(\"execution_status\"),
        \"acceptance_criteria\": list(session.get(\"acceptance_criteria\", [])) if isinstance(session.get(\"acceptance_criteria\"), list) else [],
    }
    dependencies = dict(external_dependencies or {})
    unknown_external = [item.get(\"dependency_id\") for item in dependencies.get(\"records\", []) if isinstance(item, Mapping) and item.get(\"status\") != \"VERIFIED\"]
    failure_data = dict(failure_data or {})
    session_failures = [
        {
            \"run_id\": item.get(\"run_id\"),
            \"run_attempt\": item.get(\"run_attempt\"),
            \"head_sha\": item.get(\"head_sha\"),
            \"conclusion\": item.get(\"conclusion\"),
            \"diagnosis_status\": item.get(\"diagnosis_status\", \"UNKNOWN\"),
        }
        for item in failure_data.get(\"records\", [])
        if isinstance(item, Mapping)
    ] if isinstance(failure_data.get(\"records\", []), list) else []
    freshness_data = dict(freshness_data or {})
    stale_evidence = [
        {\"kind\": \"SOURCE\", **dict(item)}
        for item in freshness_data.get(\"source_records\", [])
        if isinstance(item, Mapping) and item.get(\"status\") != \"CURRENT\"
    ] if isinstance(freshness_data.get(\"source_records\", []), list) else []
    ci_freshness_records = freshness_data.get(\"ci_run_records\", [])
    if isinstance(ci_freshness_records, list):
        stale_evidence.extend(
            {\"kind\": \"CI_RUN\", **dict(item)}
            for item in ci_freshness_records
            if isinstance(item, Mapping) and item.get(\"status\") != \"CURRENT\"
        )
    files_to_read = [
        \"REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py\",
        STATE_PATH,
        ATLAS_RELATIVE_PATH,
    ]
    for reference in (session.get(\"technical_master\"), session.get(\"technical_master_reference\"), session.get(\"task_work_plan\"), session.get(\"task_work_plan_candidate\")):
        if isinstance(reference, Mapping) and isinstance(reference.get(\"path\"), str) and reference[\"path\"] not in files_to_read:
            files_to_read.append(reference[\"path\"])
    return {
        \"status\": \"AVAILABLE\" if task[\"current_gate\"] and task[\"current_task\"] and task[\"current_subtask\"] else \"PARTIAL_MISSING_TASK_IDENTITY\",
        \"source_identity\": source_identity,
        \"task\": task,
        \"master_reference\": session.get(\"technical_master\", session.get(\"technical_master_reference\")),
        \"task_work_plan\": session.get(\"task_work_plan\", session.get(\"task_work_plan_candidate\")),
        \"completed_subtasks\": list(session.get(\"completed_subtasks\", [])) if isinstance(session.get(\"completed_subtasks\"), list) else [],
        \"remaining_subtasks\": list(session.get(\"remaining_subtasks\", [])) if isinstance(session.get(\"remaining_subtasks\"), list) else [],
        \"last_tests\": {
            \"status\": selection.get(\"status\", \"UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED\"),
            \"selected_test_paths\": list(selection.get(\"selected_test_paths\", [])) if isinstance(selection.get(\"selected_test_paths\", []), list) else [],
            \"execution_proven\": False,
        },
        \"last_ci\": {
            \"status\": run_evidence.get(\"status\", \"PARTIAL_OR_UNKNOWN\"),
            \"observations\": list(run_evidence.get(\"observations\", [])) if isinstance(run_evidence.get(\"observations\", []), list) else [],
        },
        \"failures\": session_failures,
        \"stale_evidence\": stale_evidence,
        \"files_to_read\": files_to_read,
        \"required_tests\": {
            \"status\": selection.get(\"status\", \"UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED\"),
            \"selected_test_paths\": list(selection.get(\"selected_test_paths\", [])) if isinstance(selection.get(\"selected_test_paths\", []), list) else [],
        },
        \"next_permitted_action\": \"Continue only the current state.json subtask after required owner, plan, source and test evidence is inspected; Atlas does not authorize execution.\",
        \"missing_external_verification\": unknown_external,
        \"quality_profile\": {
            \"static_policy_status\": quality_data.get(\"status\", \"UNKNOWN\"),
            \"external_chatgpt_behavior_acceptance_status\": \"UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN\",
        },
        \"resume_mode\": \"PARTIAL_RESUME\",
        \"authority\": {
            \"task_transition_authority\": False,
            \"execution_authority\": False,
            \"approval_authority\": False,
            \"evidence_authority\": False,
        },
        \"state_mutated\": False,
        \"external_reader_acceptance\": \"UNKNOWN_NOT_SUPPLIED\",
    }


def _build_failure_memory(ci_data: Mapping[str, Any] | None) -> dict[str, Any]:
    ci = dict(ci_data or {})
    run_evidence = ci.get(\"run_evidence\", {}) if isinstance(ci.get(\"run_evidence\", {}), Mapping) else {}
    observations = run_evidence.get(\"observations\", [])
    rows = []
    if isinstance(observations, list):
        for item in observations:
            if not isinstance(item, Mapping):
                continue
            conclusion = str(item.get(\"conclusion\", \"UNKNOWN\")).upper()
            if conclusion in {\"FAILURE\", \"CANCELLED\", \"TIMED_OUT\", \"ACTION_REQUIRED\"}:
                rows.append({
                    \"run_id\": item.get(\"run_id\"),
                    \"run_attempt\": item.get(\"run_attempt\"),
                    \"head_sha\": item.get(\"head_sha\"),
                    \"workflow_path\": item.get(\"workflow_path\"),
                    \"conclusion\": conclusion,
                    \"failure_fingerprint\": item.get(\"failure_fingerprint\"),
                    \"diagnosis_status\": \"UNKNOWN_LOGS_AND_ROOT_CAUSE_EVIDENCE_NOT_SUPPLIED\",
                    \"fix_claimed\": False,
                })
    return {
        \"status\": \"UNKNOWN\" if not rows else \"PARTIAL\",
        \"records\": rows,
        \"same_failure_reuse_requires_exact_run_attempt_head_and_failure_fingerprint\": True,
        \"diagnosis_invented\": False,
    }


def _build_verified_knowledge(
    requirements: Mapping[str, Any] | None,
    compliance: Mapping[str, Any],
) -> dict[str, Any]:
    rows = [
        row for row in compliance.get(\"records\", [])
        if isinstance(row, Mapping) and row.get(\"status\") == \"VERIFIED\"
    ]
    return {
        \"status\": \"VERIFIED\" if rows else \"UNKNOWN\",
        \"verified_requirement_ids\": [row.get(\"requirement_id\") for row in rows],
        \"verified_requirement_count\": len(rows),
        \"unverified_requirement_count\": max(0, len(compliance.get(\"records\", [])) - len(rows)),
        \"only_exact_source_code_test_and_ci_chains_are_verified\": True,
    }


def _build_evidence_freshness(
    context: AtlasContext,
    module_results: Sequence[ModuleResult],
    ci_data: Mapping[str, Any],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for module in module_results:
        for source in module.sources:
            rows.append({
                \"path\": source.path,
                \"blob_sha\": source.blob_sha,
                \"source_commit_sha\": source.source_commit_sha,
                \"owner_module\": module.module,
                \"status\": \"CURRENT\" if source.source_commit_sha == context.source_commit_sha else \"STALE\",
            })
    run_records = ci_data.get(\"run_evidence\", {}).get(\"observations\", []) if isinstance(ci_data.get(\"run_evidence\", {}), Mapping) else []
    run_freshness = []
    for item in run_records if isinstance(run_records, list) else []:
        if isinstance(item, Mapping):
            run_freshness.append({
                \"run_id\": item.get(\"run_id\"),
                \"run_attempt\": item.get(\"run_attempt\"),
                \"head_sha\": item.get(\"head_sha\"),
                \"status\": \"CURRENT\" if item.get(\"head_sha\") == context.source_commit_sha else \"STALE_OR_DIFFERENT_SOURCE_SHA\",
            })
    return {
        \"source_snapshot_fingerprint\": context.source_snapshot_fingerprint,
        \"source_records\": rows,
        \"ci_run_records\": run_freshness,
        \"external_facts_status\": \"UNKNOWN_REQUIRES_LIVE_EXTERNAL_VERIFICATION\",
        \"freshness_is_exact_identity_based\": True,
    }


def _build_change_history(context: AtlasContext, previous_baseline: Mapping[str, Any] | None) -> dict[str, Any]:
    if not previous_baseline or previous_baseline.get(\"source_commit_sha\") == context.source_commit_sha:
        return {
            \"status\": \"UNKNOWN_NO_DISTINCT_PREVIOUS_SOURCE_BASELINE\",
            \"previous_source_commit_sha\": previous_baseline.get(\"source_commit_sha\") if previous_baseline else None,
            \"current_source_commit_sha\": context.source_commit_sha,
            \"changed_paths\": [],
        }
    previous = previous_baseline.get(\"source_commit_sha\")
    if not isinstance(previous, str) or len(previous) != 40:
        return {\"status\": \"UNKNOWN_INVALID_PREVIOUS_SOURCE_IDENTITY\", \"changed_paths\": []}
    try:
        output = subprocess.run(
            [\"git\", \"diff-tree\", \"--no-commit-id\", \"--name-status\", \"-r\", previous, context.source_commit_sha],
            cwd=context.repository_root, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, check=False, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {\"status\": \"UNKNOWN_GIT_DIFF_UNAVAILABLE\", \"changed_paths\": []}
    if output.returncode != 0:
        return {\"status\": \"UNKNOWN_GIT_DIFF_UNAVAILABLE\", \"changed_paths\": []}
    changes = []
    for line in output.stdout.splitlines():
        fields = line.split(\"\\t\")
        if len(fields) >= 2:
            changes.append({\"change_type\": fields[0], \"paths\": fields[1:]})
    return {
        \"status\": \"CURRENT_EXACT_GIT_DIFF\",
        \"previous_source_commit_sha\": previous,
        \"current_source_commit_sha\": context.source_commit_sha,
        \"changed_paths\": changes,
        \"change_count\": len(changes),
    }


def _previous_atlas(context: AtlasContext) -> dict[str, Any] | None:
    \"\"\"Read the prior generated output from the current branch tip, if present.

    The source snapshot intentionally excludes the publisher-only Atlas commit,
    so this lookup must use the branch tip rather than the source-tree inventory.
    \"\"\"
    try:
        blob_sha = _git_text(
            context.repository_root,
            \"rev-parse\",
            f\"{context.branch_tip_sha}:{ATLAS_RELATIVE_PATH}\",
        )
        raw = _read_exact_blob(context, ATLAS_RELATIVE_PATH, blob_sha, MAX_OUTPUT_BYTES)
        payload = json.loads(raw.decode(\"utf-8-sig\"))
        if not isinstance(payload, dict) or payload.get(\"repository\") != REPOSITORY_FULL_NAME:
            return None
        if payload.get(\"atlas_schema_version\") != ATLAS_SCHEMA_VERSION:
            return None
        if payload.get(\"integrity\", {}).get(\"sha256\") != atlas_fingerprint(payload):
            return None
        return payload
    except Exception:
        return None


def _previous_atlas_run_observations(
    context: AtlasContext,
    previous: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    \"\"\"Reuse an already-read prior Atlas instead of fetching it a second time.\"\"\"
    if previous is None:
        previous = _previous_atlas(context)
    if not previous:
        return []
    baseline = previous.get(\"source_baseline\", {})
    if not isinstance(baseline, Mapping) or baseline.get(\"source_commit_sha\") != context.source_commit_sha:
        return []
    ci = previous.get(\"ci_evidence\", {})
    observations = ci.get(\"run_evidence\", {}).get(\"observations\", []) if isinstance(ci, Mapping) else []
    if not observations:
        for module in previous.get(\"modules\", []):
            if isinstance(module, Mapping) and module.get(\"module\") == \"ci_intelligence\":
                records = module.get(\"records\", [])
                if records and isinstance(records[0], Mapping):
                    observations = records[0].get(\"run_evidence\", {}).get(\"observations\", [])
                break
    return [dict(item) for item in observations if isinstance(item, Mapping)] if isinstance(observations, list) else []


def _merge_run_observations(old: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[int, int, str], dict[str, Any]] = {}
    for item in (*old, *new):
        try:
            key = (int(item[\"run_id\"]), int(item[\"run_attempt\"]), str(item[\"head_sha\"]))
        except (KeyError, TypeError, ValueError):
            continue
        merged[key] = dict(item)
    return [merged[key] for key in sorted(merged)]


def _build_module_results(
    context: AtlasContext,
    repository_result: ModuleResult,
    run_observations: Sequence[Mapping[str, Any]],
) -> list[ModuleResult]:
    results: list[ModuleResult] = [repository_result]
    ownership = build_ownership_intelligence(context)
    results.append(ownership)
    architecture = build_architecture_intelligence(context, ownership_result=ownership)
    results.append(architecture)
    dependency = build_dependency_intelligence(context)
    results.append(dependency)
    contracts = build_contract_intelligence(context)
    results.append(contracts)
    tests = build_test_intelligence(context)
    results.append(tests)
    ci = build_ci_intelligence(context, run_observations=run_observations)
    results.append(ci)
    research = build_research_intelligence(context)
    results.append(research)
    impact = build_change_impact_intelligence(context)
    results.append(impact)
    architecture_data = _module_data(architecture)
    requirement_data = architecture_data.get(\"requirements\", {})
    requirement_records: list[Mapping[str, Any]] = []
    if isinstance(requirement_data, Mapping):
        for group in (\"business\", \"technical\"):
            values = requirement_data.get(group, [])
            if isinstance(values, list):
                requirement_records.extend(row for row in values if isinstance(row, Mapping))
    evidence = build_evidence_intelligence(context, requirements=requirement_records)
    results.append(evidence)
    continuity = build_continuity_intelligence(context)
    results.append(continuity)
    delivery = build_delivery_verification(context)
    results.append(delivery)
    quality = build_quality_intelligence(context)
    results.append(quality)
    return results


def _verify_live_remote_tip(context: AtlasContext) -> None:
    remote = _git_text(context.repository_root, \"ls-remote\", \"origin\", f\"refs/heads/{SOURCE_BRANCH}\")
    matches = [line.split()[0] for line in remote.splitlines() if line.split()]
    if len(matches) != 1 or matches[0] != context.branch_tip_sha:
        raise AtlasGenerationError(\"Live reos-development tip changed or cannot be uniquely resolved; refusing stale generation.\")


def build_atlas_from_context(
    context: AtlasContext,
    repository_result: ModuleResult | None = None,
    *,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    \"\"\"Build all Atlas sections from one immutable, validated T16 snapshot.\"\"\"
    context.validate()
    entries = _entry_map(context)
    if repository_result is None:
        repository_result = make_module_result(
            \"repository_intelligence\", ModuleStatus.CURRENT,
            records=context.tracked_entries,
            findings=(\"Reused the caller-supplied immutable Git/T16 repository context.\",),
            input_payload={\"source_commit_sha\": context.source_commit_sha, \"source_tree_sha\": context.source_tree_sha},
            metrics={\"tracked_entry_count\": len(context.tracked_entries)},
        )
    if repository_result.module != \"repository_intelligence\":
        raise AtlasGenerationError(\"The repository module input must belong to the existing T16 repository owner.\")
    repository_result.validate()

    previous = _previous_atlas(context)
    previous_runs = _previous_atlas_run_observations(context, previous)
    merged_runs = _merge_run_observations(previous_runs, run_observations)
    results = _build_module_results(context, repository_result, merged_runs)
    inventory, indexes = _public_inventory(context, repository_result)
    required_paths = {STATE_PATH, ENTRYPOINT_PATH, PLAN_PATH, GENERATION_PLAN_PATH, SCHEMA_PATH, GENERATOR_PATH}
    missing = sorted(required_paths - set(entries))
    if missing:
        raise AtlasGenerationError(\"Required source-bound Atlas files are missing: \" + \", \".join(missing))

    plan_entry = entries[PLAN_PATH]
    generation_entry = entries[GENERATION_PLAN_PATH]
    schema_entry = entries[SCHEMA_PATH]
    generator_entry = entries[GENERATOR_PATH]

    ownership_result = _module_by_name(results, \"ownership_intelligence\")
    architecture_result = _module_by_name(results, \"architecture_intelligence\")
    dependency_result = _module_by_name(results, \"dependency_intelligence\")
    test_result = _module_by_name(results, \"test_intelligence\")
    ci_result = _module_by_name(results, \"ci_intelligence\")
    research_result = _module_by_name(results, \"research_intelligence\")
    impact_result = _module_by_name(results, \"change_impact_intelligence\")
    evidence_result = _module_by_name(results, \"evidence_intelligence\")
    continuity_result = _module_by_name(results, \"continuity_intelligence\")
    delivery_result = _module_by_name(results, \"delivery_verification\")
    quality_result = _module_by_name(results, \"quality_intelligence\")

    ownership = _module_data(ownership_result)
    architecture = _module_data(architecture_result)
    dependency = _module_data(dependency_result)
    tests = _module_data(test_result)
    ci = _module_data(ci_result)
    research = _module_data(research_result)
    impact = _module_data(impact_result)
    evidence = _module_data(evidence_result)
    delivery = _module_data(delivery_result)
    quality = _module_data(quality_result)

    execution_context = architecture.get(\"execution_context\", {})
    if not isinstance(execution_context, Mapping):
        execution_context = {}
    external_dependencies = _build_external_dependencies(execution_context, ())
    failure_memory = _build_failure_memory(ci)
    evidence_freshness = _build_evidence_freshness(context, results, ci)
    session_quality = dict(quality)
    session_quality[\"status\"] = _status_text(quality_result.status) if quality_result else \"UNKNOWN\"
    session_pack = _build_session_pack(
        context, execution_context,
        test_data=tests,
        ci_data=ci,
        quality_data=session_quality,
        external_dependencies=external_dependencies,
        failure_data=failure_memory,
        freshness_data=evidence_freshness,
    )
    requirements = architecture.get(\"requirements\", {})
    if not isinstance(requirements, Mapping):
        requirements = {}
    compliance = _build_compliance_traceability(
        requirements, evidence,
        expected_source_commit_sha=context.source_commit_sha,
        tracked_blob_shas={path: str(item.get(\"object_sha\", \"\")) for path, item in entries.items()},
    )
    verified_knowledge = _build_verified_knowledge(requirements, compliance)
    change_history = _build_change_history(context, previous.get(\"source_baseline\") if previous else None)
    registries = _extract_entrypoint_registries(context)
    ownership_status = _status_text(ownership_result.status) if ownership_result else \"UNKNOWN\"
    registry_statuses = [
        item.get(\"status\")
        for item in registries.get(\"registries\", {}).values()
        if isinstance(item, Mapping)
    ]
    if (
        registries.get(\"unresolved_entries\")
        or any(status != \"STATIC_ENTRIES_RESOLVED\" for status in registry_statuses)
    ) and ownership_status == \"CURRENT\":
        ownership_status = \"PARTIAL\"

    dependency_graph = dependency.get(\"dependency_graph\", {})
    static_imports = dependency_graph.get(\"resolved_static_import_edges\", []) if isinstance(dependency_graph, Mapping) else []
    architecture_index = dict(architecture.get(\"architecture\", {})) if isinstance(architecture.get(\"architecture\", {}), Mapping) else {}
    architecture_index.update({
        \"ownership_reconciliation\": ownership,
        \"documentation_references\": architecture.get(\"documentation_references\", {}),
        \"quality_policy_owner\": ENTRYPOINT_PATH,
    })
    reverse: dict[str, list[str]] = {}
    for edge in static_imports if isinstance(static_imports, list) else []:
        if isinstance(edge, Mapping):
            source, target = edge.get(\"source_path\"), edge.get(\"target_path\")
            if isinstance(source, str) and isinstance(target, str):
                reverse.setdefault(target, []).append(source)
    reverse_edges = [
        {\"target_path\": target, \"imported_by\": sorted(set(paths), key=str.casefold)}
        for target, paths in sorted(reverse.items(), key=lambda pair: pair[0].casefold())
    ]

    module_dicts = [item.to_dict() for item in results]
    module_statuses = {item.module: item.status.value for item in results}
    test_inventory = tests.get(\"inventory\", {})
    test_selection = tests.get(\"selection\", {})
    workflow_inventory = ci.get(\"workflow_inventory\", {})
    run_evidence = ci.get(\"run_evidence\", {})
    change_impact = impact
    contract_data = _module_data(_module_by_name(results, \"contract_intelligence\"))

    # This source commit is the exact source snapshot after the existing
    # publisher-only commit exclusion performed by T16's repository owner.
    atlas: dict[str, Any] = {
        \"atlas_schema_version\": ATLAS_SCHEMA_VERSION,
        \"status\": (
            AtlasStatus.PARTIAL.value
            if _overall_status(results) == AtlasStatus.CURRENT.value
            else _overall_status(results)
        ),
        \"repository\": REPOSITORY_FULL_NAME,
        \"source_baseline\": {
            \"repository\": REPOSITORY_FULL_NAME,
            \"source_branch\": SOURCE_BRANCH,
            \"source_commit_sha\": context.source_commit_sha,
            \"source_tree_sha\": context.source_tree_sha,
            \"state_json_path\": STATE_PATH,
            \"state_json_blob_sha\": context.state_blob_sha,
            \"entrypoint_path\": ENTRYPOINT_PATH,
            \"entrypoint_blob_sha\": context.entrypoint_blob_sha,
            \"atlas_schema_path\": SCHEMA_PATH,
            \"atlas_schema_blob_sha\": schema_entry.get(\"object_sha\"),
            \"implementation_plan_path\": PLAN_PATH,
            \"implementation_plan_blob_sha\": plan_entry.get(\"object_sha\"),
            \"generation_plan_path\": GENERATION_PLAN_PATH,
            \"generation_plan_blob_sha\": generation_entry.get(\"object_sha\"),
            \"publication_branch\": SOURCE_BRANCH,
            \"reference_path\": ATLAS_RELATIVE_PATH,
        },
        \"authority_model\": {
            \"atlas_role\": \"DERIVED_TECHNICAL_REFERENCE_ONLY\",
            \"execution_authority\": False,
            \"task_state_authority\": False,
            \"approval_authority\": False,
            \"evidence_authority\": False,
            \"state_json_is_sole_task_status_authority\": True,
            \"github_is_canonical_code_and_history_source\": True,
            \"acrl_is_continuity_and_recovery_boundary_only\": True,
        },
        \"session_pack\": session_pack,
        \"coverage\": {
            \"tracked_entry_count\": len(context.tracked_entries),
            \"inventory_entry_count\": len(inventory),
            \"inventory_complete\": True,
            \"t16_classified_entry_count\": len(context.t16_metadata),
            \"t16_coverage_is_not_used_as_git_inventory_coverage\": True,
            \"semantic_coverage\": \"PARTIAL_BY_DESIGN\",
            \"runtime_relationships_proven\": False,
            \"all_repository_code_semantics_proven\": False,
        },
        \"inventory\": {
            \"source\": \"git ls-tree -r -z --full-tree \" + context.source_commit_sha,
            \"entries\": inventory,
            \"indexes\": indexes,
        },
        \"ownership\": {
            \"status\": ownership_status,
            \"registry_extraction\": registries,
            \"existing_acrl_owner_reconciliation\": ownership,
            \"owner_registry_created\": False,
        },
        \"architecture\": architecture_index,
        \"requirements\": requirements,
        \"symbols\": {
            \"status\": dependency.get(\"symbol_intelligence\", {}).get(\"status\", \"UNKNOWN\") if isinstance(dependency.get(\"symbol_intelligence\", {}), Mapping) else \"UNKNOWN\",
            \"records\": dependency.get(\"symbol_intelligence\", {}).get(\"symbols\", []) if isinstance(dependency.get(\"symbol_intelligence\", {}), Mapping) else [],
            \"owner\": \"EXISTING_T16_SYMBOL_INTELLIGENCE\",
            \"duplicate_symbol_extractor_created\": False,
        },
        \"relationships\": {
            \"static_imports\": static_imports,
            \"reverse_static_imports\": reverse_edges,
            \"contract_relationships\": contract_data,
            \"test_to_source_links_are_static_only\": True,
            \"runtime_relationships_proven\": False,
        },
        \"dependency_impact\": {
            \"impact_analysis\": change_impact,
            \"status\": change_impact.get(\"status\", \"UNKNOWN\") if isinstance(change_impact, Mapping) else \"UNKNOWN\",
            \"t17_engine_invoked_by_atlas\": False,
        },
        \"workflow_graph\": {
            \"status\": _status_text(ci_result.status) if ci_result else \"UNKNOWN\",
            \"workflows\": workflow_inventory,
            \"publisher_and_state_writer_hints\": ci.get(\"publisher_and_state_writer_hints\", {}),
            \"workflow_relationships_are_static_hints_only\": True,
        },
        \"test_map\": {
            \"status\": _status_text(test_result.status) if test_result else \"UNKNOWN\",
            \"inventory\": test_inventory,
            \"selection\": test_selection,
            \"test_execution_proven_by_generation\": False,
        },
        \"compliance_traceability\": compliance,
        \"engineering_quality\": {
            \"status\": _status_text(quality_result.status) if quality_result else \"UNKNOWN\",
            \"policy_owner\": ENTRYPOINT_PATH,
            \"policy_record\": {
                \"required_behavior_coverage\": quality.get(\"required_behavior_coverage\", {}),
                \"behavior_acceptance\": quality.get(\"behavior_acceptance\", {}),
                \"policy_owner\": quality.get(\"policy_owner\", {}),
            },
            \"external_chatgpt_behavior_acceptance_status\": \"UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN\",
        },
        \"verified_knowledge\": verified_knowledge,
        \"research_memory\": {
            \"status\": _status_text(research_result.status) if research_result else \"UNKNOWN\",
            \"cache\": research.get(\"cache\", {}) if isinstance(research, Mapping) else {},
            \"topics\": research.get(\"topics\", []) if isinstance(research, Mapping) else [],
            \"owner_availability\": research.get(\"existing_research_owners\", []) if isinstance(research, Mapping) else [],
            \"research_cache_owner_reused\": True,
            \"new_research_database_created\": False,
        },
        \"ci_evidence\": {
            \"status\": _status_text(ci_result.status) if ci_result else \"UNKNOWN\",
            \"run_evidence\": run_evidence,
            \"validated_run_identity_fields\": [\"run_id\", \"run_attempt\", \"head_sha\"],
        },
        \"failure_memory\": failure_memory,
        \"delivery_verification\": {
            \"status\": _status_text(delivery_result.status) if delivery_result else \"UNKNOWN\",
            \"records\": delivery,
            \"saved_file_readback_assumed\": False,
        },
        \"evidence_freshness\": evidence_freshness,
        \"external_dependencies\": external_dependencies,
        \"change_history\": change_history,
        \"modules\": module_dicts,
        \"provenance\": {
            \"generator_version\": ATLAS_SCHEMA_VERSION,
            \"generator_path\": GENERATOR_PATH,
            \"generator_blob_sha\": generator_entry.get(\"object_sha\"),
            \"schema_path\": SCHEMA_PATH,
            \"schema_blob_sha\": schema_entry.get(\"object_sha\"),
            \"implementation_plan_blob_sha\": plan_entry.get(\"object_sha\"),
            \"generation_plan_blob_sha\": generation_entry.get(\"object_sha\"),
            \"source_snapshot_fingerprint\": context.source_snapshot_fingerprint,
            \"t16\": {
                \"status\": \"AVAILABLE\",
                \"fingerprint\": getattr(context.t16_snapshot, \"fingerprint\", None),
                \"metadata_count\": len(context.t16_metadata),
                \"single_repository_snapshot_reused\": True,
            },
            \"module_statuses\": module_statuses,
            \"module_errors\": {item.module: list(item.errors) for item in results if item.errors},
            \"previous_ci_run_history_reused\": bool(previous_runs),
            \"no_full_repository_source_copied\": True,
            \"sensitive_path_names_redacted\": True,
            \"secret_values_copied\": False,
            \"repository_state_mutated\": False,
        },
        \"known_limitations\": [
            \"Git inventory completeness applies only to the exact tracked source commit; it is not semantic completeness.\",
            \"The generated Atlas file is excluded from its own source inventory and is explicitly recorded in inventory indexes.\",
            \"Sensitive path names are redacted; raw secret values are never read or copied into the Atlas.\",
            \"Static import and workflow edges do not prove runtime calls or workflow execution.\",
            \"T16 test metadata unavailable in a fixture remains UNKNOWN; another test scanner is not substituted.\",
            \"T17 change impact remains UNKNOWN without its exact existing report or validated baseline input.\",
            \"Research cache reuse requires explicit valid cache input; Atlas does not create a cache or research database.\",
            \"T23 requires exact request, references, registry and store inputs; Atlas does not create an evidence store.\",
            \"T07, T14 and T24 actual continuity outcomes remain UNKNOWN without validated owner result objects.\",
            \"Saved-file delivery requires exact connected-GitHub readback content and blob SHA.\",
            \"Static quality-policy presence does not prove real ChatGPT behavior or new-chat retrieval.\",
            \"The Atlas never changes state.json, advances a gate, approves architecture, or authorizes execution.\",
        ],
        \"integrity_validation\": {
            \"module\": \"integrity_validation\", \"status\": \"UNKNOWN\", \"records\": [],
            \"findings\": [], \"sources\": [], \"input_fingerprint\": \"0\" * 64,
            \"output_fingerprint\": \"0\" * 64, \"errors\": [], \"metrics\": {},
        },
        \"integrity\": {\"algorithm\": \"sha256\", \"sha256\": \"0\" * 64},
    }

    integrity_result = build_integrity_validation(context, atlas)
    atlas[\"integrity_validation\"] = integrity_result.to_dict()
    if integrity_result.status is ModuleStatus.FAILED:
        atlas[\"status\"] = AtlasStatus.INVALID.value
    atlas[\"integrity\"][\"sha256\"] = atlas_fingerprint(atlas)
    encoded = json.dumps(atlas, sort_keys=True, ensure_ascii=False, allow_nan=False).encode(\"utf-8\")
    if len(encoded) > MAX_OUTPUT_BYTES:
        raise AtlasGenerationError(\"The Atlas exceeds the 100 MB output limit.\")
    return atlas


def build_atlas(
    repository_root: Path | str,
    *,
    require_live_tip: bool = True,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    context, repository_result = build_repository_context(
        repository_root, expected_branch=SOURCE_BRANCH,
    )
    if require_live_tip:
        _verify_live_remote_tip(context)
    atlas = build_atlas_from_context(
        context, repository_result, run_observations=run_observations,
    )
    if require_live_tip:
        _verify_live_remote_tip(context)
    return atlas


def write_json_atomic(path: Path, payload: Mapping[str, Any], *, repository_root: Path) -> None:
    output_path = Path(path).expanduser().resolve()
    root = Path(repository_root).expanduser().resolve()
    try:
        output_path.relative_to(root)
    except ValueError:
        pass
    else:
        raise AtlasGenerationError(\"Atlas output must be outside the repository checkout.\")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + \"\\n\"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f\".{output_path.name}.\", suffix=\".tmp\", dir=output_path.parent,
    )
    try:
        with os.fdopen(descriptor, \"w\", encoding=\"utf-8\", newline=\"\\n\") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, output_path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(\"--repo-root\", type=Path, default=Path.cwd())
    parser.add_argument(\"--output\", type=Path, required=True)
    parser.add_argument(\"--expected-branch\", default=SOURCE_BRANCH)
    parser.add_argument(\"--require-live-tip\", action=\"store_true\")
    parser.add_argument(\"--upstream-run-id\", type=int)
    parser.add_argument(\"--upstream-run-attempt\", type=int)
    parser.add_argument(\"--upstream-head-sha\")
    parser.add_argument(\"--upstream-workflow-name\")
    parser.add_argument(\"--upstream-event\")
    parser.add_argument(\"--upstream-conclusion\")
    args = parser.parse_args(argv)
    if args.expected_branch != SOURCE_BRANCH:
        parser.error(\"Only canonical reos-development generation is allowed.\")
    observations: list[dict[str, Any]] = []
    required = (
        args.upstream_run_id, args.upstream_run_attempt,
        args.upstream_head_sha, args.upstream_workflow_name,
        args.upstream_conclusion,
    )
    if any(value is not None for value in required):
        if not all(value is not None for value in required):
            parser.error(\"Upstream evidence requires run ID, attempt, head SHA, workflow name and conclusion together.\")
        observations.append({
            \"run_id\": args.upstream_run_id,
            \"run_attempt\": args.upstream_run_attempt,
            \"head_sha\": args.upstream_head_sha,
            \"workflow_name\": args.upstream_workflow_name,
            \"event\": args.upstream_event,
            \"conclusion\": args.upstream_conclusion,
        })
    atlas = build_atlas(args.repo_root, require_live_tip=args.require_live_tip, run_observations=observations)
    write_json_atomic(args.output, atlas, repository_root=args.repo_root)
    print(json.dumps({
        \"status\": atlas[\"status\"],
        \"source_commit_sha\": atlas[\"source_baseline\"][\"source_commit_sha\"],
        \"source_tree_sha\": atlas[\"source_baseline\"][\"source_tree_sha\"],
        \"tracked_entry_count\": atlas[\"coverage\"][\"tracked_entry_count\"],
        \"inventory_complete\": atlas[\"coverage\"][\"inventory_complete\"],
        \"module_statuses\": atlas[\"provenance\"][\"module_statuses\"],
        \"integrity_sha256\": atlas[\"integrity\"][\"sha256\"],
        \"output\": str(args.output.resolve()),
    }, indent=2))
    return 0 if atlas[\"status\"] in {AtlasStatus.CURRENT.value, AtlasStatus.PARTIAL.value} else 2


# Preserve the existing package import contract without adding or changing a
# third file. Tests and existing callers import these helpers from the package
# root; publishing them here keeps the compatibility boundary in one owner.
def _publish_package_helpers() -> None:
    package = sys.modules.get(__package__ or \"\")
    if package is None:
        return
    for name in (
        \"_build_compliance_traceability\",
        \"_build_external_dependencies\",
        \"_build_session_pack\",
    ):
        setattr(package, name, globals()[name])


_publish_package_helpers()


if __name__ == \"__main__\":
    raise SystemExit(main())
"}### Part 2 of 5

```python
            result[normalized_key] = value
        return True, result, None

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        ok, value, reason = _safe_static_value(
            node.operand,
            assignments,
            depth=depth + 1,
            seen=seen,
            budget=budget,
        )
        if ok and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True, -value if isinstance(node.op, ast.USub) else value, None
        return False, None, reason or "UNSUPPORTED_UNARY_EXPRESSION"

    return False, None, "DYNAMIC_EXPRESSION_NOT_EXECUTED"


def _registry_static_value(
    node: ast.AST,
    assignments: Mapping[str, ast.AST],
    *,
    name_stack: frozenset[str] = frozenset(),
    entry_path: str = "",
    depth: int = 0,
    budget: list[int] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Resolve a static lower bound while isolating every unresolved child."""
    if budget is None:
        budget = [MAX_STATIC_AST_NODES]
    budget[0] -= 1
    if budget[0] < 0:
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": "STATIC_NODE_BUDGET_EXCEEDED",
        }]
    if depth > MAX_STATIC_DEPTH:
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": "STATIC_NESTING_LIMIT_EXCEEDED",
        }]

    if isinstance(node, ast.Name):
        if node.id in name_stack or node.id not in assignments:
            return {}, [{
                "entry_key": entry_path or None,
                "line": getattr(node, "lineno", None),
                "expression_type": type(node).__name__,
                "reason": "CYCLIC_OR_UNRESOLVED_STATIC_NAME",
            }]
        return _registry_static_value(
            assignments[node.id],
            assignments,
            name_stack=name_stack | {node.id},
            entry_path=entry_path or node.id,
            depth=depth + 1,
            budget=budget,
        )

    if not isinstance(node, ast.Dict):
        ok, value, reason = _safe_static_value(
            node,
            assignments,
            depth=depth + 1,
            seen=name_stack,
            budget=budget,
        )
        if ok and isinstance(value, dict):
            return value, []
        return {}, [{
            "entry_key": entry_path or None,
            "line": getattr(node, "lineno", None),
            "expression_type": type(node).__name__,
            "reason": reason or "REGISTRY_ROOT_IS_NOT_A_STATIC_DICTIONARY",
        }]

    resolved: dict[str, Any] = {}
    unresolved: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for key_node, value_node in zip(node.keys, node.values):
        budget[0] -= 1
        if budget[0] < 0:
            unresolved.append({
                "entry_key": entry_path or None,
                "line": (
                    getattr(key_node, "lineno", None)
                    if key_node is not None
                    else getattr(value_node, "lineno", None)
                ),
                "expression_type": "Dict",
                "reason": "STATIC_NODE_BUDGET_EXCEEDED",
            })
            break

        if key_node is None:
            unresolved.append({
                "entry_key": entry_path or None,
                "line": getattr(value_node, "lineno", None),
                "expression_type": "DictUnpack",
                "reason": "DICTIONARY_UNPACKING_NOT_EXECUTED",
            })
            continue

        key_ok, key, key_reason = _safe_static_value(
            key_node,
            assignments,
            seen=name_stack,
            budget=budget,
        )
        if not key_ok or not isinstance(key, (str, int, float, bool)):
            unresolved.append({
                "entry_key": entry_path or None,
                "line": getattr(key_node, "lineno", None),
                "expression_type": type(key_node).__name__,
                "reason": key_reason or "UNSAFE_REGISTRY_KEY",
            })
            continue

        normalized_key = str(key)
        child_path = f"{entry_path}.{normalized_key}" if entry_path else normalized_key
        if normalized_key in seen_keys:
            unresolved.append({
                "entry_key": child_path,
                "line": getattr(key_node, "lineno", None),
                "expression_type": type(key_node).__name__,
                "reason": "DUPLICATE_REGISTRY_KEY_REJECTED",
            })
            continue
        seen_keys.add(normalized_key)

        if isinstance(value_node, ast.Dict):
            child_value, child_unknown = _registry_static_value(
                value_node,
                assignments,
                name_stack=name_stack,
                entry_path=child_path,
                depth=depth + 1,
                budget=budget,
            )
            if child_value or not child_unknown:
                resolved[normalized_key] = child_value
            unresolved.extend(child_unknown)
            continue

        if isinstance(value_node, ast.Name):
            value_ok, value, value_reason = _safe_static_value(
                value_node,
                assignments,
                seen=name_stack,
                budget=budget,
            )
            if value_ok:
                resolved[normalized_key] = value
                continue

            referenced = assignments.get(value_node.id)
            if isinstance(referenced, (ast.Dict, ast.Name)):
                child_value, child_unknown = _registry_static_value(
                    value_node,
                    assignments,
                    name_stack=name_stack,
                    entry_path=child_path,
                    depth=depth + 1,
                    budget=budget,
                )
                if child_value or not child_unknown:
                    resolved[normalized_key] = child_value
                unresolved.extend(child_unknown)
            else:
                unresolved.append({
                    "entry_key": child_path,
                    "line": getattr(value_node, "lineno", None),
                    "expression_type": type(value_node).__name__,
                    "reason": value_reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                })
            continue

        if isinstance(value_node, (ast.List, ast.Tuple)):
            sequence: list[Any] = []
            for index, child in enumerate(value_node.elts):
                ok, child_result, reason = _safe_static_value(
                    child,
                    assignments,
                    seen=name_stack,
                    budget=budget,
                )
                if ok:
                    sequence.append(child_result)
                else:
                    sequence.append({
                        "$unresolved_expression": type(child).__name__,
                        "$reason": reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                    })
                    unresolved.append({
                        "entry_key": f"{child_path}[{index}]",
                        "line": getattr(child, "lineno", None),
                        "expression_type": type(child).__name__,
                        "reason": reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                    })
            resolved[normalized_key] = sequence
            continue

        value_ok, value, value_reason = _safe_static_value(
            value_node,
            assignments,
            seen=name_stack,
            budget=budget,
        )
        if value_ok:
            resolved[normalized_key] = value
        else:
            unresolved.append({
                "entry_key": child_path,
                "line": getattr(value_node, "lineno", None),
                "expression_type": type(value_node).__name__,
                "reason": value_reason or "DYNAMIC_EXPRESSION_NOT_EXECUTED",
            })

    return dict(sorted(resolved.items())), unresolved


def _redact_registry_secrets(value: Any, key: str | None = None) -> Any:
    """Prevent secret-like registry fields from becoming durable Atlas data."""
    if key is not None:
        lowered = key.casefold().replace("-", "_")
        if any(token in lowered for token in ("secret", "password", "credential", "api_key", "token", "private_key")):
            return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(child_key): _redact_registry_secrets(child, str(child_key)) for child_key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_registry_secrets(child) for child in value]
    if isinstance(value, str):
        stripped = value.strip()
        lowered_value = stripped.casefold()
        if (
            stripped.startswith(("ghp_", "github_pat_", "gho_", "ghu_", "ghs_", "ghr_", "xoxb-", "xoxp-", "sk-", "AIza"))
            or "-----begin" in lowered_value and "private key-----" in lowered_value
            or re.search(r"://[^/@:]+:[^/@]+@", stripped) is not None
            or (stripped.startswith("eyJ") and stripped.count(".") == 2)
        ):
            return "[REDACTED]"
    return value

def _registry_entry_provenance(
    node: ast.AST,
    assignments: Mapping[str, ast.AST],
    *,
    registry_name: str,
    source_path: str,
    source_blob_sha: str,
) -> list[dict[str, Any]]:
    """Return exact EntryPoint blob and line provenance for every static entry."""
    records: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    visited_aliases: set[tuple[str, str]] = set()
    budget = [MAX_STATIC_AST_NODES]

    def walk(
        candidate: ast.AST,
        prefix: str = "",
        root_key: str | None = None,
        depth: int = 0,
    ) -> None:
        budget[0] -= 1
        if budget[0] < 0 or depth > MAX_STATIC_DEPTH:
            return

        if isinstance(candidate, ast.Name):
            marker = (candidate.id, prefix)
            if marker in visited_aliases or candidate.id not in assignments:
                return
            visited_aliases.add(marker)
            walk(
                assignments[candidate.id],
                prefix,
                root_key,
                depth + 1,
            )
            return

        if not isinstance(candidate, ast.Dict):
            return

        local_seen: set[str] = set()
        for key_node, value_node in zip(candidate.keys, candidate.values):
            budget[0] -= 1
            if budget[0] < 0:
                return
            if key_node is None:
                continue

            key_ok, key, _ = _safe_static_value(
                key_node,
                assignments,
                budget=budget,
            )
            if not key_ok or not isinstance(key, (str, int, float, bool)):
                continue

            normalized_key = str(key)
            if normalized_key in local_seen:
                continue
            local_seen.add(normalized_key)

            entry_path = f"{prefix}.{normalized_key}" if prefix else normalized_key
            entry_root = root_key if root_key is not None else normalized_key
            key_line = getattr(key_node, "lineno", None)
            value_line = getattr(value_node, "lineno", None)
            line = value_line or key_line

            if entry_path not in seen_paths and isinstance(line, int):
                records.append({
                    "registry": registry_name,
                    "entry_key": entry_path,
                    "root_key": entry_root,
                    "source_path": source_path,
                    "source_blob_sha": source_blob_sha,
                    "line": line,
                    "key_line": key_line,
                    "value_line": value_line,
                    "expression_type": type(value_node).__name__,
                })
                seen_paths.add(entry_path)

            if isinstance(value_node, (ast.Dict, ast.Name)):
                walk(
                    value_node,
                    entry_path,
                    entry_root,
                    depth + 1,
                )

    walk(node)
    return records

def _extract_entrypoint_registries(context: AtlasContext) -> dict[str, Any]:
    """Extract the registry's safe static lower bound from its exact Git blob."""
    raw = _read_exact_blob(
        context,
        ENTRYPOINT_PATH,
        context.entrypoint_blob_sha,
        MAX_ENTRYPOINT_BYTES,
    )
    try:
        tree = ast.parse(raw.decode("utf-8-sig"), filename=ENTRYPOINT_PATH)
    except (UnicodeError, SyntaxError) as exc:
        raise AtlasGenerationError(
            "EntryPoint cannot be parsed safely for static registry extraction."
        ) from exc

    assignments: dict[str, ast.AST] = {}
    assignment_nodes: dict[str, list[ast.AST]] = {}
    assignment_environments: dict[int, dict[str, ast.AST]] = {}

    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            value_node = statement.value
            target_names = [
                target.id
                for target in statement.targets
                if isinstance(target, ast.Name)
            ]
        elif (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.value is not None
        ):
            value_node = statement.value
            target_names = [statement.target.id]
        else:
            continue

        if not target_names:
            continue

        # Python evaluates an assignment's right-hand side before binding its
        # targets. Preserve that exact preceding environment for static names.
        environment = dict(assignments)
        assignment_environments[id(value_node)] = environment
        for name in dict.fromkeys(target_names):
            assignment_nodes.setdefault(name, []).append(value_node)
            assignments[name] = value_node

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count > MAX_STATIC_AST_NODES:
        unresolved = [
            {
                "entry_key": None,
                "line": None,
                "expression_type": "Module",
                "reason": "STATIC_AST_NODE_BUDGET_EXCEEDED",
            }
            for _ in REGISTRY_NAMES
        ]
        return {
            "source_path": ENTRYPOINT_PATH,
            "source_blob_sha": context.entrypoint_blob_sha,
            "extraction_method": "BOUNDED_AST_STATIC_ANALYSIS_NO_EVAL_NO_EXEC",
            "registries": {
                name: {
                    "status": "UNKNOWN_STATIC_AST_NODE_BUDGET_EXCEEDED",
                    "entries": {},
                    "unresolved_entries": [dict(unresolved[index])],
                    "assignment_count": len(assignment_nodes.get(name, [])),
                    "entries_are_authoritative": False,
                    "entry_provenance": [],
                }
                for index, name in enumerate(REGISTRY_NAMES)
            },
            "unresolved_entries": [
                {"registry": name, **dict(unresolved[index])}
                for index, name in enumerate(REGISTRY_NAMES)
            ],
            "dynamic_expressions_executed": False,
        }

    output: dict[str, Any] = {}
    unresolved_total: list[dict[str, Any]] = []

    for registry_name in REGISTRY_NAMES:
        nodes = assignment_nodes.get(registry_name, [])
        if not nodes:
            missing = {
                "entry_key": None,
                "line": None,
                "expression_type": "Name",
                "reason": "MISSING_REGISTRY_ASSIGNMENT",
            }
            output[registry_name] = {
                "status": "UNKNOWN_MISSING_OR_DUPLICATE_ASSIGNMENT",
                "entries": {},
                "unresolved_entries": [missing],
                "assignment_count": 0,
                "entries_are_authoritative": False,
                "entry_provenance": [],
            }
            unresolved_total.append({"registry": registry_name, **missing})
            continue

        entries: dict[str, Any] = {}
        unresolved: list[dict[str, Any]] = []
        entry_provenance: list[dict[str, Any]] = []
        seen_provenance: set[tuple[str, int]] = set()

        for assignment_index, assignment_node in enumerate(nodes):
            environment = assignment_environments.get(id(assignment_node), {})
            candidate_entries, candidate_unknown = _registry_static_value(
                assignment_node,
                environment,
            )

            accepted_keys: set[str] = set()
            for entry_key, entry_value in candidate_entries.items():
                if entry_key in entries:
                    unresolved.append({
                        "entry_key": entry_key,
                        "line": getattr(assignment_node, "lineno", None),
                        "expression_type": type(assignment_node).__name__,
                        "reason": "DUPLICATE_REGISTRY_KEY_REJECTED",
                    })
                    continue
                entries[entry_key] = entry_value
                accepted_keys.add(entry_key)

            unresolved.extend(candidate_unknown)

            for item in _registry_entry_provenance(
                assignment_node,
                environment,
                registry_name=registry_name,
                source_path=ENTRYPOINT_PATH,
                source_blob_sha=context.entrypoint_blob_sha,
            ):
                root_key = item.get("root_key")
                identity = (
                    str(item.get("entry_key") or ""),
                    int(item.get("line") or 0),
                )
                if root_key in accepted_keys and identity not in seen_provenance:
                    entry_provenance.append(item)
                    seen_provenance.add(identity)

            if len(nodes) > 1 and assignment_index > 0:
                unresolved.append({
                    "entry_key": None,
                    "line": getattr(assignment_node, "lineno", None),
                    "expression_type": type(assignment_node).__name__,
                    "assignment_index": assignment_index + 1,
                    "reason": "MULTIPLE_REGISTRY_ASSIGNMENTS_STATIC_LOWER_BOUND",
                })

        if registry_name == "ACRL_OWNER_ROUTING":
            owner_routes: dict[str, list[str]] = {}

            for route_key, owner_id in list(entries.items()):
                if not isinstance(owner_id, str) or not owner_id.strip():
                    source_line = next(
                        (
                            item["line"]
                            for item in entry_provenance
                            if item.get("entry_key") == route_key
                        ),
                        None,
                    )
                    entries.pop(route_key, None)
                    unresolved.append({
                        "entry_key": route_key,
                        "owner_id": owner_id,
                        "line": source_line,
                        "expression_type": "StaticOwnerRoute",
                        "reason": "INVALID_OWNER_ID_REJECTED",
                    })
                    continue

                owner_routes.setdefault(
                    owner_id.strip().casefold(),
                    [],
                ).append(route_key)

            for owner_identity, route_keys in sorted(owner_routes.items()):
                if len(route_keys) < 2:
                    continue

                owner_value = next(
                    (
                        entries[route_key]
                        for route_key in route_keys
                        if route_key in entries
                    ),
                    owner_identity,
                )

                for route_key in sorted(route_keys):
                    source_line = next(
                        (
                            item["line"]
                            for item in entry_provenance
                            if item.get("entry_key") == route_key
                        ),
                        None,
                    )
                    entries.pop(route_key, None)
                    unresolved.append({
                        "entry_key": route_key,
                        "owner_id": owner_value,
                        "line": source_line,
                        "expression_type": "StaticOwnerRoute",
                        "reason": "DUPLICATE_OWNER_ID_REJECTED",
                    })

        entries = dict(sorted(entries.items()))
        unresolved = sorted(
            unresolved,
            key=lambda item: (
                str(item.get("entry_key") or ""),
                str(item.get("reason") or ""),
                int(item.get("line") or 0),
            ),
        )
        entry_provenance = sorted(
            entry_provenance,
            key=lambda item: (
                str(item.get("entry_key") or ""),
                int(item.get("line") or 0),
            ),
        )

        output[registry_name] = {
            "status": "PARTIAL" if unresolved else "STATIC_ENTRIES_RESOLVED",
            "entries": _redact_registry_secrets(entries),
            "unresolved_entries": unresolved,
            "assignment_count": len(nodes),
            "entries_are_authoritative": len(nodes) == 1 and not unresolved,
            "entry_provenance": entry_provenance,
        }
        unresolved_total.extend(
            {"registry": registry_name, **item}
            for item in unresolved
        )

    return {
        "source_path": ENTRYPOINT_PATH,
        "source_blob_sha": context.entrypoint_blob_sha,
        "extraction_method": "BOUNDED_AST_STATIC_ANALYSIS_NO_EVAL_NO_EXEC",
        "registries": output,
        "unresolved_entries": unresolved_total,
        "dynamic_expressions_executed": False,
    }


def _build_compliance_traceability(
    requirements: Mapping[str, Any] | None,
    evidence_data: Any,
    *,
    expected_source_commit_sha: str | None = None,
    tracked_blob_shas: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build conservative requirement -> implementation -> tests -> CI links.

    Verification requires exact, current Git object identities and exact run
    identities. When this helper is used without a validated source baseline,
    no implementation/test/CI link can be promoted to VERIFIED.
    """
    source_path = requirements.get("source_path") if isinstance(requirements, Mapping) else None
    source_sha = requirements.get("source_blob_sha") if isinstance(requirements, Mapping) else None
    expected_commit = expected_source_commit_sha if isinstance(expected_source_commit_sha, str) else None
    blob_index = dict(tracked_blob_shas or {})
    sha_pattern = re.compile(r"^[0-9a-f]{40}$")
    rows: list[dict[str, Any]] = []

    def valid_run_identity(candidate: Mapping[str, Any]) -> bool:
        run_id = candidate.get("run_id")
        attempt = candidate.get("run_attempt")
        return (
            (isinstance(run_id, (int, str)) and not isinstance(run_id, bool) and str(run_id).isdigit() and int(run_id) > 0)
            and (isinstance(attempt, (int, str)) and not isinstance(attempt, bool) and str(attempt).isdigit() and int(attempt) > 0)
        )

    def proven_links(value: Any, layer: str) -> list[dict[str, Any]]:
        if not isinstance(value, list) or expected_commit is None or not sha_pattern.fullmatch(expected_commit):
            return []
        accepted: list[dict[str, Any]] = []
        for candidate in value:
            if not isinstance(candidate, Mapping) or candidate.get("status") != "VERIFIED":
                continue
            path = candidate.get("path") if layer != "ci" else candidate.get("workflow_path")
            blob_sha = candidate.get("blob_sha") if layer != "ci" else candidate.get("workflow_blob_sha")
            if (
                not isinstance(path, str) or not path
                or not isinstance(blob_sha, str) or not sha_pattern.fullmatch(blob_sha)
                or candidate.get("source_commit_sha") != expected_commit
                or blob_index.get(path) != blob_sha
            ):
                continue
            if layer == "implementation":
                pass
            elif layer == "tests":
                head_sha = candidate.get("head_sha")
                if (
                    not valid_run_identity(candidate)
                    or not isinstance(head_sha, str)
                    or not sha_pattern.fullmatch(head_sha)
                    or head_sha != expected_commit
                ):
                    continue
            elif layer == "ci":
                head_sha = candidate.get("head_sha")
                if (
                    not valid_run_identity(candidate)
                    or not isinstance(head_sha, str)
                    or not sha_pattern.fullmatch(head_sha)
                    or head_sha != expected_commit
                ):
                    continue
            accepted.append(dict(candidate))
        return accepted

    for group in ("business", "technical"):
        values = requirements.get(group, []) if isinstance(requirements, Mapping) else []
        if not isinstance(values, list):
            continue
        for index, source in enumerate(values):
            if not isinstance(source, Mapping):
                continue
            implementation_links = source.get("implementation_links", [])
            test_links = source.get("test_links", [])
            ci_evidence = source.get("ci_evidence", [])
            implementations = proven_links(implementation_links, "implementation")
            tests = proven_links(test_links, "tests")
            ci = proven_links(ci_evidence, "ci")

            implementation_status = "VERIFIED" if implementations else ("UNKNOWN" if not implementation_links else "PARTIAL")
            test_status = "VERIFIED" if tests else ("UNKNOWN" if not test_links else "PARTIAL")
            ci_status = "VERIFIED" if ci else ("UNKNOWN" if not ci_evidence else "PARTIAL")

            architecture_refs = source.get("architecture_refs", [])
            exact_architecture_refs = []
            if isinstance(architecture_refs, list) and isinstance(source_path, str) and sha_pattern.fullmatch(str(source_sha or "")):
                exact_architecture_refs = [
                    dict(item) for item in architecture_refs
                    if isinstance(item, Mapping)
                    and item.get("source_path") == source_path
                    and item.get("source_blob_sha") == source_sha
                    and isinstance(item.get("id"), str)
                    and item.get("id")
                ]
            unresolved_architecture = source.get("unresolved_architecture_ids", [])
            architecture_status = (
                "VERIFIED"
                if exact_architecture_refs and not unresolved_architecture
                else ("PARTIAL" if architecture_refs else "UNKNOWN")
            )
            layer_statuses = (architecture_status, implementation_status, test_status, ci_status)
            all_verified = all(item == "VERIFIED" for item in layer_statuses)
            row_status = "VERIFIED" if all_verified else ("PARTIAL" if any(item in {"VERIFIED", "PARTIAL"} for item in layer_statuses) else "UNKNOWN")
            requirement_id = source.get("requirement_id", source.get("id"))
            rows.append({
                "requirement_id": requirement_id,
                "requirement_text": source.get("requirement_text", source.get("text", source.get("requirement"))),
                "requirement_group": group,
                "source": {
                    "path": source_path,
                    "blob_sha": source_sha,
                    "source_pointer": source.get("source_pointer", f"/requirements/{group}/{index}"),
                },
                "architecture": {"status": architecture_status, "records": exact_architecture_refs},
                "implementation": {"status": implementation_status, "records": implementations},
                "tests": {"status": test_status, "records": tests},
                "ci": {"status": ci_status, "records": ci},
                "status": row_status,
                "verification_policy": "EXACT_CURRENT_SOURCE_BLOB_AND_RUN_IDENTITY_REQUIRED_NO_SEMANTIC_GUESSING",
            })

    status = "VERIFIED" if rows and all(row["status"] == "VERIFIED" for row in rows) else ("UNKNOWN" if not rows or all(row["status"] == "UNKNOWN" for row in rows) else "PARTIAL")
    return {
        "status": status,
        "records": rows,
        "record_count": len(rows),
        "verified_count": sum(row["status"] == "VERIFIED" for row in rows),
        "unknown_count": sum(row["status"] == "UNKNOWN" for row in rows),
        "evidence_adapter_supplied": evidence_data is not None,
        "missing_links_remain_unknown": True,
        "implementation_test_ci_links_invented": False,
    }


def _build_external_dependencies(session_context: Mapping[str, Any] | None, existing_records: Sequence[Mapping[str, Any]] | None) -> dict[str, Any]:
    """Describe external dependencies without asserting live verification."""
    current_task = str((session_context or {}).get("current_subtask", "")) if isinstance(session_context, Mapping) else ""
    supplied = [dict(item) for item in (existing_records or ()) if isinstance(item, Mapping)]
    records: list[dict[str, Any]] = []
    by_id = {str(item.get("dependency_id")): item for item in supplied if item.get("dependency_id")}
    defaults = (
        ("postgresql_target", "PostgreSQL target database", "Existing backend persistence owner", "Authenticated connection and migration/recovery integration tests", True),
        ("redis_shared_state", "Redis shared coordination state", "Existing backend cache/rate-limit owner", "Authenticated Redis integration and concurrency tests", True),
        ("github_reader", "Connected GitHub repository read access", "ChatGPT GitHub connector and repository permissions", "Read exact branch HEAD and file blob through connected GitHub", False),
        ("chatgpt_new_chat_acceptance", "Real ChatGPT new-chat retrieval and behavior", "ChatGPT product runtime and connected GitHub experience", "Fresh chat reads EntryPoint, state and Atlas and completes behavioral acceptance", False),
    )
    for dependency_id, name, owner, method, required in defaults:
        prior = by_id.get(dependency_id, {})
        accepted = bool(
            prior.get("status") == "VERIFIED"
            and isinstance(prior.get("last_verified_at"), str)
            and prior.get("last_verified_at")
            and isinstance(prior.get("evidence_reference"), (str, Mapping))
            and prior.get("evidence_reference")
            and isinstance(prior.get("owner"), str)
            and prior.get("owner")
            and isinstance(prior.get("verification_method"), str)
            and prior.get("verification_method")
            and isinstance(prior.get("freshness_policy"), str)
            and prior.get("freshness_policy")
        )
        records.append({
            "dependency_id": dependency_id,
            "name": name,
            "owner": prior.get("owner", owner),
            "verification_method": prior.get("verification_method", method),
            "last_verified_at": prior.get("last_verified_at") if accepted else None,
            "evidence_reference": prior.get("evidence_reference") if accepted else None,
            "status": "VERIFIED" if accepted else "UNKNOWN",
            "freshness_policy": prior.get("freshness_policy", "Must be revalidated for the applicable task and after relevant configuration or permission changes."),
            "required_for_current_task": bool(required and current_task.startswith("BACKEND-001-B4")),
            "secret_values_stored": False,
            "verification_boundary": "REPOSITORY_SCAN_CANNOT_PROVE_EXTERNAL_LIVE_SERVICE_STATE",
        })
    return {
        "status": "VERIFIED" if records and all(item["status"] == "VERIFIED" for item in records) else "UNKNOWN",
        "records": records,
        "secret_values_stored": False,
        "live_external_state_inferred": False,
    }


def _build_session_pack(
    context: Any,
    session_context: Mapping[str, Any] | None,
    *,
    test_data: Mapping[str, Any] | None,
    ci_data: Mapping[str, Any] | None,
    quality_data: Mapping[str, Any] | None,
    external_dependencies: Mapping[str, Any] | None,
    failure_data: Mapping[str, Any] | None = None,
    freshness_data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Create compact, read-only resume context; never authorizes or mutates."""
    session = dict(session_context or {})
    test_data = dict(test_data or {})
    ci_data = dict(ci_data or {})
    quality_data = dict(quality_data or {})
    selection = test_data.get("selection", {}) if isinstance(test_data.get("selection", {}), Mapping) else {}
    run_evidence = ci_data.get("run_evidence", {}) if isinstance(ci_data.get("run_evidence", {}), Mapping) else {}
    source_identity = {
        "repository": getattr(context, "repository", REPOSITORY_FULL_NAME),
        "branch": getattr(context, "branch", SOURCE_BRANCH),
        "branch_tip_sha": getattr(context, "branch_tip_sha", None),
        "source_commit_sha": getattr(context, "source_commit_sha", None),
        "source_tree_sha": getattr(context, "source_tree_sha", None),
        "state_json_blob_sha": getattr(context, "state_blob_sha", None),
        "entrypoint_blob_sha": getattr(context, "entrypoint_blob_sha", None),
        "source_snapshot_fingerprint": getattr(context, "source_snapshot_fingerprint", None),
        "branch": getattr(context, "branch", SOURCE_BRANCH),
        "branch_tip_sha": getattr(context, "branch_tip_sha", None),
        "source_commit_sha": getattr(context, "source_commit_sha", None),
        "source_tree_sha": getattr(context, "source_tree_sha", None),
        "state_json_blob_sha": getattr(context, "state_blob_sha", None),
        "entrypoint_blob_sha": getattr(context, "entrypoint_blob_sha", None),
        "source_snapshot_fingerprint": getattr(context, "source_snapshot_fingerprint", None),
    }
    task = {
        "current_gate": session.get("current_gate"),
        "current_task": session.get("current_task"),
        "current_subtask": session.get("current_subtask"),
        "current_subtask_status": session.get("current_subtask_status"),
        "execution_status": session.get("execution_status"),
        "acceptance_criteria": list(session.get("acceptance_criteria", [])) if isinstance(session.get("acceptance_criteria"), list) else [],
    }
    dependencies = dict(external_dependencies or {})
    unknown_external = [item.get("dependency_id") for item in dependencies.get("records", []) if isinstance(item, Mapping) and item.get("status") != "VERIFIED"]
    failure_data = dict(failure_data or {})
    session_failures = [
        {
            "run_id": item.get("run_id"),
            "run_attempt": item.get("run_attempt"),
            "head_sha": item.get("head_sha"),
            "conclusion": item.get("conclusion"),
            "diagnosis_status": item.get("diagnosis_status", "UNKNOWN"),
        }
        for item in failure_data.get("records", [])
        if isinstance(item, Mapping)
    ] if isinstance(failure_data.get("records", []), list) else []
    freshness_data = dict(freshness_data or {})
    stale_evidence = [
        {"kind": "SOURCE", **dict(item)}
        for item in freshness_data.get("source_records", [])
        if isinstance(item, Mapping) and item.get("status") != "CURRENT"
    ] if isinstance(freshness_data.get("source_records", []), list) else []
    ci_freshness_records = freshness_data.get("ci_run_records", [])
    if isinstance(ci_freshness_records, list):
        stale_evidence.extend(
            {"kind": "CI_RUN", **dict(item)}
            for item in ci_freshness_records
            if isinstance(item, Mapping) and item.get("status") != "CURRENT"
        )
    files_to_read = [
        "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py",
        STATE_PATH,
        ATLAS_RELATIVE_PATH,
    ]
    for reference in (session.get("technical_master"), session.get("technical_master_reference"), session.get("task_work_plan"), session.get("task_work_plan_candidate")):
        if isinstance(reference, Mapping) and isinstance(reference.get("path"), str) and reference["path"] not in files_to_read:
            files_to_read.append(reference["path"])
    return {
        "status": "AVAILABLE" if task["current_gate"] and task["current_task"] and task["current_subtask"] else "PARTIAL_MISSING_TASK_IDENTITY",
        "source_identity": source_identity,
        "task": task,
        "master_reference": session.get("technical_master", session.get("technical_master_reference")),
        "task_work_plan": session.get("task_work_plan", session.get("task_work_plan_candidate")),
        "completed_subtasks": list(session.get("completed_subtasks", [])) if isinstance(session.get("completed_subtasks"), list) else [],
        "remaining_subtasks": list(session.get("remaining_subtasks", [])) if isinstance(session.get("remaining_subtasks"), list) else [],
        "last_tests": {
            "status": selection.get("status", "UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED"),
            "selected_test_paths": list(selection.get("selected_test_paths", [])) if isinstance(selection.get("selected_test_paths", []), list) else [],
            "execution_proven": False,
        },
        "last_ci": {
            "status": run_evidence.get("status", "PARTIAL_OR_UNKNOWN"),
            "observations": list(run_evidence.get("observations", [])) if isinstance(run_evidence.get("observations", []), list) else [],
        },
        "failures": session_failures,
        "stale_evidence": stale_evidence,
        "files_to_read": files_to_read,
        "required_tests": {
            "status": selection.get("status", "UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED"),
            "selected_test_paths": list(selection.get("selected_test_paths", [])) if isinstance(selection.get("selected_test_paths", []), list) else [],
        },
        "next_permitted_action": "Continue only the current state.json subtask after required owner, plan, source and test evidence is inspected; Atlas does not authorize execution.",
        "missing_external_verification": unknown_external,
        "quality_profile": {
            "static_policy_status": quality_data.get("status", "UNKNOWN"),
            "external_chatgpt_behavior_acceptance_status": "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN",
        },
        "resume_mode": "PARTIAL_RESUME",
        "authority": {
            "task_transition_authority": False,
            "execution_authority": False,
            "approval_authority": False,
            "evidence_authority": False,
        },
        "state_mutated": False,
        "external_reader_acceptance": "UNKNOWN_NOT_SUPPLIED",
    }


def _build_failure_memory(ci_data: Mapping[str, Any] | None) -> dict[str, Any]:
    ci = dict(ci_data or {})
    run_evidence = ci.get("run_evidence", {}) if isinstance(ci.get("run_evidence", {}), Mapping) else {}
    observations = run_evidence.get("observations", [])
    rows = []
    if isinstance(observations, list):
        for item in observations:
            if not isinstance(item, Mapping):
                continue
            conclusion = str(item.get("conclusion", "UNKNOWN")).upper()
            if conclusion in {"FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"}:
                rows.append({
                    "run_id": item.get("run_id"),
                    "run_attempt": item.get("run_attempt"),
                    "head_sha": item.get("head_sha"),
                    "workflow_path": item.get("workflow_path"),
                    "conclusion": conclusion,
                    "failure_fingerprint": item.get("failure_fingerprint"),
                    "diagnosis_status": "UNKNOWN_LOGS_AND_ROOT_CAUSE_EVIDENCE_NOT_SUPPLIED",
                    "fix_claimed": False,
                })
    return {
        "status": "UNKNOWN" if not rows else "PARTIAL",
        "records": rows,
        "same_failure_reuse_requires_exact_run_attempt_head_and_failure_fingerprint": True,
        "diagnosis_invented": False,
    }


def _build_verified_knowledge(
    requirements: Mapping[str, Any] | None,
    compliance: Mapping[str, Any],
) -> dict[str, Any]:
    rows = [
        row for row in compliance.get("records", [])
        if isinstance(row, Mapping) and row.get("status") == "VERIFIED"
    ]
    return {
        "status": "VERIFIED" if rows else "UNKNOWN",
        "verified_requirement_ids": [row.get("requirement_id") for row in rows],
        "verified_requirement_count": len(rows),
        "unverified_requirement_count": max(0, len(compliance.get("records", [])) - len(rows)),
        "only_exact_source_code_test_and_ci_chains_are_verified": True,
    }


def _build_evidence_freshness(
    context: AtlasContext,
    module_results: Sequence[ModuleResult],
    ci_data: Mapping[str, Any],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for module in module_results:
        for source in module.sources:
            rows.append({
                "path": source.path,
                "blob_sha": source.blob_sha,
                "source_commit_sha": source.source_commit_sha,
                "owner_module": module.module,
                "status": "CURRENT" if source.source_commit_sha == context.source_commit_sha else "STALE",
            })
    run_records = ci_data.get("run_evidence", {}).get("observations", []) if isinstance(ci_data.get("run_evidence", {}), Mapping) else []
    run_freshness = []
    for item in run_records if isinstance(run_records, list) else []:
        if isinstance(item, Mapping):
            run_freshness.append({
                "run_id": item.get("run_id"),
                "run_attempt": item.get("run_attempt"),
                "head_sha": item.get("head_sha"),
                "status": "CURRENT" if item.get("head_sha") == context.source_commit_sha else "STALE_OR_DIFFERENT_SOURCE_SHA",
            })
    return {
        "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
        "source_records": rows,
        "ci_run_records": run_freshness,
        "external_facts_status": "UNKNOWN_REQUIRES_LIVE_EXTERNAL_VERIFICATION",
        "freshness_is_exact_identity_based": True,
    }


def _build_change_history(context: AtlasContext, previous_baseline: Mapping[str, Any] | None) -> dict[str, Any]:
    if not previous_baseline or previous_baseline.get("source_commit_sha") == context.source_commit_sha:
        return {
            "status": "UNKNOWN_NO_DISTINCT_PREVIOUS_SOURCE_BASELINE",
            "previous_source_commit_sha": previous_baseline.get("source_commit_sha") if previous_baseline else None,
            "current_source_commit_sha": context.source_commit_sha,
            "changed_paths": [],
        }
    previous = previous_baseline.get("source_commit_sha")
    if not isinstance(previous, str) or len(previous) != 40:
        return {"status": "UNKNOWN_INVALID_PREVIOUS_SOURCE_IDENTITY", "changed_paths": []}
    try:
        output = subprocess.run(
            ["git", "diff-tree", "--no-commit-id", "--name-status", "-r", previous, context.source_commit_sha],
            cwd=context.repository_root, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, check=False, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"status": "UNKNOWN_GIT_DIFF_UNAVAILABLE", "changed_paths": []}
    if output.returncode != 0:
        return {"status": "UNKNOWN_GIT_DIFF_UNAVAILABLE", "changed_paths": []}
    changes = []
    for line in output.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2:
            changes.append({"change_type": fields[0], "paths": fields[1:]})
    return {
        "status": "CURRENT_EXACT_GIT_DIFF",
        "previous_source_commit_sha": previous,
        "current_source_commit_sha": context.source_commit_sha,
        "changed_paths": changes,
        "change_count": len(changes),
    }


def _previous_atlas(context: AtlasContext) -> dict[str, Any] | None:
    """Read the prior generated output from the current branch tip, if present.

    The source snapshot intentionally excludes the publisher-only Atlas commit,
    so this lookup must use the branch tip rather than the source-tree inventory.
    """
    try:
        blob_sha = _git_text(
            context.repository_root,
            "rev-parse",
            f"{context.branch_tip_sha}:{ATLAS_RELATIVE_PATH}",
        )
        raw = _read_exact_blob(context, ATLAS_RELATIVE_PATH, blob_sha, MAX_OUTPUT_BYTES)
        payload = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(payload, dict) or payload.get("repository") != REPOSITORY_FULL_NAME:
            return None
        if payload.get("atlas_schema_version") != ATLAS_SCHEMA_VERSION:
            return None
        if payload.get("integrity", {}).get("sha256") != atlas_fingerprint(payload):
            return None
        return payload
    except Exception:
        return None


def _previous_atlas_run_observations(
    context: AtlasContext,
    previous: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Reuse an already-read prior Atlas instead of fetching it a second time."""
    if previous is None:
        previous = _previous_atlas(context)
    if not previous:
        return []
    baseline = previous.get("source_baseline", {})
    if not isinstance(baseline, Mapping) or baseline.get("source_commit_sha") != context.source_commit_sha:
        return []
    ci = previous.get("ci_evidence", {})
    observations = ci.get("run_evidence", {}).get("observations", []) if isinstance(ci, Mapping) else []
    if not observations:
        for module in previous.get("modules", []):
            if isinstance(module, Mapping) and module.get("module") == "ci_intelligence":
                records = module.get("records", [])
                if records and isinstance(records[0], Mapping):
                    observations = records[0].get("run_evidence", {}).get("observations", [])
                break
    return [dict(item) for item in observations if isinstance(item, Mapping)] if isinstance(observations, list) else []


def _merge_run_observations(old: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[int, int, str], dict[str, Any]] = {}
    for item in (*old, *new):
        try:
            key = (int(item["run_id"]), int(item["run_attempt"]), str(item["head_sha"]))
        except (KeyError, TypeError, ValueError):
            continue
        merged[key] = dict(item)
    return [merged[key] for key in sorted(merged)]


def _build_module_results(
    context: AtlasContext,
    repository_result: ModuleResult,
    run_observations: Sequence[Mapping[str, Any]],
) -> list[ModuleResult]:
    results: list[ModuleResult] = [repository_result]
    ownership = build_ownership_intelligence(context)
    results.append(ownership)
    architecture = build_architecture_intelligence(context, ownership_result=ownership)
    results.append(architecture)
    dependency = build_dependency_intelligence(context)
    results.append(dependency)
    contracts = build_contract_intelligence(context)
    results.append(contracts)
    tests = build_test_intelligence(context)
    results.append(tests)
    ci = build_ci_intelligence(context, run_observations=run_observations)
    results.append(ci)
    research = build_research_intelligence(context)
    results.append(research)
    impact = build_change_impact_intelligence(context)
    results.append(impact)
    architecture_data = _module_data(architecture)
    requirement_data = architecture_data.get("requirements", {})
    requirement_records: list[Mapping[str, Any]] = []
    if isinstance(requirement_data, Mapping):
        for group in ("business", "technical"):
            values = requirement_data.get(group, [])
            if isinstance(values, list):
                requirement_records.extend(row for row in values if isinstance(row, Mapping))
    evidence = build_evidence_intelligence(context, requirements=requirement_records)
    results.append(evidence)
    continuity = build_continuity_intelligence(context)
    results.append(continuity)
    delivery = build_delivery_verification(context)
    results.append(delivery)
    quality = build_quality_intelligence(context)
    results.append(quality)
    return results


def _verify_live_remote_tip(context: AtlasContext) -> None:
    remote = _git_text(context.repository_root, "ls-remote", "origin", f"refs/heads/{SOURCE_BRANCH}")
    matches = [line.split()[0] for line in remote.splitlines() if line.split()]
    if len(matches) != 1 or matches[0] != context.branch_tip_sha:
        raise AtlasGenerationError("Live reos-development tip changed or cannot be uniquely resolved; refusing stale generation.")


def build_atlas_from_context(
    context: AtlasContext,
    repository_result: ModuleResult | None = None,
    *,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Build all Atlas sections from one immutable, validated T16 snapshot."""
    context.validate()
    entries = _entry_map(context)
    if repository_result is None:
        repository_result = make_module_result(
            "repository_intelligence", ModuleStatus.CURRENT,
            records=context.tracked_entries,
            findings=("Reused the caller-supplied immutable Git/T16 repository context.",),
            input_payload={"source_commit_sha": context.source_commit_sha, "source_tree_sha": context.source_tree_sha},
            metrics={"tracked_entry_count": len(context.tracked_entries)},
        )
    if repository_result.module != "repository_intelligence":
        raise AtlasGenerationError("The repository module input must belong to the existing T16 repository owner.")
    repository_result.validate()

    previous = _previous_atlas(context)
    previous_runs = _previous_atlas_run_observations(context, previous)
    merged_runs = _merge_run_observations(previous_runs, run_observations)
    results = _build_module_results(context, repository_result, merged_runs)
    inventory, indexes = _public_inventory(context, repository_result)
    required_paths = {STATE_PATH, ENTRYPOINT_PATH, PLAN_PATH, GENERATION_PLAN_PATH, SCHEMA_PATH, GENERATOR_PATH}
    missing = sorted(required_paths - set(entries))
    if missing:
        raise AtlasGenerationError("Required source-bound Atlas files are missing: " + ", ".join(missing))

    plan_entry = entries[PLAN_PATH]
    generation_entry = entries[GENERATION_PLAN_PATH]
    schema_entry = entries[SCHEMA_PATH]
    generator_entry = entries[GENERATOR_PATH]

    ownership_result = _module_by_name(results, "ownership_intelligence")
    architecture_result = _module_by_name(results, "architecture_intelligence")
    dependency_result = _module_by_name(results, "dependency_intelligence")
    test_result = _module_by_name(results, "test_intelligence")
    ci_result = _module_by_name(results, "ci_intelligence")
    research_result = _module_by_name(results, "research_intelligence")
    impact_result = _module_by_name(results, "change_impact_intelligence")
    evidence_result = _module_by_name(results, "evidence_intelligence")
    continuity_result = _module_by_name(results, "continuity_intelligence")
    delivery_result = _module_by_name(results, "delivery_verification")
    quality_result = _module_by_name(results, "quality_intelligence")

    ownership = _module_data(ownership_result)
    architecture = _module_data(architecture_result)
    dependency = _module_data(dependency_result)
    tests = _module_data(test_result)
    ci = _module_data(ci_result)
    research = _module_data(research_result)
    impact = _module_data(impact_result)
    evidence = _module_data(evidence_result)
    delivery = _module_data(delivery_result)
    quality = _module_data(quality_result)

    execution_context = architecture.get("execution_context", {})
    if not isinstance(execution_context, Mapping):
        execution_context = {}
    external_dependencies = _build_external_dependencies(execution_context, ())
    failure_memory = _build_failure_memory(ci)
    evidence_freshness = _build_evidence_freshness(context, results, ci)
    session_quality = dict(quality)
    session_quality["status"] = _status_text(quality_result.status) if quality_result else "UNKNOWN"
    session_pack = _build_session_pack(
        context, execution_context,
        test_data=tests,
        ci_data=ci,
        quality_data=session_quality,
        external_dependencies=external_dependencies,
        failure_data=failure_memory,
        freshness_data=evidence_freshness,
    )
    requirements = architecture.get("requirements", {})
    if not isinstance(requirements, Mapping):
        requirements = {}
    compliance = _build_compliance_traceability(
        requirements, evidence,
        expected_source_commit_sha=context.source_commit_sha,
        tracked_blob_shas={path: str(item.get("object_sha", "")) for path, item in entries.items()},
    )
    verified_knowledge = _build_verified_knowledge(requirements, compliance)
    change_history = _build_change_history(context, previous.get("source_baseline") if previous else None)
    registries = _extract_entrypoint_registries(context)
    ownership_status = _status_text(ownership_result.status) if ownership_result else "UNKNOWN"
    registry_statuses = [
        item.get("status")
        for item in registries.get("registries", {}).values()
        if isinstance(item, Mapping)
    ]
    if (
        registries.get("unresolved_entries")
        or any(status != "STATIC_ENTRIES_RESOLVED" for status in registry_statuses)
    ) and ownership_status == "CURRENT":
        ownership_status = "PARTIAL"

    dependency_graph = dependency.get("dependency_graph", {})
    static_imports = dependency_graph.get("resolved_static_import_edges", []) if isinstance(dependency_graph, Mapping) else []
    architecture_index = dict(architecture.get("architecture", {})) if isinstance(architecture.get("architecture", {}), Mapping) else {}
    architecture_index.update({
        "ownership_reconciliation": ownership,
        "documentation_references": architecture.get("documentation_references", {}),
        "quality_policy_owner": ENTRYPOINT_PATH,
    })
    reverse: dict[str, list[str]] = []
    for edge in static_imports if isinstance(static_imports, list) else []:
        if isinstance(edge, Mapping):
            source, target = edge.get("source_path"), edge.get("target_path")
            if isinstance(source, str) and isinstance(target, str):
                reverse.setdefault(target, []).append(source)
    reverse_edges = [
        {"target_path": target, "imported_by": sorted(set(paths), key=str.casefold)}
        for target, paths in sorted(reverse.items(), key=lambda pair: pair[0].casefold())
    ]

    module_dicts = [item.to_dict() for item in results]
    module_statuses = {item.module: item.status.value for item in results}
    test_inventory = tests.get("inventory", {})
    test_selection = tests.get("selection", {})
    workflow_inventory = ci.get("workflow_inventory", {})
    run_evidence = ci.get("run_evidence", {})
    change_impact = impact
    contract_data = _module_data(_module_by_name(results, "contract_intelligence"))

    # This source commit is the exact source snapshot after the existing
    # publisher-only commit exclusion performed by T16's repository owner.
    atlas: dict[str, Any] = {
        "atlas_schema_version": ATLAS_SCHEMA_VERSION,
        "status": (
            AtlasStatus.PARTIAL.value
            if _overall_status(results) == AtlasStatus.CURRENT.value
            else _overall_status(results)
        ),
        "repository": REPOSITORY_FULL_NAME,
        "source_baseline": {
            "repository": REPOSITORY_FULL_NAME,
            "source_branch": SOURCE_BRANCH,
            "source_commit_sha": context.source_commit_sha,
            "source_tree_sha": context.source_tree_sha,
            "state_json_path": STATE_PATH,
            "state_json_blob_sha": context.state_blob_sha,
            "entrypoint_path": ENTRYPOINT_PATH,
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "atlas_schema_path": SCHEMA_PATH,
            "atlas_schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_path": PLAN_PATH,
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_path": GENERATION_PLAN_PATH,
            "generation_plan_blob_sha": generation_entry.get("object_sha"),
            "publication_branch": SOURCE_BRANCH,
            "reference_path": ATLAS_RELATIVE_PATH,
        },
        "authority_model": {
            "atlas_role": "DERIVED_TECHNICAL_REFERENCE_ONLY",
            "execution_authority": False,
            "task_state_authority": False,
            "approval_authority": False,
            "evidence_authority": False,
            "state_json_is_sole_task_status_authority": True,
            "github_is_canonical_code_and_history_source": True,
            "acrl_is_continuity_and_recovery_boundary_only": True,
        },
        "session_pack": session_pack,
        "coverage": {
            "tracked_entry_count": len(context.tracked_entries),
            "inventory_entry_count": len(inventory),
            "inventory_complete": True,
            "t16_classified_entry_count": len(context.t16_metadata),
            "t16_coverage_is_not_used_as_git_inventory_coverage": True,
            "semantic_coverage": "PARTIAL_BY_DESIGN",
            "runtime_relationships_proven": False,
            "all_repository_code_semantics_proven": False,
        },
        "inventory": {
            "source": "git ls-tree -r -z --full-tree " + context.source_commit_sha,
            "entries": inventory,
            "indexes": indexes,
        },
        "ownership": {
            "status": ownership_status,
            "registry_extraction": registries,
            "existing_acrl_owner_reconciliation": ownership,
            "owner_registry_created": False,
        },
        "architecture": architecture_index,
        "requirements": requirements,
        "symbols": {
            "status": dependency.get("symbol_intelligence", {}).get("status", "UNKNOWN") if isinstance(dependency.get("symbol_intelligence", {}), Mapping) else "UNKNOWN",
            "records": dependency.get("symbol_intelligence", {}).get("symbols", []) if isinstance(dependency.get("symbol_intelligence", {}), Mapping) else [],
            "owner": "EXISTING_T16_SYMBOL_INTELLIGENCE",
            "duplicate_symbol_extractor_created": False,
        },
        "relationships": {
            "static_imports": static_imports,
            "reverse_static_imports": reverse_edges,
            "contract_relationships": contract_data,
            "test_to_source_links_are_static_only": True,
            "runtime_relationships_proven": False,
        },
        "dependency_impact": {
            "impact_analysis": change_impact,
            "status": change_impact.get("status", "UNKNOWN") if isinstance(change_impact, Mapping) else "UNKNOWN",
            "t17_engine_invoked_by_atlas": False,
        },
        "workflow_graph": {
            "status": _status_text(ci_result.status) if ci_result else "UNKNOWN",
            "workflows": workflow_inventory,
            "publisher_and_state_writer_hints": ci.get("publisher_and_state_writer_hints", {}),
            "workflow_relationships_are_static_hints_only": True,
        },
        "test_map": {
            "status": _status_text(test_result.status) if test_result else "UNKNOWN",
            "inventory": test_inventory,
            "selection": test_selection,
            "test_execution_proven_by_generation": False,
        },
        "compliance_traceability": compliance,
        "engineering_quality": {
            "status": _status_text(quality_result.status) if quality_result else "UNKNOWN",
            "policy_owner": ENTRYPOINT_PATH,
            "policy_record": {
                "required_behavior_coverage": quality.get("required_behavior_coverage", {}),
                "behavior_acceptance": quality.get("behavior_acceptance", {}),
                "policy_owner": quality.get("policy_owner", {}),
            },
            "external_chatgpt_behavior_acceptance_status": "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN",
        },
        "verified_knowledge": verified_knowledge,
        "research_memory": {
            "status": _status_text(research_result.status) if research_result else "UNKNOWN",
            "cache": research.get("cache", {}) if isinstance(research, Mapping) else {},
            "topics": research.get("topics", []) if isinstance(research, Mapping) else [],
            "owner_availability": research.get("existing_research_owners", []) if isinstance(research, Mapping) else [],
            "research_cache_owner_reused": True,
            "new_research_database_created": False,
        },
        "ci_evidence": {
            "status": _status_text(ci_result.status) if ci_result else "UNKNOWN",
            "run_evidence": run_evidence,
            "validated_run_identity_fields": ["run_id", "run_attempt", "head_sha"],
        },
        "failure_memory": failure_memory,
        "delivery_verification": {
            "status": _status_text(delivery_result.status) if delivery_result else "UNKNOWN",
            "records": delivery,
            "saved_file_readback_assumed": False,
        },
        "evidence_freshness": evidence_freshness,
        "external_dependencies": external_dependencies,
        "change_history": change_history,
        "modules": module_dicts,
        "provenance": {
            "generator_version": ATLAS_SCHEMA_VERSION,
            "generator_path": GENERATOR_PATH,
            "generator_blob_sha": generator_entry.get("object_sha"),
            "schema_path": SCHEMA_PATH,
            "schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_blob_sha": generation_entry.get("object_sha"),
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16": {
                "status": "AVAILABLE",
                "fingerprint": getattr(context.t16_snapshot, "fingerprint", None),
                "metadata_count": len(context.t16_metadata),
                "single_repository_snapshot_reused": True,
            },
            "module_statuses": module_statuses,
            "module_errors": {item.module: list(item.errors) for item in results if item.errors},
            "previous_ci_run_history_reused": bool(previous_runs),
            "no_full_repository_source_copied": True,
            "sensitive_path_names_redacted": True,
            "secret_values_copied": False,
            "repository_state_mutated": False,
        },
        "known_limitations": [
            "Git inventory completeness applies only to the exact tracked source commit; it is not semantic completeness.",
            "The generated Atlas file is excluded from its own source inventory and is explicitly recorded in inventory indexes.",
            "Sensitive path names are redacted; raw secret values are never read or copied into the Atlas.",
            "Static import and workflow edges do not prove runtime calls or workflow execution.",
            "T16 test metadata unavailable in a fixture remains UNKNOWN; another test scanner is not substituted.",
            "T17 change impact remains UNKNOWN without its exact existing report or validated baseline input.",
            "Research cache reuse requires explicit valid cache input; Atlas does not create a cache or research database.",
            "T23 requires exact request, references, registry and store inputs; Atlas does not create an evidence store.",
            "T07, T14 and T24 actual continuity outcomes remain UNKNOWN without validated owner result objects.",
            "Saved-file delivery requires exact connected-GitHub readback content and blob SHA.",
            "Static quality-policy presence does not prove real ChatGPT behavior or new-chat retrieval.",
            "The Atlas never changes state.json, advances a gate, approves architecture, or authorizes execution.",
        ],
        "integrity_validation": {
            "module": "integrity_validation", "status": "UNKNOWN", "records": [],
            "findings": [], "sources": [], "input_fingerprint": "0" * 64,
            "output_fingerprint": "0" * 64, "errors": [], "metrics": {},
        },
        "integrity": {"algorithm": "sha256", "sha256": "0" * 64},
    }

    integrity_result = build_integrity_validation(context, atlas)
    atlas["integrity_validation"] = integrity_result.to_dict()
    if integrity_result.status is ModuleStatus.FAILED:
        atlas["status"] = AtlasStatus.INVALID.value
    atlas["integrity"]["sha256"] = atlas_fingerprint(atlas)
    encoded = json.dumps(atlas, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_OUTPUT_BYTES:
        raise AtlasGenerationError("The Atlas exceeds the 100 MB output limit.")
    return atlas


def build_atlas(
    repository_root: Path | str,
    *,
    require_live_tip: bool = True,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    context, repository_result = build_repository_context(
        repository_root, expected_branch=SOURCE_BRANCH,
    )
    if require_live_tip:
        _verify_live_remote_tip(context)
    atlas = build_atlas_from_context(
        context, repository_result, run_observations=run_observations,
    )
    if require_live_tip:
        _verify_live_remote_tip(context)
    return atlas


def write_json_atomic(path: Path, payload: Mapping[str, Any], *, repository_root: Path) -> None:
    output_path = Path(path).expanduser().resolve()
    root = Path(repository_root).expanduser().resolve()
    try:
        output_path.relative_to(root)
    except ValueError:
        pass
    else:
        raise AtlasGenerationError("Atlas output must be outside the repository checkout.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.", suffix=".tmp", dir=output_path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, output_path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-branch", default=SOURCE_BRANCH)
    parser.add_argument("--require-live-tip", action="store_true")
    parser.add_argument("--upstream-run-id", type=int)
    parser.add_argument("--upstream-run-attempt", type=int)
    parser.add_argument("--upstream-head-sha")
    parser.add_argument("--upstream-workflow-name")
    parser.add_argument("--upstream-event")
    parser.add_argument("--upstream-conclusion")
    args = parser.parse_args(argv)
    if args.expected_branch != SOURCE_BRANCH:
        parser.error("Only canonical reos-development generation is allowed.")
    observations: list[dict[str, Any]] = []
    required = (
        args.upstream_run_id, args.upstream_run_attempt,
        args.upstream_head_sha, args.upstream_workflow_name,
        args.upstream_conclusion,
    )
    if any(value is not None for value in required):
        if not all(value is not None for value in required):
            parser.error("Upstream evidence requires run ID, attempt, head SHA, workflow name and conclusion together.")
        observations.append({
            "run_id": args.upstream_run_id,
            "run_attempt": args.upstream_run_attempt,
            "head_sha": args.upstream_head_sha,
            "workflow_name": args.upstream_workflow_name,
            "event": args.upstream_event,
            "conclusion": args.upstream_conclusion,
        })
    atlas = build_atlas(args.repo_root, require_live_tip=args.require_live_tip, run_observations=observations)
    write_json_atomic(args.output, atlas, repository_root=args.repo_root)
    print(json.dumps({
        "status": atlas["status"],
        "source_commit_sha": atlas["source_baseline"]["source_commit_sha"],
        "source_tree_sha": atlas["source_baseline"]["source_tree_sha"],
        "tracked_entry_count": atlas["coverage"]["tracked_entry_count"],
        "inventory_complete": atlas["coverage"]["inventory_complete"],
        "module_statuses": atlas["provenance"]["module_statuses"],
        "integrity_sha256": atlas["integrity"]["sha256"],
        "output": str(args.output.resolve()),
    }, indent=2))
    return 0 if atlas["status"] in {AtlasStatus.CURRENT.value, AtlasStatus.PARTIAL.value} else 2


# Preserve the existing package import contract without adding or changing a
# third file. Tests and existing callers import these helpers from the package
# root; publishing them here keeps the compatibility boundary in one owner.
def _publish_package_helpers() -> None:
    package = sys.modules.get(__package__ or "")
    if package is None:
        return
    for name in (
        "_build_compliance_traceability",
        "_build_external_dependencies",
        "_build_session_pack",
    ):
        setattr(package, name, globals()[name])


_publish_package_helpers()


if __name__ == "__main__":
    raise SystemExit(main())
