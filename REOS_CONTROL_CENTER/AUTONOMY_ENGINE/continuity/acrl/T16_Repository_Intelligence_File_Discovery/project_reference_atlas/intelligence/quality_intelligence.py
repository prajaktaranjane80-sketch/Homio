
"""Quality-contract evidence adapter owned by the stable AI EntryPoint.

This module validates the shape and static exposure of the single policy
owner. It does not create a second policy registry and never claims that
static presence proves actual ChatGPT behavior.
"""
from __future__ import annotations

import ast
from typing import Any

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)

CONTRACT_NAME = "PROACTIVE_ENGINEERING_QUALITY_CONTRACT"

REQUIRED_BEHAVIORS = (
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


def _constant_assignments(
    tree: ast.Module,
) -> list[ast.expr]:
    values: list[ast.expr] = []

    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [
                target.id
                for target in node.targets
                if isinstance(target, ast.Name)
            ]

            if CONTRACT_NAME in names:
                values.append(node.value)

        elif isinstance(node, ast.AnnAssign) and isinstance(
            node.target,
            ast.Name,
        ):
            if node.target.id == CONTRACT_NAME and node.value is not None:
                values.append(node.value)

    return values


def _extract_contract(
    tree: ast.Module,
) -> Any | None:
    assignments = _constant_assignments(tree)

    if len(assignments) != 1:
        return None

    try:
        result = ast.literal_eval(assignments[0])
    except (
        ValueError,
        TypeError,
        SyntaxError,
        MemoryError,
        RecursionError,
    ):
        return None

    return result if isinstance(result, dict) else None


def _node_references_contract(
    node: ast.AST | None,
) -> bool:
    if node is None:
        return False

    return any(
        isinstance(child, ast.Name)
        and child.id == CONTRACT_NAME
        for child in ast.walk(node)
    )


def _startup_exposes_contract(
    tree: ast.Module,
) -> bool:
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "startup_instructions"
    ]

    if len(functions) != 1:
        return False

    function = functions[0]

    return any(
        isinstance(node, ast.Return)
        and _node_references_contract(node.value)
        for node in ast.walk(function)
    )


def build_quality_intelligence(
    context: AtlasContext,
) -> ModuleResult:
    parse_error: str | None = None

    try:
        tree = ast.parse(
            context.entrypoint_source,
            filename="AI_AGENT_ENTRYPOINT.py",
        )
    except (SyntaxError, RecursionError) as exc:
        tree = None
        parse_error = type(exc).__name__

    contract = (
        _extract_contract(tree)
        if tree is not None
        else None
    )

    present = isinstance(contract, dict)

    present_true = [
        name
        for name in REQUIRED_BEHAVIORS
        if present and contract.get(name) is True
    ]

    missing = [
        name
        for name in REQUIRED_BEHAVIORS
        if name not in present_true
    ]

    invalid_values = [
        name
        for name in REQUIRED_BEHAVIORS
        if (
            present
            and name in contract
            and contract.get(name) is not True
        )
    ]

    startup_exposes = (
        _startup_exposes_contract(tree)
        if tree is not None
        else False
    )

    data = {
        "policy_owner": {
            "path": "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py",
            "constant": CONTRACT_NAME,
            "blob_sha": context.entrypoint_blob_sha,
            "single_policy_owner_required": True,
            "constant_assignment_count": (
                len(_constant_assignments(tree))
                if tree is not None
                else 0
            ),
            "contract_present": present,
            "contract_keys": sorted(contract) if present else [],
            "startup_instructions_exposure_validated": startup_exposes,
            "parse_error": parse_error,
        },
        "required_behavior_coverage": {
            "required": list(REQUIRED_BEHAVIORS),
            "present_and_true": present_true,
            "missing_or_not_true": missing,
            "invalid_values": invalid_values,
            "coverage_complete": (
                not missing
                and present
                and startup_exposes
            ),
        },
        "behavior_acceptance": {
            "generic_reply_prevention": (
                "NOT_PROVEN_BY_STATIC_REPOSITORY_SCAN"
            ),
            "no_repeat_work": (
                "REQUIRES_REAL_CHATGPT_BEHAVIOR_ACCEPTANCE"
            ),
            "implementation_intent_routing": (
                "REQUIRES_REAL_CHATGPT_BEHAVIOR_ACCEPTANCE"
            ),
            "new_chat_resume": (
                "REQUIRES_EXTERNAL_CHATGPT_GITHUB_ACCEPTANCE"
            ),
            "required_regression_suite": [
                "test_entrypoint_exposes_proactive_engineering_quality_contract",
                "test_startup_contract_includes_no_generic_work_default",
                "test_explicit_implementation_request_selects_implementation_mode",
                "test_approved_plan_is_not_replanned_without_new_evidence",
                "test_same_file_sha_and_valid_evidence_prevent_redundant_full_read",
                "test_same_ci_run_and_attempt_are_not_reinvestigated",
                "test_unapproved_yellow_point_remains_proposal_only",
            ],
            "static_policy_contract_status": (
                "COMPLETE"
                if present and not missing and startup_exposes
                else "PARTIAL"
            ),
            "external_chatgpt_behavior_acceptance_status": (
                "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN"
            ),
            "static_contract_is_not
