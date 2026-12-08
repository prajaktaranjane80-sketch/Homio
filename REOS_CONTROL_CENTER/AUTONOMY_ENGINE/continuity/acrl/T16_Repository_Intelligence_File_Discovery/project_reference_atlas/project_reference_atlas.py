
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


def _redact_registry_secrets(
    value: Any,
    key: str | None = None,
    *,
    structural_field_names: bool = False,
) -> Any:
    """Redact credentials without mistaking typed ACRL route names for secrets.

    ACRL_OWNER_ROUTING is a structural mapping from route identifiers to owner
    identifiers. Route names such as context_token_and_work_budget contain
    security vocabulary but are not secret-bearing field names. The caller
    enables this exception only for that registry. Secret-shaped values are
    still redacted regardless of registry context.
    """
    if key is not None and not structural_field_names:
        lowered = key.casefold().replace("-", "_")
        if any(
            token in lowered
            for token in (
                "secret",
                "password",
                "credential",
                "api_key",
                "token",
                "private_key",
            )
        ):
            return "[REDACTED]"
    if isinstance(value, Mapping):
        return {
            str(child_key): _redact_registry_secrets(
                child,
                str(child_key),
                structural_field_names=structural_field_names,
            )
            for child_key, child in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _redact_registry_secrets(
                child,
                structural_field_names=structural_field_names,
            )
            for child in value
        ]
    if isinstance(value, str):
        stripped = value.strip()
        lowered_value = stripped.casefold()
        if (
            stripped.startswith(
                (
                    "ghp_",
                    "github_pat_",
                    "gho_",
                    "ghu_",
                    "ghs_",
                    "ghr_",
                    "xoxb-",
                    "xoxp-",
                    "sk-",
                    "AIza",
                )
            )
            or "-----begin" in lowered_value and "private key-----" in lowered_value
            or re.search(r"://[^/@:]+:[^/@]+@", stripped) is not None
            or (stripped.startswith("eyJ") and stripped.count(".") == 2)
        ):
            return "[REDACTED]"
    return value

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


def _redact_registry_secrets(
    value: Any,
    key: str | None = None,
    *,
    structural_field_names: bool = False,
) -> Any:
    """Redact credentials without mistaking typed ACRL route names for secrets.

    ACRL_OWNER_ROUTING is a structural mapping from route identifiers to owner
    identifiers. Route names such as context_token_and_work_budget contain
    security vocabulary but are not secret-bearing field names. The caller
    enables this exception only for that registry. Secret-shaped values are
    still redacted regardless of registry context.
    """
    if key is not None and not structural_field_names:
        lowered = key.casefold().replace("-", "_")
        if any(
            token in lowered
            for token in (
                "secret",
                "password",
                "credential",
                "api_key",
                "token",
                "private_key",
            )
        ):
            return "[REDACTED]"
    if isinstance(value, Mapping):
        return {
            str(child_key): _redact_registry_secrets(
                child,
                str(child_key),
                structural_field_names=structural_field_names,
            )
            for child_key, child in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _redact_registry_secrets(
                child,
                structural_field_names=structural_field_names,
            )
            for child in value
        ]
    if isinstance(value, str):
        stripped = value.strip()
        lowered_value = stripped.casefold()
        if (
            stripped.startswith(
                (
                    "ghp_",
                    "github_pat_",
                    "gho_",
                    "ghu_",
                    "ghs_",
                    "ghr_",
                    "xoxb-",
                    "xoxp-",
                    "sk-",
                    "AIza",
                )
            )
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
