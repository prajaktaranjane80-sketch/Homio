"""Exact ACRL ownership reconciliation adapter; no owner registry is created."""
from __future__ import annotations

import ast
import hashlib
import subprocess
from typing import Any, Mapping

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

ACRL_ROOT = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"

# Only these route keys are declared in the current EntryPoint routing owner.
# Other ACRL directories may be registered by their own document/contract
# references. Their absence from this specific routing dictionary is not
# treated as a registration failure.
EXPECTED_ROUTE_KEYS = {
    "acrl_t07": ("bootstrap",),
    "acrl_t14": ("resume_and_repository_context",),
    "acrl_t16": ("repository_discovery_and_snapshot",),
    "acrl_t17": ("change_impact_and_dependencies",),
    "acrl_t19": ("test_selection_and_failure_diagnosis",),
    "acrl_t20": ("repair_and_patch_verification",),
    "acrl_t21": ("git_repository_coordination",),
    "acrl_t23": ("evidence_identity_and_resolution",),
    "acrl_t24": ("cross_chat_continuity_and_recovery",),
    "acrl_t25": ("context_token_and_work_budget",),
    "acrl_t28": ("conflict_reconciliation",),
    "acrl_t29": ("human_decision_boundary",),
    "acrl_t30": ("completion_proof_and_handoff",),
}

OWNER_SPECS = (
    ("T02", "T02_Architecture_Lock", "acrl_t02"),
    ("T05", "T05_Dependency_Authority_Map", "acrl_t05"),
    ("T07", "T07_New_Chat_Bootstrap", "acrl_t07"),
    ("T09", "T09_State_Fingerprint", "acrl_t09"),
    ("T10", "T10_Drift_Detection", "acrl_t10"),
    ("T14", "T14_Repository_Intelligence_Context", "acrl_t14"),
    ("T14", "T14_Full_Regression", "acrl_t14_full_regression"),
    ("T16", "T16_Repository_Intelligence_File_Discovery", "acrl_t16"),
    ("T17", "T17_Change_Impact_Dependency_Analysis", "acrl_t17"),
    ("T19", "T19_Intelligent_Test_Selection_Failure_Diagnosis", "acrl_t19"),
    ("T20", "T20_Autonomous_Repair_Patch_Verification", "acrl_t20"),
    ("T21", "T21_Git_Repository_Read_Write_Coordination", "acrl_t21"),
    ("T23", "T23_Reference_Evidence_Resolution_Engine", "acrl_t23"),
    ("T24", "T24_Cross_Chat_Continuity_Recovery_Engine", "acrl_t24"),
    ("T25", "T25_Context_Token_Work_Budget_Manager", "acrl_t25"),
    ("T28", "T28_Conflict_Resolution_Reconciliation_Engine", "acrl_t28"),
    ("T29", "T29_Human_Decision_Boundary_Controller", "acrl_t29"),
    ("T30", "T30_Autonomous_Completion_Handoff_Engine", "acrl_t30"),
)


