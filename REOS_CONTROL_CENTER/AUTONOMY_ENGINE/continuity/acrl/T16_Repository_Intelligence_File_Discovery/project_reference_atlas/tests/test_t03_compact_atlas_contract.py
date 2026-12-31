
from __future__ import annotations

import importlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


REPOSITORY = "prajaktaranjane80-sketch/Homio"
ATLAS_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"

# Resolve and register the repository root before importing Control Center
# namespace packages. Pytest's Backend CI collection path differs from the
# Atlas workflow's package-local unittest discovery path.
ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "REOS_CONTROL_CENTER/data/state.json").is_file()
    ),
    None,
)

if ROOT is None:
    raise RuntimeError("Canonical HOMIO repository root was not found.")

ROOT_TEXT = str(ROOT)

if ROOT_TEXT not in sys.path:
    sys.path.insert(0, ROOT_TEXT)


import project_reference_atlas as atlas_package

# In package-aware Backend CI discovery, the compatibility name resolves to
# the Atlas package initializer. In package-local unittest discovery it may
# resolve directly to the implementation module. Always patch the actual
# implementation owner, never the package re-export surface.
if hasattr(atlas_package, "__path__"):
    atlas = importlib.import_module(
        f"{atlas_package.__name__}.project_reference_atlas"
    )
else:
    atlas = atlas_package

from REOS_CONTROL_CENTER.context.project_reference_atlas_t03_completion import (
    AtlasT03CompletionError,
    RETRIEVAL_BASELINE,
    check_t03_state,
    extract_session_pack_object,
    validate_retrieval_baseline,
)


def make_t03_state(*, completed: bool = False) -> dict:
    if completed:
        t03_status = "DONE"
        t04_status = "CURRENT"
        current_subtask = "ATLAS-001-T04"
        events = [
            {
                "type": "SUBTASK_COMPLETED",
                "payload": {"id": "ATLAS-001-T03"},
            }
        ]
    else:
        t03_status = "CURRENT"
        t04_status = "PENDING"
        current_subtask = "ATLAS-001-T03"
        events = []

    return {
        "execution": {
            "current_gate": "ATLAS-001",
            "current_subtask": current_subtask,
            "status": "CONTROL_CENTER_DRIVEN",
        },
        "gate_plans": {
            "ATLAS-001": {
                "status": "CURRENT",
                "current_subtask": current_subtask,
                "subtasks": [
                    {"id": "ATLAS-001-T01", "status": "DONE"},
                    {"id": "ATLAS-001-T02", "status": "DONE"},
                    {"id": "ATLAS-001-T03", "status": t03_status},
                    {"id": "ATLAS-001-T04", "status": t04_status},
                ],
                "criteria_state": [
                    {
                        "id": f"ATLAS-001-AC{index:02d}",
                        "status": "PENDING",
                        "evidence": None,
                    }
                    for index in range(1, 17)
                ],
            }
        },
        "events": events,
    }


def walk_mappings(value):
    if isinstance(value, dict):
        yield value

        for child in value.values():
            yield from walk_mappings(child)

    elif isinstance(value, list):
        for child in value:
            yield from walk_mappings(child)


class AtlasT03RetrievalBenchmarkTests(unittest.TestCase):
    def test_real_connected_github_retrieval_baseline_matches_git(self):
        measured = validate_retrieval_baseline()

        self.assertEqual(
            measured["atlas_blob_sha"],
            RETRIEVAL_BASELINE["atlas_blob_sha"],
        )

        self.assertEqual(
            measured["full_read_bytes"],
            RETRIEVAL_BASELINE["full_read_bytes"],
        )

        self.assertEqual(
            measured["targeted_read_bytes"],
            RETRIEVAL_BASELINE["targeted_read_bytes"],
        )

        self.assertEqual(
            measured["session_pack"],
            measured["atlas"]["session_pack"],
        )

    def test_benchmark_is_bound_to_the_exact_measured_publication(self):
        self.assertEqual(
            RETRIEVAL_BASELINE["reader"],
            "Connected ChatGPT GitHub file retrieval",
        )

        self.assertEqual(
            RETRIEVAL_BASELINE["publication_head_sha"],
            "113c0164418e3fb4ecf80b0a6a86d9d8b7181a51",
        )

        self.assertEqual(
            RETRIEVAL_BASELINE["source_commit_sha"],
            "d9600e37b0ec8917de862daece2da715b1100a43",
        )

        self.assertEqual(
            RETRIEVAL_BASELINE["full_to_targeted_ratio"],
            round(
                RETRIEVAL_BASELINE["full_read_bytes"]
                / RETRIEVAL_BASELINE["targeted_read_bytes"],
                1,
            ),
        )

        self.assertEqual(
            RETRIEVAL_BASELINE["targeted_percent_of_full"],
            round(
                RETRIEVAL_BASELINE["targeted_read_bytes"]
                * 100
                / RETRIEVAL_BASELINE["full_read_bytes"],
                4,
            ),
        )

    def test_targeted_session_pack_parser_ignores_outer_comma(self):
        text = (
            '  "session_pack": {\n'
            '    "status": "AVAILABLE",\n'
            '    "task": {"current_subtask": "ATLAS-001-T03"}\n'
            "  },"
        )

        self.assertEqual(
            extract_session_pack_object(text),
            {
                "status": "AVAILABLE",
                "task": {"current_subtask": "ATLAS-001-T03"},
            },
        )

    def test_incomplete_targeted_session_pack_is_rejected(self):
        text = (
            '  "session_pack": {\n'
            '    "status": "AVAILABLE"\n'
        )

        with self.assertRaises(AtlasT03CompletionError):
            extract_session_pack_object(text)


