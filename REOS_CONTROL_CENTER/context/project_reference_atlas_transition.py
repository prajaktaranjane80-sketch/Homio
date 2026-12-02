"""Guarded activation of the Project Reference Atlas workstream.

This module is a pure transition adapter. It never persists canonical state,
performs Git operations, authenticates an operator, or executes a proposal.
Those duties remain with the existing Control Center and T15/T17/T18 owners.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Mapping

ATLAS_GATE_ID = "ATLAS-001"
ATLAS_CHANGE_REQUEST_ID = "CR-PROJECT-REFERENCE-ATLAS"
BACKEND_GATE_ID = "BACKEND-001"
BACKEND_B4_ID = "BACKEND-001-B4"

OWNER = "prajaktaranjane80-sketch"
OWNER_ID = "320960487"
REPOSITORY_ID = "1346051793"
OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_SUBJECT = (
    "repo:prajaktaranjane80-sketch@320960487/Homio@1346051793:"
    "ref:refs/heads/reos-development"
)

_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")

# The ten work packages mirror the approved Master Plan v2.4 and operational
# Work Plan v2.4.1. Final approval uses the existing Control Center gate flow.
_ATLAS_WORK_PACKAGES = (
    (
        "T01",
        "Safe registry and owner extraction",
        "CRITICAL",
        (
            "Registry extraction safely handles real repository formats without eval.",
            "Every required path has one legitimate owner or a categorized unresolved status.",
            "Duplicate, conflicting, missing and stale ownership plus exact blob/mode provenance are tested.",
        ),
    ),
    (
        "T02",
        "Complete ACRL and T16 integration",
        "CRITICAL",
        (
            "Existing T16, T17, T19 and T23 owners are invoked through their actual contracts.",
            "Validated T07, T14 and T24 continuity evidence is reused with source identity.",
            "Success, partial, unavailable, malformed and failed owner responses remain distinguishable.",
        ),
    ),
    (
        "T03",
        "Complete compact Atlas and schema",
        "CRITICAL",
        (
            "Session Pack is serialized first and duplicate module serialization is removed without breaking consumers.",
            "Actual GitHub retrieval and targeted Session Pack context use are benchmarked empirically.",
            "Determinism, schema compatibility, migration, integrity and truthful PARTIAL/UNKNOWN statuses are tested.",
        ),
    ),
    (
        "T04",
        "Research evidence reuse",
        "HIGH",
        (
            "Existing ResearchCache and ResearchGate owners are invoked through approved interfaces.",
            "Reusable findings retain source identity, scope, retrieval time, freshness and validation provenance.",
            "Same-input reuse and affected-only invalidation are proven by tests.",
        ),
    ),
    (
        "T05",
        "Requirement and code-delivery verification",
        "CRITICAL",
        (
            "Applicable requirements trace to authoritative documents, implementation blobs, test blobs, workflow runs and evidence.",
            "Unresolved architecture/document references retain exact categorized reasons.",
            "Drafted, saved, read-back, tested and accepted delivery states are recorded separately.",
        ),
    ),
    (
        "T06",
        "Cross-chat continuity and GPT startup",
        "CRITICAL",
        (
            "Session Pack is built from live state and validated continuity owners, never from stale chat summaries.",
            "Resume identity includes branch, HEAD, state, current task, owner paths, evidence and next authorized action.",
            "Stale/missing Atlas fails closed and a genuinely new chat resume is externally tested.",
        ),
    ),
    (
        "T07",
        "Workflow event coverage and publication safety",
        "CRITICAL",
        (
            "Every Atlas source writer is mapped to the existing refresh workflow triggers.",
            "Concurrency, stale-run rejection, no-op reuse and source/output recursion boundaries are tested.",
            "Only canonical Atlas JSON is published and independently read back from reos-development.",
        ),
    ),
    (
        "T08",
        "EntryPoint integration",
        "CRITICAL",
        (
            "The canonical updater produces one idempotent managed block while preserving all existing operating policy.",
            "Duplicate, malformed and partial managed blocks are rejected by regression tests.",
            "The complete replacement is saved by the owner and exact GitHub blob readback is verified.",
        ),
    ),
    (
        "T09",
        "Proactive engineering quality and work-efficiency contract",
        "CRITICAL",
        (
            "All 19 required quality behaviors have measurable tests or accepted external-session evidence.",
            "Root-cause reuse, selective research invalidation and source-bound complete-file delivery are tested.",
            "Unknown behaviors stay UNKNOWN and no task is completed without evidence and guarded transition.",
        ),
    ),
    (
        "T10",
        "End-to-end Atlas acceptance",
        "CRITICAL",
        (
            "Full unit, integration, boundary, updater, schema, security and end-to-end suites pass on exact source SHA.",
            "Fresh generation, selective invalidation, concurrent/stale publication and canonical readback pass.",
            "New-chat recovery and full requirement-to-code-to-test-to-run-to-evidence traceability are demonstrated.",
        ),
    ),
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProjectReferenceAtlasTransitionError(message)


class ProjectReferenceAtlasTransitionError(ValueError):
    """Raised when Atlas activation does not satisfy the guarded contract."""


def _is_sha1(value: object) -> bool:
    return isinstance(value, str) and _SHA1.fullmatch(value) is not None


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _state_fingerprint(state: Mapping[str, Any]) -> str:
    material = copy.deepcopy(dict(state))
    integrity = material.get("integrity")
    _require(
        isinstance(integrity, dict),
        "Canonical state integrity metadata is missing.",
    )
    integrity["sha256"] = None
    canonical = json.dumps(
        material,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _validate_evidence(
    *,
    timestamp: str,
    source_baseline: Mapping[str, Any],
    activation_source_commit: str,
    approval_record: Mapping[str, Any],
    t15_report: Mapping[str, Any],
    t17_report: Mapping[str, Any],
    authorization: Mapping[str, Any],
) -> None:
    _require(
        isinstance(timestamp, str)
        and 0 < len(timestamp) <= 64
        and timestamp == timestamp.strip(),
        "Activation timestamp must be non-empty, trimmed and bounded.",
    )
    _require(
        _is_sha1(activation_source_commit),
        "Activation source commit SHA is invalid.",
    )

    for key in (
        "repository_head",
        "state_blob_sha",
        "master_plan_blob_sha",
        "work_plan_blob_sha",
    ):
        _require(
            _is_sha1(source_baseline.get(key)),
            f"Source baseline {key} is missing or invalid.",
        )

    expected_approval = {
        "actor": OWNER,
        "actor_id": OWNER_ID,
        "owner_id": OWNER_ID,
        "repository_id": REPOSITORY_ID,
        "source_commit": activation_source_commit,
        "oidc_issuer": OIDC_ISSUER,
        "oidc_subject": OIDC_SUBJECT,
    }
    for key, expected in expected_approval.items():
        _require(
            approval_record.get(key) == expected,
            f"Owner approval field {key} does not match the immutable repository identity.",
        )

    _require(
        isinstance(approval_record.get("actions_run_id"), str)
        and approval_record["actions_run_id"].isdigit(),
        "GitHub Actions run ID is missing or invalid.",
    )

    _require(
        t15_report.get("decision") == "PROPOSE"
        and t15_report.get("execution_authorized") is False
        and t15_report.get("state_mutated") is False
        and _is_sha256(t15_report.get("request_fingerprint")),
        "T15 proposal is invalid or crosses its read-only boundary.",
    )

    proposal = t15_report.get("proposal")
    _require(
        isinstance(proposal, dict)
        and proposal.get("action_type") == "PROPOSE_CHANGE"
        and proposal.get("requires_authorization") is True
        and proposal.get("reversible") is True,
        "T15 proposal is not the expected bounded, reversible change.",
    )

    _require(
        t17_report.get("decision") == "ANALYZE"
        and t17_report.get("ready_for_handoff") is True
        and t17_report.get("state_mutated") is False
        and t17_report.get("execution_authorized") is False
        and _is_sha256(t17_report.get("fingerprint")),
        "T17 report is not ready for guarded handoff.",
    )
    _require(
        isinstance(t17_report.get("changed_paths"), list)
        and bool(t17_report["changed_paths"])
        and not t17_report.get("unknown_paths")
        and not t17_report.get("protected_paths"),
        "T17 changed-path inventory is empty, unknown or protected.",
    )

    _require(
        authorization.get("decision") == "AUTHORIZE"
        and authorization.get("execution_authorized") is True
        and authorization.get("state_mutated") is False
        and authorization.get("requires_external_executor") is True
        and _is_sha256(authorization.get("authorization_fingerprint")),
        "T18 has not authorized the bounded external transition.",
    )
  def _build_gate(timestamp: str, source_baseline: Mapping[str, Any]) -> dict[str, Any]:
    subtasks: list[dict[str, Any]] = []
    for index, (task_suffix, title, priority, criteria) in enumerate(_ATLAS_WORK_PACKAGES):
        subtasks.append(
            {
                "id": f"{ATLAS_GATE_ID}-{task_suffix}",
                "title": title,
                "priority": priority,
                "status": "CURRENT" if index == 0 else "PENDING",
                "acceptance_criteria": list(criteria),
            }
        )

    subtasks.append(
        {
            "id": f"{ATLAS_GATE_ID}-T11",
            "title": "Final acceptance and freeze approval",
            "priority": "CRITICAL",
            "status": "PENDING",
            "acceptance_criteria": [
                "All ten work packages are DONE and all ten gate criteria have specific, source-bound evidence.",
                "The current Atlas is regenerated from the final canonical branch HEAD and passes its checked-in JSON Schema and integrity contract.",
                "Exact GitHub readback confirms the saved Atlas and EntryPoint source blob identities.",
                "Required Atlas Actions jobs passed; skipped jobs are not counted as acceptance evidence.",
                "A genuinely new ChatGPT conversation recovered the correct live task and completed a targeted source retrieval without user resending known links.",
                "No unapproved engine, registry, branch, persistence store, reference file or orchestration layer was introduced.",
            ],
        }
    )

    gate_criteria = [
        f"{title}: all package acceptance criteria are verified with exact source, test, workflow and readback evidence."
        for _, title, _, _ in _ATLAS_WORK_PACKAGES
    ]
    gate_criteria.extend(subtasks[-1]["acceptance_criteria"])

    criteria_state = [
        {
            "id": f"{ATLAS_GATE_ID}-AC{index:02d}",
            "criterion": criterion,
            "status": "PENDING",
            "evidence": None,
            "verified_at": None,
        }
        for index, criterion in enumerate(gate_criteria, start=1)
    ]

    return {
        "id": ATLAS_GATE_ID,
        "name": "HOMIO Project Reference Atlas Completion",
        "objective": (
            "Complete the existing Atlas under Master Plan v2.4 and Work Plan v2.4.1, "
            "reuse existing ACRL owners, and prove actual GPT/new-chat acceptance."
        ),
        "status": "CURRENT",
        "current_subtask": f"{ATLAS_GATE_ID}-T01",
        "subtasks": subtasks,
        "acceptance_criteria": gate_criteria,
        "criteria_state": criteria_state,
        "completion_policy": (
            "T01-T10 DONE + all sixteen package/final acceptance criteria VERIFIED "
            "+ T11 final acceptance and freeze approval through the guarded Control Center."
        ),
        "created_at": timestamp,
        "workstream": "PROJECT_REFERENCE_ATLAS",
        "master_plan": "REOS_CONTROL_CENTER/architecture/PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md",
        "operational_work_plan": "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan",
        "source_baseline": dict(source_baseline),
    }


def activate_project_reference_atlas_state(
    state: dict[str, Any],
    *,
    timestamp: str,
    source_baseline: Mapping[str, Any],
    activation_source_commit: str,
    approval_record: Mapping[str, Any],
    t15_report: Mapping[str, Any],
    t17_report: Mapping[str, Any],
    authorization: Mapping[str, Any],
) -> dict[str, Any]:
    """Return a validated candidate state with ATLAS-001 selected.

    The caller must be the existing guarded GitHub Actions executor. This
    function does not persist state or claim completion of any Atlas work.
    """
    _require(
        isinstance(state, dict),
        "Canonical state root must be an object.",
    )
    _require(
        isinstance(source_baseline, Mapping)
        and isinstance(approval_record, Mapping)
        and isinstance(t15_report, Mapping)
        and isinstance(t17_report, Mapping)
        and isinstance(authorization, Mapping),
        "Activation evidence objects must be mappings.",
    )
    _require(
        state.get("integrity", {}).get("sha256") == _state_fingerprint(state),
        "Canonical state integrity verification failed before Atlas activation.",
    )

    _validate_evidence(
        timestamp=timestamp,
        source_baseline=source_baseline,
        activation_source_commit=activation_source_commit,
        approval_record=approval_record,
        t15_report=t15_report,
        t17_report=t17_report,
        authorization=authorization,
    )

    execution = state.get("execution")
    _require(
        isinstance(execution, dict),
        "Canonical execution metadata is missing.",
    )
    _require(
        execution.get("current_gate") == BACKEND_GATE_ID
        and execution.get("current_subtask") == BACKEND_B4_ID
        and execution.get("status") == "CONTROL_CENTER_DRIVEN",
        "Atlas activation requires the live BACKEND-001-B4 execution boundary.",
    )

    gate_plans = state.get("gate_plans")
    _require(
        isinstance(gate_plans, dict),
        "Canonical gate_plans is missing.",
    )
    backend_gate = gate_plans.get(BACKEND_GATE_ID)
    _require(
        isinstance(backend_gate, dict),
        "Existing BACKEND-001 gate plan is missing.",
    )
    _require(
        backend_gate.get("status") == "CURRENT",
        "BACKEND-001 must be CURRENT before Atlas activation.",
    )
    _require(
        backend_gate.get("current_subtask") == BACKEND_B4_ID,
        "BACKEND-001 current subtask is not B4.",
    )
    _require(
        ATLAS_GATE_ID not in gate_plans,
        "ATLAS-001 already exists; duplicate activation is forbidden.",
    )

    backend_subtasks = backend_gate.get("subtasks")
    _require(
        isinstance(backend_subtasks, list),
        "BACKEND-001 subtasks are malformed.",
    )
    b4_matches = [
        item
        for item in backend_subtasks
        if isinstance(item, dict) and item.get("id") == BACKEND_B4_ID
    ]
    _require(
        len(b4_matches) == 1,
        "BACKEND-001-B4 must exist exactly once.",
    )

    b4 = b4_matches[0]
    _require(
        b4.get("status") == "CURRENT",
        "BACKEND-001-B4 must be CURRENT before activation.",
    )
    _require(
        isinstance(b4.get("acceptance_criteria"), list)
        and len(b4["acceptance_criteria"]) == 8,
        "B4's eight acceptance criteria must remain present.",
    )

    requests = state.get("change_requests")
    _require(
        isinstance(requests, list),
        "Canonical change_requests must be a list.",
    )
    _require(
        not any(
            isinstance(item, dict)
            and item.get("id") == ATLAS_CHANGE_REQUEST_ID
            for item in requests
        ),
        "Atlas activation change request already exists.",
    )

    plan = state.get("execution_plan")
    _require(
        isinstance(plan, dict),
        "Canonical execution_plan is missing.",
    )
    sequence = plan.get("authoritative_sequence")
    _require(
        isinstance(sequence, list) and sequence,
        "Authoritative execution sequence is missing.",
    )

    sequence_copy = copy.deepcopy(sequence)
    gates = [
        item.get("gate")
        for item in sequence_copy
        if isinstance(item, dict)
    ]
    _require(
        len(gates) == len(sequence_copy),
        "Execution sequence contains malformed entries.",
    )
    _require(
        len(gates) == len(set(gates)),
        "Execution sequence contains duplicate gates.",
    )
    _require(
        ATLAS_GATE_ID not in gates,
        "ATLAS-001 already exists in the authoritative sequence.",
    )
    _require(
        "AI-001" in gates and BACKEND_GATE_ID in gates,
        "AI-001 or BACKEND-001 is absent from the execution sequence.",
    )

    ai_index = gates.index("AI-001")
    backend_index = gates.index(BACKEND_GATE_ID)
    _require(
        backend_index == ai_index + 1,
        "AI-001 and BACKEND-001 are no longer adjacent; re-run dependency impact review.",
    )
    _require(
        sequence_copy[ai_index].get("status") == "COMPLETE",
        "AI-001 is not COMPLETE.",
    )
    _require(
        sequence_copy[backend_index].get("status") == "CURRENT",
        "BACKEND-001 is not CURRENT in the authoritative sequence.",
    )
    _require(
        all(
            item.get("status") == "COMPLETE"
            for item in sequence_copy[:backend_index]
        ),
        "A prior authoritative gate is not COMPLETE.",
    )
    _require(
        all(
            item.get("status") == "FUTURE"
            for item in sequence_copy[backend_index + 1:]
        ),
        "A downstream gate is not FUTURE; refusing to reorder the roadmap.",
    )
      dependencies = state.get("dependencies")
    _require(
        isinstance(dependencies, dict),
        "Canonical dependency graph is missing.",
    )
    nodes = dependencies.get("nodes")
    edges = dependencies.get("edges")
    _require(
        isinstance(nodes, list) and isinstance(edges, list),
        "Canonical dependency graph nodes/edges are malformed.",
    )
    node_ids = [
        item.get("id")
        for item in nodes
        if isinstance(item, dict)
    ]
    _require(
        len(node_ids) == len(nodes),
        "Dependency graph contains malformed nodes.",
    )
    _require(
        node_ids == gates,
        "Dependency graph node inventory/order differs from the authoritative sequence.",
    )
    expected_edges = [
        [left, right]
        for left, right in zip(gates, gates[1:])
    ]
    _require(
        edges == expected_edges,
        "Dependency graph edges differ from the authoritative sequence.",
    )

    candidate = copy.deepcopy(state)
    candidate_sequence = copy.deepcopy(sequence_copy)
    insert_at = next(
        index
        for index, item in enumerate(candidate_sequence)
        if item.get("gate") == BACKEND_GATE_ID
    )
    candidate_sequence.insert(
        insert_at,
        {
            "id": "PLAN-016",
            "gate": ATLAS_GATE_ID,
            "name": "HOMIO Project Reference Atlas Completion",
            "status": "CURRENT",
        },
    )

    for index, item in enumerate(candidate_sequence, start=1):
        item["id"] = f"PLAN-{index:03d}"
        if index < insert_at + 1:
            item["status"] = "COMPLETE"
        elif item.get("gate") == ATLAS_GATE_ID:
            item["status"] = "CURRENT"
        else:
            item["status"] = "FUTURE"

    candidate["execution_plan"]["authoritative_sequence"] = candidate_sequence
    candidate["gate_plans"][ATLAS_GATE_ID] = _build_gate(
        timestamp,
        source_baseline,
    )
    candidate["gate_plans"][BACKEND_GATE_ID]["status"] = "FUTURE"

    b4_candidate = next(
        item
        for item in candidate["gate_plans"][BACKEND_GATE_ID]["subtasks"]
        if item.get("id") == BACKEND_B4_ID
    )
    b4_candidate["status"] = "PENDING"

    candidate_nodes = {
        item["id"]: copy.deepcopy(item)
        for item in nodes
    }
    candidate_nodes[ATLAS_GATE_ID] = {
        "id": ATLAS_GATE_ID,
        "status": "CURRENT",
    }
    candidate["dependencies"]["nodes"] = [
        {
            **candidate_nodes[item["gate"]],
            "status": item["status"],
        }
        for item in candidate_sequence
    ]
    candidate["dependencies"]["edges"] = [
        [left["gate"], right["gate"]]
        for left, right in zip(candidate_sequence, candidate_sequence[1:])
    ]

    atlas_first = candidate["gate_plans"][ATLAS_GATE_ID]["subtasks"][0]
    candidate["execution"]["current_gate"] = ATLAS_GATE_ID
    candidate["execution"]["current_subtask"] = atlas_first["id"]
    candidate["execution"]["current_task"] = (
        f"{atlas_first['id']}: {atlas_first['title']}."
    )
    candidate["execution"]["status"] = "CONTROL_CENTER_DRIVEN"
    candidate["execution"]["current_acceptance_criteria"] = list(
        atlas_first["acceptance_criteria"]
    )

    candidate.setdefault("change_requests", []).append(
        {
            "id": ATLAS_CHANGE_REQUEST_ID,
            "type": "WORKSTREAM_PREEMPTION",
            "title": (
                "Activate Project Reference Atlas completion "
                "before resuming backend B4"
            ),
            "status": "APPROVED",
            "requested_at": timestamp,
            "approved_at": timestamp,
            "requested_by": OWNER,
            "approved_by": OWNER,
            "scope": {
                "workstream": "PROJECT_REFERENCE_ATLAS",
                "gate": ATLAS_GATE_ID,
                "first_subtask": f"{ATLAS_GATE_ID}-T01",
                "master_plan": (
                    "REOS_CONTROL_CENTER/architecture/"
                    "PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
                ),
                "master_plan_version": "2.4",
                "operational_work_plan": (
                    "REOS_CONTROL_CENTER/"
                    "project_reference_atlas ka pura karane ka plan"
                ),
                "operational_work_plan_version": "2.4.1",
                "work_packages": [
                    item[0] for item in _ATLAS_WORK_PACKAGES
                ],
                "preserves_backend_b4": True,
            },
            "source_baseline": dict(source_baseline),
            "implementation_source_commit": activation_source_commit,
            "impact_review": {
                "decision": t17_report["decision"],
                "fingerprint": t17_report["fingerprint"],
                "changed_paths": list(t17_report["changed_paths"]),
                "unknown_paths": list(t17_report["unknown_paths"]),
                "protected_paths": list(t17_report["protected_paths"]),
            },
            "operator_proposal": {
                "decision": t15_report["decision"],
                "request_fingerprint": t15_report["request_fingerprint"],
                "proposal": copy.deepcopy(t15_report["proposal"]),
            },
            "execution_authorization": {
                "decision": authorization["decision"],
                "authorization_fingerprint": (
                    authorization["authorization_fingerprint"]
                ),
                "request_fingerprint": authorization["request_fingerprint"],
                "external_executor_required": True,
                "state_mutated_by_guard": False,
            },
            "owner_approval": {
                "method": (
                    "GitHub Actions OIDC identity token "
                    "+ repository-owner push"
                ),
                "actor": approval_record["actor"],
                "actor_id": approval_record["actor_id"],
                "owner_id": approval_record["owner_id"],
                "repository_id": approval_record["repository_id"],
                "source_commit": activation_source_commit,
                "oidc_issuer": approval_record["oidc_issuer"],
                "oidc_subject": approval_record["oidc_subject"],
                "actions_run_id": approval_record["actions_run_id"],
                "commit_prefix": (
                    "[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]"
                ),
                "bearer_token_persisted": False,
            },
            "preserved_work": {
                "gate": BACKEND_GATE_ID,
                "subtask": BACKEND_B4_ID,
                "previous_status": "CURRENT",
                "resumed_status": "PENDING",
                "acceptance_criteria_preserved": 8,
                "resume_after": ATLAS_GATE_ID,
            },
        }
    )

    candidate.setdefault("events", []).append(
        {
            "id": (
                f"{ATLAS_CHANGE_REQUEST_ID}:"
                f"{activation_source_commit}"
            ),
            "time": timestamp,
            "type": "PROJECT_REFERENCE_ATLAS_WORKSTREAM_ACTIVATED",
            "payload": {
                "gate": ATLAS_GATE_ID,
                "subtask": f"{ATLAS_GATE_ID}-T01",
                "preserved_gate": BACKEND_GATE_ID,
                "preserved_subtask": BACKEND_B4_ID,
                "source_commit": activation_source_commit,
                "authorization_fingerprint": (
                    authorization["authorization_fingerprint"]
                ),
            },
        }
    )

    candidate["integrity"]["sha256"] = _state_fingerprint(candidate)
    return candidate


__all__ = [
    "ATLAS_GATE_ID",
    "ATLAS_CHANGE_REQUEST_ID",
    "ProjectReferenceAtlasTransitionError",
    "activate_project_reference_atlas_state",
]
  
