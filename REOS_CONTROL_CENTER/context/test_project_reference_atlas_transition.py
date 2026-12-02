from __future__ import annotations

import copy
import hashlib
import json
import unittest

from .project_reference_atlas_transition import (
    ATLAS_CHANGE_REQUEST_ID,
    ATLAS_GATE_ID,
    ProjectReferenceAtlasTransitionError,
    activate_project_reference_atlas_state,
)


def state_fixture() -> dict:
    sequence = [
        {"id": f"PLAN-{i:03d}", "gate": gate, "name": gate, "status": status}
        for i, (gate, status) in enumerate(
            [
                ("ARCH-036", "COMPLETE"),
                ("ARCH-037", "COMPLETE"),
                ("ARCH-038", "COMPLETE"),
                ("ARCH-039", "COMPLETE"),
                ("REPO-001", "COMPLETE"),
                ("ENG-001", "COMPLETE"),
                ("CORE-001", "COMPLETE"),
                ("CORE-002", "COMPLETE"),
                ("CORE-003", "COMPLETE"),
                ("CORE-004", "COMPLETE"),
                ("CORE-005", "COMPLETE"),
                ("CORE-006", "COMPLETE"),
                ("CORE-007", "COMPLETE"),
                ("CORE-008", "COMPLETE"),
                ("AI-001", "COMPLETE"),
                ("BACKEND-001", "CURRENT"),
                ("APP-001", "FUTURE"),
                ("REL-001", "FUTURE"),
                ("SCALE-001", "FUTURE"),
            ],
            start=1,
        )
    ]

    b4_criteria = [
        "Only the approved ARCH-037 schema and canonical owners are used.",
        "Migrations have deterministic ordering and integrity checks.",
        "Tenant access is enforced by the target persistence boundary.",
        "Repositories and transaction boundaries have explicit write ownership.",
        "Durable session and revocation storage is supported.",
        "Shared rate-limit state and minimized audit persistence are supported.",
        "Migration, concurrency, backup and recovery tests pass.",
        "No second schema or persistence authority is introduced.",
    ]

    state = {
        "execution": {
            "current_gate": "BACKEND-001",
            "current_task": "BACKEND-001-B4: PostgreSQL integration.",
            "current_subtask": "BACKEND-001-B4",
            "status": "CONTROL_CENTER_DRIVEN",
            "current_acceptance_criteria": list(b4_criteria),
        },
        "execution_plan": {"authoritative_sequence": sequence},
        "gate_plans": {
            "BACKEND-001": {
                "id": "BACKEND-001",
                "name": "Unified HOMIO / REOS Backend",
                "status": "CURRENT",
                "current_subtask": "BACKEND-001-B4",
                "subtasks": [
                    {"id": "BACKEND-001-B0", "title": "Audit", "status": "DONE"},
                    {"id": "BACKEND-001-B1", "title": "Foundation", "status": "DONE"},
                    {"id": "BACKEND-001-B2-FOUNDATION", "title": "Security foundation", "status": "DONE"},
                    {"id": "BACKEND-001-B3", "title": "Runtime bridge", "status": "DONE"},
                    {
                        "id": "BACKEND-001-B4",
                        "title": "PostgreSQL integration",
                        "status": "CURRENT",
                        "acceptance_criteria": list(b4_criteria),
                    },
                    {"id": "BACKEND-001-B2-PRODUCTION-BINDING", "title": "Binding", "status": "PENDING"},
                ],
                "criteria_state": [
                    {
                        "id": f"BACKEND-001-AC{i:02d}",
                        "criterion": f"criterion {i}",
                        "status": "PENDING",
                        "evidence": None,
                    }
                    for i in range(1, 11)
                ],
            },
            "APP-001": {
                "id": "APP-001",
                "status": "FUTURE",
                "current_subtask": "APP-001-T01",
                "subtasks": [{"id": "APP-001-T01", "status": "CURRENT"}],
            },
        },
        "dependencies": {
            "nodes": [
                {"id": x["gate"], "status": x["status"]}
                for x in sequence
            ],
            "edges": [
                [a["gate"], b["gate"]]
                for a, b in zip(sequence, sequence[1:])
            ],
        },
        "change_requests": [],
        "integrity": {"sha256": ""},
    }

    material = copy.deepcopy(state)
    material["integrity"]["sha256"] = None
    raw = json.dumps(
        material,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()

    state["integrity"]["sha256"] = hashlib.sha256(raw).hexdigest()
    return state


def refresh_integrity(state: dict) -> None:
    material = copy.deepcopy(state)
    material["integrity"]["sha256"] = None
    raw = json.dumps(
        material,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    state["integrity"]["sha256"] = hashlib.sha256(raw).hexdigest()


def evidence_fixture() -> dict:
    return {
        "timestamp": "2026-12-02T12:00:00+00:00",
        "source_baseline": {
            "repository_head": "1" * 40,
            "state_blob_sha": "2" * 40,
            "master_plan_blob_sha": "3" * 40,
            "work_plan_blob_sha": "4" * 40,
        },
        "activation_source_commit": "5" * 40,
        "approval_record": {
            "actor": "prajaktaranjane80-sketch",
            "actor_id": "320960487",
            "owner_id": "320960487",
            "repository_id": "1346051793",
            "source_commit": "5" * 40,
            "oidc_issuer": "https://token.actions.githubusercontent.com",
            "oidc_subject": (
                "repo:prajaktaranjane80-sketch@320960487/"
                "Homio@1346051793:ref:refs/heads/reos-development"
            ),
            "actions_run_id": "50000000000",
        },
        "t15_report": {
            "schema_version": "1.0",
            "authority": "REOS_CONTROL_CENTER",
            "decision": "PROPOSE",
            "request_fingerprint": "a" * 64,
            "execution_authorized": False,
            "state_mutated": False,
            "proposal": {
                "action_type": "PROPOSE_CHANGE",
                "risk": "MEDIUM",
                "reversible": True,
                "requires_authorization": True,
            },
        },
        "t17_report": {
            "schema_version": "1.0",
            "decision": "ANALYZE",
            "fingerprint": "b" * 64,
            "changed_paths": [
                "REOS_CONTROL_CENTER/context/project_reference_atlas_transition.py"
            ],
            "unknown_paths": [],
            "protected_paths": [],
            "ready_for_handoff": True,
            "state_mutated": False,
            "execution_authorized": False,
        },
        "authorization": {
            "decision": "AUTHORIZE",
            "authorization_fingerprint": "c" * 64,
            "request_fingerprint": "d" * 64,
            "execution_authorized": True,
            "state_mutated": False,
            "requires_external_executor": True,
        },
    }


def activate(state: dict | None = None, evidence: dict | None = None) -> dict:
    values = evidence or evidence_fixture()
    return activate_project_reference_atlas_state(
        state if state is not None else state_fixture(),
        timestamp=values["timestamp"],
        source_baseline=values["source_baseline"],
        activation_source_commit=values["activation_source_commit"],
        approval_record=values["approval_record"],
        t15_report=values["t15_report"],
        t17_report=values["t17_report"],
        authorization=values["authorization"],
    )
class AtlasActivationTransitionTests(unittest.TestCase):
    def test_inserts_atlas_after_ai_before_backend(self):
        result = activate()
        gates = [
            x["gate"]
            for x in result["execution_plan"]["authoritative_sequence"]
        ]
        self.assertEqual(
            gates.index("ATLAS-001"),
            gates.index("AI-001") + 1,
        )
        self.assertEqual(
            gates.index("BACKEND-001"),
            gates.index("ATLAS-001") + 1,
        )

    def test_selects_first_atlas_work_package_as_current(self):
        result = activate()
        self.assertEqual(result["execution"]["current_gate"], ATLAS_GATE_ID)
        self.assertEqual(
            result["execution"]["current_subtask"],
            "ATLAS-001-T01",
        )
        self.assertEqual(
            result["execution"]["status"],
            "CONTROL_CENTER_DRIVEN",
        )

    def test_preserves_b4_scope_and_criteria_while_pausing_it(self):
        before = state_fixture()
        expected = copy.deepcopy(
            before["gate_plans"]["BACKEND-001"]["subtasks"][4]
        )
        result = activate(before)
        actual = result["gate_plans"]["BACKEND-001"]["subtasks"][4]
        self.assertEqual(
            actual["acceptance_criteria"],
            expected["acceptance_criteria"],
        )
        self.assertEqual(actual["title"], expected["title"])
        self.assertEqual(actual["status"], "PENDING")
        self.assertEqual(
            result["gate_plans"]["BACKEND-001"]["status"],
            "FUTURE",
        )

    def test_synchronizes_dependency_graph_with_execution_sequence(self):
        result = activate()
        sequence = result["execution_plan"]["authoritative_sequence"]
        self.assertEqual(
            [x["id"] for x in result["dependencies"]["nodes"]],
            [x["gate"] for x in sequence],
        )
        self.assertEqual(
            result["dependencies"]["edges"],
            [
                [a["gate"], b["gate"]]
                for a, b in zip(sequence, sequence[1:])
            ],
        )

    def test_creates_evidence_bound_change_request(self):
        result = activate()
        request = result["change_requests"][-1]
        self.assertEqual(request["id"], ATLAS_CHANGE_REQUEST_ID)
        self.assertEqual(request["status"], "APPROVED")
        self.assertEqual(
            request["execution_authorization"]["authorization_fingerprint"],
            "c" * 64,
        )
        self.assertEqual(
            request["owner_approval"]["source_commit"],
            "5" * 40,
        )

    def test_duplicate_activation_is_rejected(self):
        result = activate()
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(result)

    def test_wrong_active_gate_is_rejected(self):
        state = state_fixture()
        state["execution"]["current_gate"] = "APP-001"
        refresh_integrity(state)
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(state)

    def test_b4_must_be_current_before_transition(self):
        state = state_fixture()
        state["gate_plans"]["BACKEND-001"]["subtasks"][4]["status"] = "DONE"
        refresh_integrity(state)
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(state)

    def test_unknown_or_protected_t17_paths_fail_closed(self):
        evidence = evidence_fixture()
        evidence["t17_report"]["unknown_paths"] = ["unknown.py"]
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(evidence=evidence)

    def test_missing_t18_authorization_is_rejected(self):
        evidence = evidence_fixture()
        evidence["authorization"]["decision"] = "BLOCK"
        evidence["authorization"]["execution_authorized"] = False
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(evidence=evidence)

    def test_input_state_is_not_mutated(self):
        state = state_fixture()
        before = copy.deepcopy(state)
        activate(state)
        self.assertEqual(state, before)

    def test_final_freeze_approval_is_a_separate_reserved_subtask(self):
        result = activate()
        subtasks = result["gate_plans"][ATLAS_GATE_ID]["subtasks"]
        self.assertEqual(len(subtasks), 11)
        self.assertEqual(subtasks[-1]["id"], "ATLAS-001-T11")
        self.assertIn("freeze", subtasks[-1]["title"].lower())
        self.assertEqual(subtasks[-1]["status"], "PENDING")
        self.assertEqual(
            len(result["gate_plans"][ATLAS_GATE_ID]["criteria_state"]),
            16,
        )
        self.assertEqual(
            result["gate_plans"][ATLAS_GATE_ID]["criteria_state"][-6]["criterion"],
            subtasks[-1]["acceptance_criteria"][0],
        )

    def test_t15_must_remain_non_executing(self):
        evidence = evidence_fixture()
        evidence["t15_report"]["execution_authorized"] = True
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(evidence=evidence)

    def test_t17_fingerprint_must_be_valid(self):
        evidence = evidence_fixture()
        evidence["t17_report"]["fingerprint"] = "not-a-sha256"
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(evidence=evidence)

    def test_owner_identity_must_match_pinned_repository(self):
        evidence = evidence_fixture()
        evidence["approval_record"]["actor"] = "someone-else"
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(evidence=evidence)

    def test_invalid_canonical_state_hash_is_rejected(self):
        state = state_fixture()
        state["execution"]["current_task"] = "tampered"
        with self.assertRaises(ProjectReferenceAtlasTransitionError):
            activate(state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
