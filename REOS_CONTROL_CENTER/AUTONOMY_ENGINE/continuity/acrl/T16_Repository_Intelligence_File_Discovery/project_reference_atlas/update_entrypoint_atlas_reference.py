#!/usr/bin/env python3
"""Losslessly integrate the HOMIO Atlas and quality contract into EntryPoint.

The updater never executes project code, accesses the network, changes Git
references, or mutates state.json. It generates a complete replacement file
for review and saved-file readback.
"""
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

ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
ATLAS_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
GENERATOR_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "project_reference_atlas/project_reference_atlas.py"
)
WORKFLOW_PATH = ".github/workflows/homio-project-reference-atlas.yml"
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

LEGACY_READ_ORDER_INSERTION = (
    "Before broad source reads, retrieve the exact Atlas from the "
    "reos-project-reference branch when available; validate repository, "
    "source branch, source HEAD, source tree SHA, state.json blob SHA and "
    "EntryPoint blob SHA against live reos-development. Treat any mismatch "
    "as stale and use the existing T14/T16 targeted or full-audit boundary."
)

LEGACY_WORKFLOW_INSERTION = (
    "Validate the derived project reference Atlas against live repository "
    "identity and source SHAs before using it; use it only as a technical "
    "navigation/index aid, never as task state, authorization or evidence."
)

