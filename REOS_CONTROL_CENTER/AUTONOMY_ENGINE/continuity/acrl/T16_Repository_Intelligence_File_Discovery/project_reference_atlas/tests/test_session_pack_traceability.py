
from __future__ import annotations

import unittest
from types import SimpleNamespace

from intelligence.architecture_intelligence import (
    _state_records,
    _traceability_index,
)
from project_reference_atlas import (
    _build_compliance_traceability,
    _build_external_dependencies,
    _build_session_pack,
)


STATE_SHA = "a" * 40
SOURCE_SHA = "b" * 40
TREE_SHA = "c" * 40
ENTRYPOINT_SHA = "d" * 40
SCHEMA_SHA = "e" * 40
FINGERPRINT = "f" * 64


def _context():
    return SimpleNamespace(
        repository="prajaktaranjane80-sketch/Homio",
        branch="reos-development",
        branch_tip_sha=SOURCE_SHA,
        source_commit_sha=SOURCE_SHA,
        source_tree_sha=TREE_SHA,
        state_blob_sha=STATE_SHA,
        entrypoint_blob_sha=ENTRYPOINT_SHA,
        source_snapshot_fingerprint=FINGERPRINT,
    )


class RequirementTraceabilityTests(unittest.TestCase):
    def test_exact_requirement_text_maps_existing_requirement_and_architecture(self):
        index = _traceability_index([
            {
                "requirement_id": "REQ-001",
                "requirement": "Operate internationally.",
                "status": "ACTIVE",
                "architecture_ids": ["ARCH-001"],
            }
        ])

        records = _state_records(
            ["Operate internationally."],
            "business",
            traceability_index=index,
            approved_architecture_by_id={
                "ARCH-001": {
                    "id": "ARCH-001",
                    "name": "Lead Generation Layer",
                    "status": "APPROVED",
                }
            },
            state_blob_sha=STATE_SHA,
        )

        record = records[0]
        self.assertEqual(record["requirement_id"], "REQ-001")
        self.assertEqual(record["architecture_ids"], ["ARCH-001"])
        self.assertEqual(
            record["architecture_refs"][0]["name"],
            "Lead Generation Layer",
        )
        self.assertEqual(
            record["traceability_status"],
            "ARCHITECTURE_MAPPED_IMPLEMENTATION_TEST_CI_UNVERIFIED",
        )
        self.assertEqual(record["implementation_links"], [])
        self.assertEqual(record["test_links"], [])
        self.assertEqual(record["ci_evidence"], [])

    def test_duplicate_exact_text_is_ambiguous_and_never_guessed(self):
        index = _traceability_index([
            {
                "requirement_id": "REQ-001",
                "requirement": "Same requirement.",
                "architecture_ids": ["ARCH-001"],
            },
            {
                "requirement_id": "REQ-002",
                "requirement": "Same requirement.",
                "architecture_ids": ["ARCH-002"],
            },
        ])

        records = _state_records(
            ["Same requirement."],
            "business",
            traceability_index=index,
            approved_architecture_by_id={},
            state_blob_sha=STATE_SHA,
        )

        self.assertIsNone(records[0]["requirement_id"])
        self.assertEqual(
            records[0]["traceability_status"],
            "UNKNOWN_AMBIGUOUS_TRACEABILITY_MATCH",
        )

    def test_unmapped_requirement_does_not_receive_an_invented_id(self):
        records = _state_records(
            ["New technical requirement."],
            "technical",
            traceability_index=_traceability_index([]),
            approved_architecture_by_id={},
            state_blob_sha=STATE_SHA,
        )

        self.assertIsNone(records[0]["requirement_id"])
        self.assertEqual(
            records[0]["traceability_status"],
            "UNKNOWN_NO_EXACT_TRACEABILITY_MATCH",
        )

    def test_missing_architecture_reference_is_not_promoted(self):
        index = _traceability_index([
            {
                "requirement_id": "REQ-003",
                "requirement": "Unresolved architecture.",
                "architecture_ids": ["ARCH-MISSING"],
            }
        ])

        records = _state_records(
            ["Unresolved architecture."],
            "business",
            traceability_index=index,
            approved_architecture_by_id={},
            state_blob_sha=STATE_SHA,
        )

        self.assertEqual(records[0]["requirement_id"], "REQ-003")
        self.assertEqual(
            records[0]["traceability_status"],
            "PARTIAL_UNRESOLVED_ARCHITECTURE_IDS",
        )
        self.assertEqual(
            records[0]["unresolved_architecture_ids"],
            ["ARCH-MISSING"],
        )


