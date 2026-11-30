"""Static evidence adapter for the single quality-policy owner in EntryPoint.

Static source presence is not proof of ChatGPT behavior. External acceptance
remains UNKNOWN until a real connected-GitHub/new-chat acceptance run exists.
"""
from __future__ import annotations

import ast
import hashlib
import subprocess
from typing import Any

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
)

ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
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


def _read_entrypoint(context: AtlasContext) -> str:
    result = subprocess.run(
        ["git", "cat-file", "blob", context.entrypoint_blob_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )

    if result.returncode != 0:
        raise ValueError("Unable to read the exact EntryPoint Git blob")

    raw = result.stdout
    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual != context.entrypoint_blob_sha:
        raise ValueError("EntryPoint blob SHA mismatch")

    if len(raw) > 20_000_000:
        raise ValueError("EntryPoint exceeds the 20 MB static-analysis limit")

    return raw.decode("utf-8-sig")


def _assignments(tree: ast.Module) -> list[ast.expr]:
    values: list[ast.expr] = []

    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = {
                target.id
                for target in node.targets
                if isinstance(target, ast.Name)
            }
            if CONTRACT_NAME in names:
                values.append(node.value)

        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == CONTRACT_NAME
            and node.value is not None
        ):
            values.append(node.value)

    return values


def _literal_contract(tree: ast.Module) -> dict[str, Any] | None:
    values = _assignments(tree)

    if len(values) != 1:
        return None

    try:
        result = ast.literal_eval(values[0])
    except (
        ValueError,
        TypeError,
        SyntaxError,
        MemoryError,
        RecursionError,
    ):
        return None

    return result if isinstance(result, dict) else None


def _startup_exposes_contract(tree: ast.Module) -> bool:
    matches = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "startup_instructions"
    ]

    if len(matches) != 1:
        return False

    return any(
        isinstance(node, ast.Return)
        and node.value is not None
        and any(
            isinstance(child, ast.Name)
            and child.id == CONTRACT_NAME
            for child in ast.walk(node.value)
        )
        for node in ast.walk(matches[0])
    )


def build_quality_intelligence(context: AtlasContext) -> ModuleResult:
    source = _read_entrypoint(context)
    tree = ast.parse(source, filename=ENTRYPOINT_PATH)

    assignments = _assignments(tree)
    contract = _literal_contract(tree)
    contract_present = contract is not None

    present_true = [
        name
        for name in REQUIRED_BEHAVIORS
        if contract_present and contract.get(name) is True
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
            contract_present
            and name in contract
            and contract.get(name) is not True
        )
    ]

    startup_exposes = _startup_exposes_contract(tree)
    static_complete = (
        contract_present
        and len(assignments) == 1
        and not missing
        and startup_exposes
    )

    data = {
        "policy_owner": {
            "path": ENTRYPOINT_PATH,
            "constant": CONTRACT_NAME,
            "blob_sha": context.entrypoint_blob_sha,
            "single_policy_owner_required": True,
            "constant_assignment_count": len(assignments),
            "contract_present": contract_present,
            "contract_keys": sorted(contract) if contract_present else [],
            "startup_instructions_exposure_validated": startup_exposes,
        },
        "required_behavior_coverage": {
            "required": list(REQUIRED_BEHAVIORS),
            "present_and_true": present_true,
            "missing_or_not_true": missing,
            "invalid_values": invalid_values,
            "coverage_complete": static_complete,
        },
        "behavior_acceptance": {
            "generic_reply_prevention": (
                "UNKNOWN_NOT_PROVEN_BY_STATIC_REPOSITORY_SCAN"
            ),
            "no_repeat_work": (
                "UNKNOWN_REQUIRES_REAL_CHATGPT_BEHAVIOR_ACCEPTANCE"
            ),
            "implementation_intent_routing": (
                "UNKNOWN_REQUIRES_REAL_CHATGPT_BEHAVIOR_ACCEPTANCE"
            ),
            "new_chat_resume": (
                "UNKNOWN_REQUIRES_EXTERNAL_CHATGPT_GITHUB_ACCEPTANCE"
            ),
            "static_policy_contract_status": (
                "COMPLETE" if static_complete else "PARTIAL"
            ),
            "external_chatgpt_behavior_acceptance_status": (
                "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN"
            ),
            "static_contract_is_not_behavioral_acceptance": True,
            "required_regression_suite": [
                "test_entrypoint_exposes_proactive_engineering_quality_contract",
                "test_startup_contract_includes_no_generic_work_default",
                "test_explicit_implementation_request_selects_implementation_mode",
                "test_approved_plan_is_not_replanned_without_new_evidence",
                "test_same_file_sha_and_valid_evidence_prevent_redundant_full_read",
                "test_same_ci_run_and_attempt_are_not_reinvestigated",
                "test_unapproved_yellow_point_remains_proposal_only",
            ],
        },
    }

    # Static declaration alone cannot prove actual model behavior or retrieval.
    status = (
        ModuleStatus.PARTIAL
        if static_complete
        else ModuleStatus.UNKNOWN
    )
    findings = (
        "The existing EntryPoint is the only quality-policy owner.",
        "Static contract coverage does not prove actual model behavior or new-chat retrieval.",
    )

    return make_module_result(
        "quality_intelligence",
        status,
        records=(data,),
        findings=findings,
        sources=(SourceReference(
            path=ENTRYPOINT_PATH,
            blob_sha=context.entrypoint_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_ENTRYPOINT_SINGLE_QUALITY_POLICY_OWNER",
        ),),
        input_payload={
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "required_behaviors": list(REQUIRED_BEHAVIORS),
        },
        errors=(
            (
                "Static quality declaration is incomplete or not exposed "
                "by startup_instructions."
            ,)
            if not static_complete
            else ()
        ),
        metrics={
            "required_behavior_count": len(REQUIRED_BEHAVIORS),
            "present_and_true_count": len(present_true),
            "static_contract_complete": static_complete,
            "external_acceptance_verified": False,
        },
    )


__all__ = [
    "CONTRACT_NAME",
    "REQUIRED_BEHAVIORS",
    "build_quality_intelligence",
]