class AtlasT03MigrationAndConsumerCompatibilityTests(unittest.TestCase):
    def test_older_schema_cache_is_invalidated_and_not_reused(self):
        context = SimpleNamespace(
            repository_root=ROOT,
            branch_tip_sha="a" * 40,
        )

        old_payload = json.dumps({
            "repository": REPOSITORY,
            "atlas_schema_version": "1.9.0",
            "ci_evidence": {
                "run_evidence": {
                    "observations": [
                        {
                            "run_id": 123,
                            "run_attempt": 1,
                            "head_sha": "b" * 40,
                        }
                    ]
                }
            },
        }).encode("utf-8")

        with patch.object(
            atlas,
            "_git_text",
            return_value="c" * 40,
        ):
            with patch.object(
                atlas,
                "_read_exact_blob",
                return_value=old_payload,
            ):
                self.assertIsNone(
                    atlas._previous_atlas(context)
                )

                self.assertEqual(
                    atlas._previous_atlas_run_observations(context),
                    [],
                )

    def test_legacy_top_level_reader_views_remain_available(self):
        measured = validate_retrieval_baseline()
        payload = measured["atlas"]

        stable_views = (
            "session_pack",
            "inventory",
            "ownership",
            "architecture",
            "requirements",
            "symbols",
            "relationships",
            "dependency_impact",
            "workflow_graph",
            "test_map",
            "compliance_traceability",
            "engineering_quality",
            "verified_knowledge",
            "research_memory",
            "ci_evidence",
            "failure_memory",
            "delivery_verification",
            "evidence_freshness",
            "external_dependencies",
            "change_history",
            "modules",
        )

        for key in stable_views:
            with self.subTest(key=key):
                self.assertIn(key, payload)

        self.assertIsInstance(payload["session_pack"], dict)
        self.assertIsInstance(payload["inventory"]["entries"], list)

    def test_compact_module_references_resolve_to_canonical_modules(self):
        measured = validate_retrieval_baseline()
        payload = measured["atlas"]

        modules = {
            item["module"]: item
            for item in payload["modules"]
        }

        references = [
            node["canonical_module_record_ref"]
            for node in walk_mappings(payload)
            if isinstance(
                node.get("canonical_module_record_ref"),
                str,
            )
        ]

        self.assertTrue(references)

        for name in references:
            with self.subTest(module=name):
                self.assertIn(name, modules)

                module = modules[name]

                if name == "repository_intelligence":
                    self.assertEqual(module["records"], [])
                    self.assertEqual(
                        module["canonical_records_ref"],
                        "inventory.entries",
                    )
                else:
                    self.assertTrue(module["records"])

    def test_full_module_payload_is_not_duplicated_in_legacy_sections(self):
        measured = validate_retrieval_baseline()
        payload = measured["atlas"]

        canonical_records = []

        for module in payload["modules"]:
            for record in module.get("records", []):
                canonical_records.append(
                    json.dumps(
                        record,
                        sort_keys=True,
                        ensure_ascii=False,
                        separators=(",", ":"),
                        allow_nan=False,
                    )
                )

        self.assertEqual(
            len(canonical_records),
            len(set(canonical_records)),
        )

        for key, section in payload.items():
            if key == "modules":
                continue

            serialized_section = json.dumps(
                section,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

            for signature in canonical_records:
                with self.subTest(section=key):
                    self.assertNotIn(signature, serialized_section)

    def test_unknown_module_or_external_status_keeps_atlas_partial(self):
        measured = validate_retrieval_baseline()
        payload = measured["atlas"]

        module_statuses = payload["provenance"]["module_statuses"]

        has_unverified_module = any(
            value != "CURRENT"
            for value in module_statuses.values()
        )

        has_unverified_external = (
            payload["external_dependencies"]["status"] != "CURRENT"
        )

        if has_unverified_module or has_unverified_external:
            self.assertEqual(payload["status"], "PARTIAL")


class AtlasT03ControlCenterGuardTests(unittest.TestCase):
    def test_current_t03_state_is_accepted(self):
        check_t03_state(make_t03_state())

    def test_completed_t03_advances_only_to_t04(self):
        check_t03_state(
            make_t03_state(completed=True),
            completed=True,
        )

    def test_t03_cannot_complete_before_t01_and_t02(self):
        state = make_t03_state()
        state["gate_plans"]["ATLAS-001"]["subtasks"][1][
            "status"
        ] = "CURRENT"

        with self.assertRaises(AtlasT03CompletionError):
            check_t03_state(state)

    def test_t04_cannot_be_activated_before_t03_completion(self):
        state = make_t03_state()
        state["gate_plans"]["ATLAS-001"]["subtasks"][3][
            "status"
        ] = "CURRENT"

        with self.assertRaises(AtlasT03CompletionError):
            check_t03_state(state)

    def test_missing_t03_completion_event_is_rejected(self):
        state = make_t03_state(completed=True)
        state["events"] = []

        with self.assertRaises(AtlasT03CompletionError):
            check_t03_state(state, completed=True)

    def test_gate_level_acceptance_criteria_must_remain_pending(self):
        state = make_t03_state()
        state["gate_plans"]["ATLAS-001"]["criteria_state"][0][
            "status"
        ] = "VERIFIED"

        with self.assertRaises(AtlasT03CompletionError):
            check_t03_state(state)

    def test_wrong_current_subtask_is_rejected(self):
        state = make_t03_state()
        state["execution"]["current_subtask"] = "ATLAS-001-T04"

        with self.assertRaises(AtlasT03CompletionError):
            check_t03_state(state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