REQUIRED_QUALITY_BEHAVIORS = (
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

QUALITY_CONTRACT = {
    name: True for name in REQUIRED_QUALITY_BEHAVIORS
}

MANAGED_BLOCK = r'''# BEGIN HOMIO PROJECT REFERENCE ATLAS (managed)
# Derived technical navigation only. Live GitHub source and state.json remain authoritative.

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
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _validate_base(source: str) -> ast.Module:
    try:
        tree = ast.parse(source, filename=ENTRYPOINT_PATH)
    except SyntaxError as exc:
        raise ValueError(
            f"EntryPoint source has invalid Python syntax: {exc}"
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
            "EntryPoint is missing required existing owners: "
            + ", ".join(missing)
        )

    for name in (
        "DOCUMENT_REGISTRY",
        "SOURCE_OF_TRUTH",
        "ACRL_OWNER_ROUTING",
    ):
        if not isinstance(bindings[name], ast.Dict):
            raise ValueError(
                f"EntryPoint {name} must remain a literal dictionary."
            )

    for name in ("NEW_SESSION_READ_ORDER", "NEW_SESSION_WORKFLOW"):
        if not isinstance(bindings[name], (ast.Tuple, ast.List)):
            raise ValueError(
                f"EntryPoint {name} must remain a tuple/list."
            )

    required_functions = {
        "repository_paths",
        "startup_instructions",
    }
    missing_functions = sorted(required_functions - _functions(tree))
    if missing_functions:
        raise ValueError(
            "EntryPoint is missing required public functions: "
            + ", ".join(missing_functions)
        )

    return tree


def _remove_managed_block(source: str) -> str:
    begin_count = source.count(BEGIN)
    end_count = source.count(END)

    if begin_count != end_count or begin_count > 1:
        raise ValueError(
            "Managed Atlas block is incomplete or duplicated."
        )

    if begin_count == 0:
        return source

    start = source.index(BEGIN)
    end = source.index(END, start) + len(END)

    if end <= start:
        raise ValueError("Managed Atlas block markers are out of order.")

    return source[:start] + source[end:]


def _remove_instruction_entries(
    source: str,
    instructions: set[str],
) -> str:
    tree = ast.parse(source, filename=ENTRYPOINT_PATH)
    remove_lines: set[int] = set()

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value in instructions
        ):
            remove_lines.add(node.lineno)

    if not remove_lines:
        return source

    lines = source.splitlines(keepends=True)
    return "".join(
        line
        for index, line in enumerate(lines, start=1)
        if index not in remove_lines
    )


def _tuple_marker_line(
    tree: ast.Module,
    variable: str,
    marker: str,
) -> int:
    node = _bindings(tree).get(variable)

    if not isinstance(node, (ast.Tuple, ast.List)):
        raise ValueError(f"Cannot locate the {variable} tuple.")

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
            f"Expected exactly one {marker!r} item in {variable}; "
            f"found {len(matches)}."
        )

    return matches[0].lineno


def _insert_tuple_instruction(
    source: str,
    variable: str,
    marker: str,
    instruction: str,
) -> str:
    tree = ast.parse(source, filename=ENTRYPOINT_PATH)
    lines = source.splitlines(keepends=True)

    line_number = _tuple_marker_line(tree, variable, marker)
    target_line = lines[line_number - 1]
    indent = target_line[:len(target_line) - len(target_line.lstrip())]
    newline = "\r\n" if target_line.endswith("\r\n") else "\n"

    lines.insert(
        line_number - 1,
        f"{indent}{instruction!r},{newline}",
    )
    return "".join(lines)


def _insert_managed_block(source: str) -> str:
    if source.count(CLI_MARKER) > 1:
        raise ValueError("EntryPoint contains duplicate CLI section markers.")

    block = MANAGED_BLOCK.rstrip() + "\n\n"
    if CLI_MARKER not in source:
        return source.rstrip() + "\n\n" + block

    marker_position = source.index(CLI_MARKER)
    line_start = source.rfind("\n", 0, marker_position) + 1

    return (
        source[:line_start]
        + block
        + source[line_start:]
    )


def _validate_managed(source: str) -> None:
    if source.count(BEGIN) != 1 or source.count(END) != 1:
        raise ValueError("Expected exactly one complete managed Atlas block.")

    if source.index(BEGIN) >= source.index(END):
        raise ValueError("Managed Atlas markers are in the wrong order.")

    if CLI_MARKER in source and source.index(BEGIN) > source.index(CLI_MARKER):
        raise ValueError("Managed Atlas integration must precede the CLI block.")

    tree = ast.parse(source, filename=ENTRYPOINT_PATH)
    bindings = _bindings(tree)

    required_bindings = (
        "PROJECT_REFERENCE_ATLAS_REFERENCE",
        "PROJECT_REFERENCE_ATLAS_RULES",
        "PROACTIVE_ENGINEERING_QUALITY_CONTRACT",
    )
    for name in required_bindings:
        if name not in bindings:
            raise ValueError(f"Managed block is missing {name}.")

    quality_node = bindings["PROACTIVE_ENGINEERING_QUALITY_CONTRACT"]
    try:
        quality = ast.literal_eval(quality_node)
    except (ValueError, TypeError, SyntaxError) as exc:
        raise ValueError(
            "Quality contract must remain a literal dictionary."
        ) from exc

    if not isinstance(quality, dict):
        raise ValueError("Quality contract must be a dictionary.")

    missing = [
        name for name in REQUIRED_QUALITY_BEHAVIORS
        if quality.get(name) is not True
    ]
    if missing:
        raise ValueError(
            "Quality contract is incomplete: " + ", ".join(missing)
        )

    for name in (
        "project_reference_atlas_rules",
        "project_reference_atlas_generation",
        "startup_instructions",
        "repository_paths",
    ):
        if name not in _functions(tree):
            raise ValueError(
                f"EntryPoint integration is missing function {name}."
            )

    read_order = _bindings(tree)["NEW_SESSION_READ_ORDER"]
    workflow = _bindings(tree)["NEW_SESSION_WORKFLOW"]

    if not any(
        isinstance(item, ast.Constant)
        and item.value == READ_ORDER_INSERTION
        for item in read_order.elts
    ):
        raise ValueError("Atlas read-order instruction is missing.")

    if not any(
        isinstance(item, ast.Constant)
        and item.value == WORKFLOW_INSERTION
        for item in workflow.elts
    ):
        raise ValueError("Atlas startup-workflow instruction is missing.")


def update_entrypoint(source: str) -> str:
    """Return a complete, lossless and idempotent EntryPoint replacement."""
    if not isinstance(source, str) or not source.strip():
        raise ValueError("EntryPoint source must be a non-empty string.")

    cleaned = _remove_managed_block(source)
    cleaned = _remove_instruction_entries(
        cleaned,
        {
            READ_ORDER_INSERTION,
            WORKFLOW_INSERTION,
            LEGACY_READ_ORDER_INSERTION,
            LEGACY_WORKFLOW_INSERTION,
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

    try:
        compile(updated, ENTRYPOINT_PATH, "exec")
    except SyntaxError as exc:
        raise ValueError(
            f"Generated EntryPoint is invalid Python: {exc}"
        ) from exc

    _validate_managed(updated)

    second_pass = _remove_managed_block(updated)
    second_pass = _remove_instruction_entries(
        second_pass,
        {READ_ORDER_INSERTION, WORKFLOW_INSERTION},
    )
    _validate_base(second_pass)

    return updated


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )

    try:
        with os.fdopen(
            fd, "w", encoding="utf-8", newline="\n"
        ) as handle:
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
            "--output must differ from --source; source EntryPoint is never overwritten."
        )

    original = source_path.read_text(encoding="utf-8-sig")
    replacement = update_entrypoint(original)

    compile(replacement, str(source_path), "exec")
    _write_atomic(output_path, replacement)

    second_generation = update_entrypoint(replacement)

    print(json.dumps({
        "status": "GENERATED_COMPLETE_ENTRYPOINT_REPLACEMENT",
        "source_path": str(source_path),
        "output_path": str(output_path),
        "source_sha256": hashlib.sha256(
            original.encode("utf-8")
        ).hexdigest(),
        "replacement_sha256": hashlib.sha256(
            replacement.encode("utf-8")
        ).hexdigest(),
        "source_lines": len(original.splitlines()),
        "replacement_lines": len(replacement.splitlines()),
        "atlas_publication_branch": SOURCE_BRANCH,
        "quality_contract_key_count": len(REQUIRED_QUALITY_BEHAVIORS),
        "managed_block_before_cli": (
            CLI_MARKER not in replacement
            or replacement.index(BEGIN) < replacement.index(CLI_MARKER)
        ),
        "idempotent": second_generation == replacement,
    }, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