def _read_blob(context: AtlasContext) -> str:
    result = subprocess.run(
        ["git", "cat-file", "blob", context.entrypoint_blob_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError("Unable to read the exact EntryPoint source blob")

    raw = result.stdout
    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual != context.entrypoint_blob_sha:
        raise ValueError("EntryPoint SHA mismatch during owner reconciliation")

    return raw.decode("utf-8-sig")


def _routing_assignment(
    tree: ast.Module,
) -> tuple[dict[str, Any] | None, int]:
    nodes: list[ast.expr] = []

    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(
                isinstance(target, ast.Name)
                and target.id == "ACRL_OWNER_ROUTING"
                for target in node.targets
            ):
                nodes.append(node.value)

        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "ACRL_OWNER_ROUTING"
            and node.value is not None
        ):
            nodes.append(node.value)

    if len(nodes) != 1:
        return None, len(nodes)

    try:
        value = ast.literal_eval(nodes[0])
    except (
        ValueError,
        TypeError,
        SyntaxError,
        MemoryError,
        RecursionError,
    ):
        return None, len(nodes)

    return (value if isinstance(value, dict) else None), len(nodes)


def build_ownership_intelligence(context: AtlasContext) -> ModuleResult:
    entries: dict[str, Mapping[str, Any]] = {}

    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in entries:
            raise ValueError(f"Duplicate tracked repository path: {path}")
        entries[path] = item

    source = _read_blob(context)
    tree = ast.parse(source, filename=ENTRYPOINT_PATH)
    routing, assignment_count = _routing_assignment(tree)

    owners: list[dict[str, Any]] = []
    missing_dirs: list[str] = []
    routing_mismatches: list[str] = []

    source_refs = [
        SourceReference(
            path=ENTRYPOINT_PATH,
            blob_sha=context.entrypoint_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_ENTRYPOINT_ACRL_OWNER_ROUTING_REGISTRY",
        )
    ]

    for family, folder, owner_key in OWNER_SPECS:
        prefix = f"{ACRL_ROOT}/{folder}/"
        owned = sorted(
            path for path in entries
            if path.startswith(prefix)
        )
        exists = bool(owned)

        route_names = EXPECTED_ROUTE_KEYS.get(owner_key, ())
        observed_routes = {
            route_name: routing.get(route_name)
            for route_name in route_names
            if isinstance(routing, dict) and route_name in routing
        }

        exact_registration = bool(route_names) and all(
            observed_routes.get(route_name) == owner_key
            for route_name in route_names
        )

        if exact_registration:
            registration_status = "EXACT"
        elif route_names and not observed_routes:
            registration_status = "MISSING"
        elif route_names:
            registration_status = "MISMATCH"
        else:
            registration_status = "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"

        if exists and exact_registration:
            ownership_claim = "EXACT_DIRECTORY_AND_ENTRYPOINT_ROUTE_MATCH"
        elif exists and not route_names:
            ownership_claim = "TRACKED_OWNER_DIRECTORY_REGISTRY_NOT_APPLICABLE"
        else:
            ownership_claim = "PARTIAL_OR_UNKNOWN"

        record = {
            "family": family,
            "owner_key": owner_key,
            "owner_directory": f"{ACRL_ROOT}/{folder}",
            "directory_exists_in_git_tree": exists,
            "entrypoint_registration_status": registration_status,
            "entrypoint_route_names": list(route_names),
            "entrypoint_routing_values": observed_routes,
            "tracked_file_count": len(owned),
            "tracked_files": [
                {
                    "path": path,
                    "blob_sha": entries[path].get("object_sha"),
                    "mode": entries[path].get("mode"),
                }
                for path in owned
            ],
            "ownership_claim": ownership_claim,
        }
        owners.append(record)

        if not exists:
            missing_dirs.append(record["owner_directory"])

        if route_names and not exact_registration:
            routing_mismatches.append(owner_key)

        regular_owned = [
            path for path in owned
            if str(entries[path].get("mode", "")) in {"100644", "100755"}
        ]
        if regular_owned:
            first_path = regular_owned[0]
            source_refs.append(
                SourceReference(
                    path=first_path,
                    blob_sha=str(entries[first_path].get("object_sha", "")),
                    source_commit_sha=context.source_commit_sha,
                    authority=f"EXISTING_ACRL_OWNER_DIRECTORY:{owner_key}",
                )
            )

    t14 = [item for item in owners if item["family"] == "T14"]
    t14_distinct = (
        len(t14) == 2
        and t14[0]["owner_directory"] != t14[1]["owner_directory"]
        and t14[0]["owner_key"] != t14[1]["owner_key"]
    )

    if routing is None or assignment_count != 1:
        status = ModuleStatus.PARTIAL
        findings = (
            "EntryPoint ACRL_OWNER_ROUTING is not one statically readable literal dictionary.",
        )
    elif missing_dirs or routing_mismatches or not t14_distinct:
        status = ModuleStatus.PARTIAL
        findings = (
            "One or more ACRL owner directories or exact EntryPoint routing bindings are missing or mismatched.",
        )
    else:
        status = ModuleStatus.CURRENT
        findings = (
            "All required ACRL owner directories are reconciled against the existing EntryPoint routing registry.",
        )

    data = {
        "owner_registry_owner": ENTRYPOINT_PATH,
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
        "routing_assignment_count": assignment_count,
        "routing_registry_static": routing is not None,
        "required_owner_count": len(OWNER_SPECS),
        "entrypoint_route_keys_expected_by_this_adapter": EXPECTED_ROUTE_KEYS,
        "owners": owners,
        "missing_owner_directories": missing_dirs,
        "missing_or_mismatched_routing_keys": routing_mismatches,
        "t14_context_and_full_regression_distinct": t14_distinct,
        "no_owner_registry_created": True,
    }

    return make_module_result(
        "ownership_intelligence",
        status,
        records=(data,),
        findings=findings,
        sources=tuple(source_refs),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "owner_specs": OWNER_SPECS,
        },
        metrics={
            "required_owner_count": len(OWNER_SPECS),
            "existing_owner_directories": len(owners) - len(missing_dirs),
            "exact_entrypoint_registrations": (
                len(OWNER_SPECS) - len(routing_mismatches)
            ),
        },
    )


__all__ = [
    "EXPECTED_ROUTE_KEYS",
    "OWNER_SPECS",
    "build_ownership_intelligence",
]