class SessionPackAcceptanceTests(unittest.TestCase):
    def _session_context(self):
        return {
            "status": "AVAILABLE",
            "current_gate": "BACKEND-001",
            "current_task": "BACKEND-001-B4: PostgreSQL integration.",
            "current_subtask": "BACKEND-001-B4",
            "current_subtask_status": "CURRENT",
            "technical_master": {
                "path": "REOS_CONTROL_CENTER/architecture/backend/plans/HOMIO_Backend_Structure",
                "blob_sha": "1" * 40,
                "status": "TRACKED_EXACT_BLOB",
            },
            "task_work_plan": {
                "path": "REOS_CONTROL_CENTER/B4 ka work plan",
                "blob_sha": "2" * 40,
                "status": "TRACKED_EXACT_BLOB",
            },
            "acceptance_criteria": [
                "Migrations have deterministic ordering and integrity checks.",
                "Tenant access is enforced at the persistence boundary.",
            ],
            "completed_subtasks": [
                {"id": "BACKEND-001-B3", "status": "DONE"}
            ],
            "remaining_subtasks": [
                {"id": "BACKEND-001-B4", "status": "CURRENT"},
                {"id": "BACKEND-001-B5", "status": "PENDING"},
            ],
        }

    def test_session_pack_uses_exact_live_state_and_never_authorizes_transition(self):
        external = _build_external_dependencies(self._session_context(), [])

        pack = _build_session_pack(
            _context(),
            self._session_context(),
            test_data={
                "selection": {
                    "status": "UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED",
                    "selected_test_paths": [],
                }
            },
            ci_data={
                "run_evidence": {
                    "observations": [],
                    "status": "PARTIAL_OR_UNKNOWN",
                }
            },
            quality_data={
                "status": "UNKNOWN",
                "external_chatgpt_behavior_acceptance_status": "UNKNOWN",
            },
            external_dependencies=external,
        )

        self.assertEqual(pack["task"]["current_gate"], "BACKEND-001")
        self.assertEqual(pack["task"]["current_subtask"], "BACKEND-001-B4")
        self.assertEqual(pack["source_identity"]["state_json_blob_sha"], STATE_SHA)
        self.assertEqual(pack["resume_mode"], "PARTIAL_RESUME")
        self.assertFalse(pack["authority"]["task_transition_authority"])
        self.assertEqual(
            pack["required_tests"]["status"],
            "UNKNOWN_REQUIRED_INPUTS_NOT_SUPPLIED",
        )
        self.assertNotEqual(pack["resume_mode"], "FAST_RESUME")

    def test_compliance_traceability_keeps_unverified_links_unknown(self):
        requirements = {
            "source_path": "REOS_CONTROL_CENTER/data/state.json",
            "source_blob_sha": STATE_SHA,
            "business": [
                {
                    "requirement_id": "REQ-001",
                    "requirement_text": "Operate internationally.",
                    "source_pointer": "/requirements/business/0",
                    "traceability_status": (
                        "ARCHITECTURE_MAPPED_IMPLEMENTATION_TEST_CI_UNVERIFIED"
                    ),
                    "architecture_ids": ["ARCH-001"],
                    "architecture_refs": [
                        {"id": "ARCH-001", "name": "Lead Generation Layer"}
                    ],
                    "implementation_links": [],
                    "test_links": [],
                    "ci_evidence": [],
                }
            ],
            "technical": [],
        }

        result = _build_compliance_traceability(requirements, None)

        item = result["records"][0]
        self.assertEqual(item["requirement_id"], "REQ-001")
        self.assertEqual(item["implementation"]["status"], "UNKNOWN")
        self.assertEqual(item["tests"]["status"], "UNKNOWN")
        self.assertEqual(item["ci"]["status"], "UNKNOWN")
        self.assertNotEqual(item["status"], "VERIFIED")

    def test_external_dependency_records_never_claim_live_verification(self):
        external = _build_external_dependencies(
            self._session_context(),
            [],
        )

        self.assertTrue(external["records"])
        for item in external["records"]:
            self.assertEqual(item["status"], "UNKNOWN")
            self.assertIsNone(item["last_verified_at"])
            self.assertIsNone(item["evidence_reference"])
            self.assertFalse(item["secret_values_stored"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
