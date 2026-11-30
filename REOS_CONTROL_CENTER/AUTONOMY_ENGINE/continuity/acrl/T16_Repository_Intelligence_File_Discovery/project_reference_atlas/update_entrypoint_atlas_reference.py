#!/usr/bin/env python3
"""Losslessly integrate Atlas navigation and quality policy into EntryPoint."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

BEGIN = "# BEGIN HOMIO PROJECT REFERENCE ATLAS (managed)"
END = "# END HOMIO PROJECT REFERENCE ATLAS (managed)"
CLI_MARKER = "# 24. CLI"
SOURCE_BRANCH = "reos-development"

READ_ORDER_INSERTION = (
    "Before broad source reads, retrieve the generated HOMIO Project "
    "Reference Atlas from canonical reos-development using the connected "
    "GitHub reader. Validate repository identity, source branch, semantic "
    "source commit SHA, source tree SHA, state.json blob SHA, EntryPoint "
    "blob SHA and Atlas integrity before relying on it. If any check fails, "
    "treat it as stale and use the existing T14/T16 targeted discovery path."
)

WORKFLOW_INSERTION = (
    "Use the Atlas as a derived technical navigation index only. Follow its "
    "source SHA and module status records; UNKNOWN, PARTIAL, STALE, FAILED "
    "or UNAVAILABLE evidence must never be promoted to VERIFIED. state.json "
    "and live GitHub remain authoritative for task status, approvals and "
    "current source."
)

LEGACY_INSERTIONS = {
    (
        "Before broad source reads, retrieve the exact Atlas from the "
        "reos-project-reference branch when available; validate repository, "
        "source branch, source HEAD, source tree SHA, state.json blob SHA and "
        "EntryPoint blob SHA against live reos-development. Treat any mismatch "
        "as stale and use the existing T14/T16 targeted or full-audit boundary."
    ),
    (
        "Validate the derived project reference Atlas against live repository "
        "identity and source SHAs before using it; use it only as a technical "
        "navigation/index aid, never as task state, authorization or evidence."
    ),
}

QUALITY_KEYS = (
    "intent_routing",
    "approved_reference_fidelity",
    "architecture_change_requires_approval",
    "root_cause_debugging_and_tdd",
    "approved_plan_execution_without_replanning",
    "no_repeated_research_or_full_reads_without_invalidation",
    "same_sha_evidence_reuse",
    "relevant_independent_reads_batched",
    "complete_file_delivery_and_saved_readback",
    "risk_based_verification_without_skipping_required_security_tests",
    "exact_ci_run_attempt_head_binding",
    "no_generic_or_placeholder_production_delivery",
    "no_false_completion_claims",
    "no_duplicate_engine_or_owner",
    "yellow_point_requires_approval",
    "chat_memory_is_non_authoritative",
    "task_state_is_live_authority",
    "external_acceptance_not_substituted_by_ci",
    "chat_to_project_knowledge_capture",
)

ROUTE_KEYS = (
    "project_reference_atlas",
    "project_reference_atlas_resume_and_freshness",
    "project_reference_atlas_change_impact",
    "project_reference_atlas_test_selection",
    "project_reference_atlas_evidence_resolution",
    "project_reference_atlas_new_chat_bootstrap",
)

MANAGED_BLOCK = r'''# BEGIN HOMIO PROJECT REFERENCE ATLAS (managed)
# Derived technical navigation only. Live GitHub and state.json remain authoritative.

PROJECT_REFERENCE_ATLAS_REFERENCE: dict[str, str] = {
    "repository": "prajaktaranjane80-sketch/Homio",
    "source_branch": "reos-development",
    "publication_branch": "reos-development",
    "path": "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json",
    "schema_path": "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json",
    "generator_path": "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T16_Repository_Intelligence_File_Discovery/project_reference_atlas/project_reference_atlas.py",
    "workflow_path": ".github/workflows/homio-project-reference-atlas.yml",
    "authority": "DERIVED_TECHNICAL_REFERENCE_ONLY",
}

PROJECT_REFERENCE_ATLAS_RULES: tuple[str, ...] = (
    "Atlas is a derived technical index, never task state, approval, authorization, or evidence.",
    "Use only the canonical reos-development publication.",
    "Validate repository identity, semantic source commit SHA, source tree SHA, state.json SHA and EntryPoint SHA.",
    "Reject stale or invalid Atlas data and fall back to existing T14/T16 discovery owners.",
    "Use exact file blob SHAs to avoid redundant reads; re-read only when source identity or required evidence changed.",
    "Reuse existing owners T07, T14, T16, T17, T19, T20, T21, T23, T24 and T30.",
    "Do not create duplicate repository scanners, dependency engines, research caches, evidence registries, test engines or orchestration owners.",
    "Keep partial semantic discovery distinct from complete Git-tracked inventory.",
    "Do not copy repository source, secret values, credentials or environment values into the Atlas.",
    "Atlas and updater do not mutate state.json or advance any Control Center gate.",
    "UNKNOWN, PARTIAL, STALE, FAILED and UNAVAILABLE are never equivalent to VERIFIED.",
)


PROACTIVE_ENGINEERING_QUALITY_CONTRACT: dict[str, bool] = {
    "intent_routing": True,
    "approved_reference_fidelity": True,
    "architecture_change_requires_approval": True,
    "root_cause_debugging_and_tdd": True,
    "approved_plan_execution_without_replanning": True,
    "no_repeated_research_or_full_reads_without_invalidation": True,
    "same_sha_evidence_reuse": True,
    "relevant_independent_reads_batched": True,
    "complete_file_delivery_and_saved_readback": True,
    "risk_based_verification_without_skipping_required_security_tests": True,
    "exact_ci_run_attempt_head_binding": True,
    "no_generic_or_placeholder_production_delivery": True,
    "no_false_completion_claims": True,
    "no_duplicate_engine_or_owner": True,
    "yellow_point_requires_approval": True,
    "chat_memory_is_non_authoritative": True,
    "task_state_is_live_authority": True,
    "external_acceptance_not_substituted_by_ci": True,
    "chat_to_project_knowledge_capture": True,
}


def project_reference_atlas_rules() -> list[str]:
    return list(PROJECT_REFERENCE_ATLAS_RULES)


def project_reference_atlas_generation() -> dict[str, Any]:
    return {
        "generator_owner": "acrl_t16",
        "repository_context_owner": "acrl_t14",
        "change_impact_owner": "acrl_t17",
        "test_selection_owner": "acrl_t19",
        "evidence_resolution_owner": "acrl_t23",
        "continuity_owner": "acrl_t07_and_acrl_t24",
        "source_branch": "reos-development",
        "publication_branch": "reos-development",
        "atlas_path": PROJECT_REFERENCE_ATLAS_REFERENCE["path"],
        "schema_path": PROJECT_REFERENCE_ATLAS_REFERENCE["schema_path"],
        "workflow_path": PROJECT_REFERENCE_ATLAS_REFERENCE["workflow_path"],
        "generation_mode": "SOURCE_SHA_BOUND_DETERMINISTIC_GENERATION",
        "entrypoint_update_mode": "COMPLETE_REPLACEMENT_WITH_READBACK",
        "writes_to_state_json": False,
        "grants_execution_authority": False,
    }


if "project_reference_atlas" in DOCUMENT_REGISTRY:
    raise ValueError("DOCUMENT_REGISTRY already contains project_reference_atlas")

DOCUMENT_REGISTRY["project_reference_atlas"] = {
    "path": PROJECT_REFERENCE_ATLAS_REFERENCE["path"],
    "role": "Generated source-commit-bound technical navigation index.",
    "authority": "DERIVED_TECHNICAL_REFERENCE_ONLY",
}

if "project_reference_atlas" in SOURCE_OF_TRUTH:
    raise ValueError("SOURCE_OF_TRUTH already contains project_reference_atlas")

SOURCE_OF_TRUTH["project_reference_atlas"] = (
    "Derived technical reference only; state.json and live GitHub remain authoritative."
)

for _atlas_route in (
    "project_reference_atlas",
    "project_reference_atlas_resume_and_freshness",
    "project_reference_atlas_change_impact",
    "project_reference_atlas_test_selection",
    "project_reference_atlas_evidence_resolution",
    "project_reference_atlas_new_chat_bootstrap",
):
    if _atlas_route in ACRL_OWNER_ROUTING:
        raise ValueError(
            "ACRL_OWNER_ROUTING already contains Atlas route: "
            + _atlas_route
        )

ACRL_OWNER_ROUTING["project_reference_atlas"] = "acrl_t16"
ACRL_OWNER_ROUTING["project_reference_atlas_resume_and_freshness"] = "acrl_t14"
ACRL_OWNER_ROUTING["project_reference_atlas_change_impact"] = "acrl_t17"
ACRL_OWNER_ROUTING["project_reference_atlas_test_selection"] = "acrl_t19"
ACRL_OWNER_ROUTING["project_reference_atlas_evidence_resolution"] = "acrl_t23"
ACRL_OWNER_ROUTING["project_reference_atlas_new_chat_bootstrap"] = "acrl_t07"

_PROJECT_REFERENCE_ATLAS_BASE_REPOSITORY_PATHS = repository_paths


def repository_paths() -> dict[str, str]:
    paths = dict(_PROJECT_REFERENCE_ATLAS_BASE_REPOSITORY_PATHS())
    paths["project_reference_atlas"] = PROJECT_REFERENCE_ATLAS_REFERENCE["path"]
    paths["project_reference_atlas_schema"] = PROJECT_REFERENCE_ATLAS_REFERENCE["schema_path"]
    paths["project_reference_atlas_generator"] = PROJECT_REFERENCE_ATLAS_REFERENCE["generator_path"]
    paths["project_reference_atlas_workflow"] = PROJECT_REFERENCE_ATLAS_REFERENCE["workflow_path"]
    return paths


_PROJECT_REFERENCE_ATLAS_BASE_STARTUP_INSTRUCTIONS = startup_instructions


def startup_instructions() -> dict[str, Any]:
    instructions = dict(_PROJECT_REFERENCE_ATLAS_BASE_STARTUP_INSTRUCTIONS())
    return {
        **instructions,
        "project_reference_atlas": dict(PROJECT_REFERENCE_ATLAS_REFERENCE),
        "project_reference_atlas_rules": list(PROJECT_REFERENCE_ATLAS_RULES),
        "project_reference_atlas_generation": project_reference_atlas_generation(),
        "proactive_engineering_quality_contract": dict(
            PROACTIVE_ENGINEERING_QUALITY_CONTRACT
        ),
    }
# END HOMIO PROJECT REFERENCE ATLAS (managed)
'''


def _bindings(tree: ast.Module) -> dict[str, ast.AST | None]:
    result: dict[str, ast.AST | None] = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            result[node.target.id] = node.value
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = node.value
    return result


def _functions(tree: ast.Module) -> set[str]:
    return {
        node.name for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _literal_string_keys(tree: ast.Module, name: str) -> list[str]:
    node = _bindings(tree).get(name)
    if not isinstance(node, ast.Dict):
        raise ValueError(f"EntryPoint {name} must remain a literal dictionary.")

    keys: list[str] = []
    for key_node in node.keys:
        try:
            value = ast.literal_eval(key_node)
        except (ValueError, TypeError, SyntaxError) as exc:
            raise ValueError(
                f"EntryPoint {name} contains a non-literal key."
            ) from exc

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"EntryPoint {name} contains an invalid key."
            )
        keys.append(value)

    duplicates = sorted({
        key for key in keys if keys.count(key) > 1
    })
    if duplicates:
        raise ValueError(
            f"EntryPoint {name} contains duplicate keys: "
            + ", ".join(duplicates)
        )

    return keys


def _validate_base(source: str) -> ast.Module:
    try:
        tree = ast.parse(source, filename="AI_AGENT_ENTRYPOINT.py")
    except SyntaxError as exc:
        raise ValueError(
            f"Existing EntryPoint has invalid Python syntax: {exc}"
        ) from exc

    bindings = _bindings(tree)
    required_bindings = {
        "DOCUMENT_REGISTRY",
        "SOURCE_OF_TRUTH",
        "ACRL_OWNER_ROUTING",
        "NEW_SESSION_READ_ORDER",
        "NEW_SESSION_WORKFLOW",
    }
    missing = sorted(required_bindings - set(bindings))

    if missing:
        raise ValueError(
            "EntryPoint is missing existing owners: " + ", ".join(missing)
        )

    for name in (
        "NEW_SESSION_READ_ORDER",
        "NEW_SESSION_WORKFLOW",
    ):
        if not isinstance(bindings[name], (ast.Tuple, ast.List)):
            raise ValueError(f"EntryPoint {name} must remain a tuple/list.")

    registry_keys = _literal_string_keys(tree, "DOCUMENT_REGISTRY")
    truth_keys = _literal_string_keys(tree, "SOURCE_OF_TRUTH")
    route_keys = _literal_string_keys(tree, "ACRL_OWNER_ROUTING")

    if "project_reference_atlas" in registry_keys:
        raise ValueError(
            "DOCUMENT_REGISTRY already contains project_reference_atlas."
        )
    if "project_reference_atlas" in truth_keys:
        raise ValueError(
            "SOURCE_OF_TRUTH already contains project_reference_atlas."
        )

    duplicate_routes = sorted(set(route_keys) & set(ROUTE_KEYS))
    if duplicate_routes:
        raise ValueError(
            "ACRL_OWNER_ROUTING already contains Atlas routes: "
            + ", ".join(duplicate_routes)
        )

    missing_functions = sorted(
        {"repository_paths", "startup_instructions"} - _functions(tree)
    )
    if missing_functions:
        raise ValueError(
            "EntryPoint is missing public functions: "
            + ", ".join(missing_functions)
        )

    return tree


def _remove_managed_block(source: str) -> str:
    starts = source.count(BEGIN)
    ends = source.count(END)
    if starts != ends or starts > 1:
        raise ValueError(
            "Managed Atlas block is incomplete or duplicated."
        )
    if starts == 0:
        return source

    start = source.index(BEGIN)
    end = source.index(END, start) + len(END)
    if end <= start:
        raise ValueError("Managed Atlas markers are out of order.")

    # _insert_managed_block appends exactly two LF characters after END.
    # Remove that owned separator with the block. Otherwise the separator
    # moves in front of the next insertion point and grows on every run.
    if source.startswith("\r\n\r\n", end):
        end += 4
    elif source.startswith("\n\n", end):
        end += 2
    elif source.startswith("\r\n", end):
        end += 2
    elif source.startswith("\n", end):
        end += 1

    return source[:start] + source[end:]


def _remove_instruction_entries(
    source: str,
    instructions: set[str],
) -> str:
    tree = ast.parse(source, filename="AI_AGENT_ENTRYPOINT.py")
    remove_lines = {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value in instructions
    }

    if not remove_lines:
        return source

    lines = source.splitlines(keepends=True)
    return "".join(
        line for index, line in enumerate(lines, start=1)
        if index not in remove_lines
    )


def _tuple_marker_line(
    tree: ast.Module,
    variable: str,
    marker: str,
) -> int:
    node = _bindings(tree).get(variable)
    if not isinstance(node, (ast.Tuple, ast.List)):
        raise ValueError(f"Cannot locate {variable} tuple.")

    matches = [
        item for item in node.elts
        if (
            isinstance(item, ast.Constant)
            and isinstance(item.value, str)
            and marker in item.value
        )
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one {marker!r} item in {variable}; found {len(matches)}."
        )
    return matches[0].lineno


def _insert_tuple_instruction(
    source: str,
    variable: str,
    marker: str,
    instruction: str,
) -> str:
    tree = ast.parse(source, filename="AI_AGENT_ENTRYPOINT.py")
    lines = source.splitlines(keepends=True)
    line_number = _tuple_marker_line(tree, variable, marker)
    target = lines[line_number - 1]
    indent = target[:len(target) - len(target.lstrip())]
    newline = "\r\n" if target.endswith("\r\n") else "\n"

    lines.insert(line_number - 1, f"{indent}{instruction!r},{newline}")
    return "".join(lines)


def _insert_managed_block(source: str) -> str:
    count = source.count(CLI_MARKER)
    if count > 1:
        raise ValueError("EntryPoint has duplicate CLI section markers.")

    block = MANAGED_BLOCK.rstrip() + "\n\n"
    if count == 0:
        return source.rstrip() + "\n\n" + block

    marker = source.index(CLI_MARKER)
    line_start = source.rfind("\n", 0, marker) + 1
    return source[:line_start] + block + source[line_start:]


def _validate_managed(source: str) -> None:
    if source.count(BEGIN) != 1 or source.count(END) != 1:
        raise ValueError("Expected exactly one complete managed Atlas block.")

    if source.index(BEGIN) >= source.index(END):
        raise ValueError("Managed block markers are out of order.")

    if CLI_MARKER in source and source.index(BEGIN) > source.index(CLI_MARKER):
        raise ValueError("Managed block must precede the CLI section.")

    tree = ast.parse(source, filename="AI_AGENT_ENTRYPOINT.py")
    bindings = _bindings(tree)

    required = (
        "PROJECT_REFERENCE_ATLAS_REFERENCE",
        "PROJECT_REFERENCE_ATLAS_RULES",
        "PROACTIVE_ENGINEERING_QUALITY_CONTRACT",
    )
    missing = [name for name in required if name not in bindings]
    if missing:
        raise ValueError(
            "Managed block is missing: " + ", ".join(missing)
        )

    try:
        quality = ast.literal_eval(
            bindings["PROACTIVE_ENGINEERING_QUALITY_CONTRACT"]
        )
    except (ValueError, TypeError, SyntaxError) as exc:
        raise ValueError(
            "Quality contract must be a literal dictionary."
        ) from exc

    if not isinstance(quality, dict):
        raise ValueError("Quality contract must be a dictionary.")

    missing_quality = [
        name for name in QUALITY_KEYS
        if quality.get(name) is not True
    ]
    if missing_quality:
        raise ValueError(
            "Quality contract is incomplete: "
            + ", ".join(missing_quality)
        )

    required_functions = {
        "project_reference_atlas_rules",
        "project_reference_atlas_generation",
        "repository_paths",
        "startup_instructions",
    }
    missing_functions = sorted(required_functions - _functions(tree))
    if missing_functions:
        raise ValueError(
            "Managed EntryPoint functions are missing: "
            + ", ".join(missing_functions)
        )

    if READ_ORDER_INSERTION not in source:
        raise ValueError("Atlas read-order instruction is missing.")
    if WORKFLOW_INSERTION not in source:
        raise ValueError("Atlas workflow instruction is missing.")

    if "reos-project-reference" in source:
        raise ValueError("Legacy secondary publication branch remains in EntryPoint.")

    # Python resolves a module-level function name to its final definition.
    # The first startup_instructions definition is the preserved original
    # owner. The last one is the Atlas wrapper that exposes the extra contract.
    startup_definitions = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "startup_instructions"
    ]
    if not startup_definitions:
        raise ValueError(
            "EntryPoint startup_instructions function is missing."
        )

    effective_startup = startup_definitions[-1]

    managed_start_line = (
        source.count("\n", 0, source.index(BEGIN)) + 1
    )
    managed_end_line = (
        source.count("\n", 0, source.index(END)) + 1
    )

    if not (
        managed_start_line
        < effective_startup.lineno
        < managed_end_line
    ):
        raise ValueError(
            "The effective startup_instructions definition must be "
            "the wrapper inside the managed Atlas block."
        )

    startup_references = {
        child.id for child in ast.walk(effective_startup)
        if isinstance(child, ast.Name)
    }

    if "PROACTIVE_ENGINEERING_QUALITY_CONTRACT" not in startup_references:
        raise ValueError(
            "Effective startup_instructions does not expose the quality contract."
        )
    if "PROJECT_REFERENCE_ATLAS_REFERENCE" not in startup_references:
        raise ValueError(
            "Effective startup_instructions does not expose the Atlas reference."
        )

    startup_string_values = {
        child.value for child in ast.walk(effective_startup)
        if isinstance(child, ast.Constant)
        and isinstance(child.value, str)
    }
    if "proactive_engineering_quality_contract" not in startup_string_values:
        raise ValueError(
            "startup_instructions quality contract output key is missing."
        )
    if "project_reference_atlas" not in startup_string_values:
        raise ValueError(
            "startup_instructions Atlas output key is missing."
        )


def update_entrypoint(source: str) -> str:
    """Generate a complete, lossless and idempotent EntryPoint replacement."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("EntryPoint source must be a non-empty string.")

    cleaned = _remove_managed_block(source)
    cleaned = _remove_instruction_entries(
        cleaned,
        {
            READ_ORDER_INSERTION,
            WORKFLOW_INSERTION,
            *LEGACY_INSERTIONS,
        },
    )
    _validate_base(cleaned)

    updated = _insert_tuple_instruction(
        cleaned,
        "NEW_SESSION_READ_ORDER",
        "9. Read the selected workstream's master reference",
        READ_ORDER_INSERTION,
    )
    updated = _insert_tuple_instruction(
        updated,
        "NEW_SESSION_WORKFLOW",
        "11. Read approved architecture",
        WORKFLOW_INSERTION,
    )
    updated = _insert_managed_block(updated)

    compile(updated, "AI_AGENT_ENTRYPOINT.py", "exec")
    _validate_managed(updated)
    return updated


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    source_path = args.source.resolve()
    output_path = args.output.resolve()

    if source_path == output_path:
        parser.error(
            "Output must differ from source; original EntryPoint is never overwritten."
        )

    original = source_path.read_text(encoding="utf-8-sig")
    replacement = update_entrypoint(original)
    second = update_entrypoint(replacement)

    if second != replacement:
        raise SystemExit("EntryPoint updater is not idempotent.")

    _write_atomic(output_path, replacement)

    print(json.dumps({
        "status": "GENERATED_COMPLETE_ENTRYPOINT_REPLACEMENT",
        "source_path": str(source_path),
        "output_path": str(output_path),
        "source_sha256": hashlib.sha256(original.encode("utf-8")).hexdigest(),
        "replacement_sha256": hashlib.sha256(
            replacement.encode("utf-8")
        ).hexdigest(),
        "quality_contract_key_count": len(QUALITY_KEYS),
        "idempotent": True,
        "original_source_overwritten": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
