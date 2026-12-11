from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from intelligence.architecture_intelligence import (
    build_architecture_intelligence,
)
from intelligence.contract_intelligence import (
    build_contract_intelligence,
)
from intelligence.contracts import AtlasContext
from intelligence.dependency_intelligence import (
    build_dependency_intelligence,
)
from intelligence.ownership_intelligence import (
    build_ownership_intelligence,
)
from intelligence.quality_intelligence import (
    build_quality_intelligence,
)

T16_CONTRACT_DIRECTORY = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/contracts"
)


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=root,
        text=True,
    ).strip()


class AtlasAdapterIntegrationTests(unittest.TestCase):
    def _create_repository(self, root: Path) -> None:
        _git(root, "init", "-b", "reos-development")
        _git(root, "config", "user.name", "Atlas Test")
        _git(root, "config", "user.email", "atlas-test@example.invalid")

        state_dir = root / "REOS_CONTROL_CENTER" / "data"
        state_dir.mkdir(parents=True)

        state = {
            "architecture": {
                "approved": [
                    {
                        "id": "ARCH-1",
                        "name": "Approved architecture",
                    }
                ],
                "pending": [],
                "locked": True,
            },
            "requirements": {
                "business": [
                    {
                        "id": "BUS-1",
                        "text": "Capture and route leads",
                    }
                ],
                "technical": [
                    "Retain auditable state transitions",
                ],
            },
        }

        (state_dir / "state.json").write_text(
            json.dumps(state),
            encoding="utf-8",
        )

        entrypoint = """ACRL_OWNER_ROUTING = {
    "bootstrap": "acrl_t07",
    "resume_and_repository_context": "acrl_t14",
    "operator_autonomy": "acrl_t15",
    "execution_authorization": "acrl_t18",
    "commit_and_checkpoint": "acrl_t22",
    "bounded_execution_loop_control": "acrl_t26",
    "dependency_aware_scheduling": "acrl_t27",
}

def startup_instructions():
    return {}
"""
        (
            root
            / "REOS_CONTROL_CENTER"
            / "AI_AGENT_ENTRYPOINT.py"
        ).write_text(entrypoint, encoding="utf-8")

        architecture_dir = root / "REOS_CONTROL_CENTER" / "architecture"
        architecture_dir.mkdir(parents=True)

        (architecture_dir / "MASTER.md").write_text(
            "# Architecture\n"
            "See `../data/state.json` for canonical state.\n",
            encoding="utf-8",
        )

        acrl_root = (
            root
            / "REOS_CONTROL_CENTER"
            / "AUTONOMY_ENGINE"
            / "continuity"
            / "acrl"
        )

        for owner_dir in (
            "T07_New_Chat_Bootstrap",
            "T14_Repository_Intelligence_Context",
            "T14_Full_Regression",
            "T15_AI_Operator_Autonomy",
            "T18_Safe_Execution_Authorization_Guard",
            "T19_Unregistered_Physical_Owner",
            "T22_Commit_Execution_Checkpoint_Coordination",
            "T26_Autonomous_Execution_Loop_Controller",
            "T27_Dependency_Aware_Work_Scheduler",
        ):
            directory = acrl_root / owner_dir
            directory.mkdir(parents=True)

            (directory / "__init__.py").write_text(
                '"""Tracked package boundary."""\n',
                encoding="utf-8",
            )
            (directory / "owner.py").write_text(
                "OWNER_PRESENT = True\n",
                encoding="utf-8",
            )

        _git(root, "add", "-A")
        _git(root, "commit", "-m", "Create synthetic Atlas fixture")

    def _context(self, root: Path) -> AtlasContext:
        raw_tree = subprocess.check_output(
            [
                "git",
                "ls-tree",
                "-r",
                "-z",
                "--full-tree",
                "HEAD",
            ],
            cwd=root,
        )

        entries: list[dict[str, Any]] = []

        for raw_entry in raw_tree.split(b"\0"):
            if not raw_entry:
                continue

            header, raw_path = raw_entry.split(b"\t", 1)
            mode, object_type, object_sha = (
                header.decode("ascii").split(" ")
            )
            path = raw_path.decode("utf-8")

            size = int(
                subprocess.check_output(
                    ["git", "cat-file", "-s", object_sha],
                    cwd=root,
                    text=True,
                )
            )

            entries.append({
                "path": path,
                "mode": mode,
                "object_type": object_type,
                "object_sha": object_sha,
                "byte_size": size,
                "source_kind": (
                    "PYTHON" if path.endswith(".py") else "DOCUMENTATION"
                ),
            })

        state_entry = next(
            item
            for item in entries
            if item["path"] == "REOS_CONTROL_CENTER/data/state.json"
        )
        entrypoint_entry = next(
            item
            for item in entries
            if item["path"] == "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
        )

        head_sha = _git(root, "rev-parse", "HEAD")
        tree_sha = _git(root, "rev-parse", "HEAD^{tree}")

        snapshot = SimpleNamespace(
            modules=(
                SimpleNamespace(
                    module_name="fixture.alpha",
                    relative_path="fixture/alpha.py",
                    imports=("fixture.beta", "os"),
                    parse_valid=True,
                ),
                SimpleNamespace(
                    module_name="fixture.beta",
                    relative_path="fixture/beta.py",
                    imports=(),
                    parse_valid=True,
                ),
            )
        )

        return AtlasContext(
            repository_root=root,
            repository="prajaktaranjane80-sketch/Homio",
            branch="reos-development",
            branch_tip_sha=head_sha,
            source_commit_sha=head_sha,
            source_tree_sha=tree_sha,
            state_blob_sha=state_entry["object_sha"],
            entrypoint_blob_sha=entrypoint_entry["object_sha"],
            plan_blob_sha=None,
            tracked_entries=tuple(entries),
            t16_snapshot=snapshot,
        )

    def test_architecture_resolves_exact_blobs_and_does_not_invent_ids(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            result = build_architecture_intelligence(
                self._context(root)
            )

        self.assertEqual(result.module, "architecture_intelligence")

        requirements = result.records[0]["requirements"]
        self.assertEqual(
            requirements["business"][0]["requirement_id"],
            "BUS-1",
        )
        self.assertIsNone(
            requirements["technical"][0]["requirement_id"]
        )

        resolved = result.records[0]["documentation_references"]["tracked"]
        self.assertTrue(any(
            item["target_path"] == "REOS_CONTROL_CENTER/data/state.json"
            for item in resolved
        ))

    def test_owner_reconciliation_keeps_both_t14_owners_distinct(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            result = build_ownership_intelligence(
                self._context(root)
            )

        owners = result.records[0]["owners"]
        t14_owners = [
            item for item in owners
            if item["family"] == "T14"
        ]

        self.assertEqual(len(t14_owners), 2)
        self.assertNotEqual(
            t14_owners[0]["owner_directory"],
            t14_owners[1]["owner_directory"],
        )

        context_owner = next(
            item for item in t14_owners
            if item["directory_name"] == "T14_Repository_Intelligence_Context"
        )
        regression_owner = next(
            item for item in t14_owners
            if item["directory_name"] == "T14_Full_Regression"
        )

        self.assertNotEqual(
            context_owner["directory_identity"],
            regression_owner["directory_identity"],
        )
        self.assertEqual(
            context_owner["entrypoint_registration_status"],
            "AMBIGUOUS_OWNER_DIRECTORY_MATCH",
        )
        self.assertEqual(
            regression_owner["entrypoint_registration_status"],
            "AMBIGUOUS_OWNER_DIRECTORY_MATCH",
        )

        data = result.records[0]
        route_reconciliation = data["entrypoint_route_directory_reconciliation"]
        t14_route = next(
            item for item in route_reconciliation["routes"]
            if item["route_key"] == "resume_and_repository_context"
        )
        self.assertEqual(
            t14_route["binding_status"],
            "AMBIGUOUS_OWNER_DIRECTORY_MATCH",
        )
        self.assertEqual(t14_route["candidate_owner_directories"], [
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T14_Full_Regression",
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T14_Repository_Intelligence_Context",
        ])
        self.assertIsNone(t14_route["matched_owner_directory"])
        self.assertEqual(data["registered_route_count"], 7)
        self.assertEqual(data["discovered_owner_directory_count"], 9)
        self.assertEqual(data["exact_entrypoint_registrations"], 6)
        self.assertEqual(data["ambiguous_entrypoint_registrations"], 1)
        self.assertEqual(data["unregistered_owner_directory_count"], 1)
        self.assertTrue(
            data["physical_directory_ownership_independent_of_route_registration"]
        )

        for route_key in (
            "operator_autonomy",
            "execution_authorization",
            "commit_and_checkpoint",
            "bounded_execution_loop_control",
            "dependency_aware_scheduling",
        ):
            with self.subTest(route=route_key):
                route = next(
                    item for item in route_reconciliation["routes"]
                    if item["route_key"] == route_key
                )
                self.assertEqual(route["binding_status"], "EXACT")

        inventory_records = data["inventory_reconciliation"]["records"]
        for directory_name in (
            "T14_Repository_Intelligence_Context",
            "T14_Full_Regression",
        ):
            owner_file = next(
                item for item in inventory_records
                if item["path"].endswith(directory_name + "/owner.py")
            )
            self.assertEqual(owner_file["ownership_status"], "RESOLVED")
            self.assertEqual(
                owner_file["owner"]["entrypoint_registration_status"],
                "AMBIGUOUS_OWNER_DIRECTORY_MATCH",
            )

        unregistered_owner_file = next(
            item for item in inventory_records
            if item["path"].endswith(
                "T19_Unregistered_Physical_Owner/owner.py"
            )
        )
        self.assertEqual(
            unregistered_owner_file["ownership_status"],
            "RESOLVED",
        )
        self.assertEqual(
            unregistered_owner_file["owner"]["entrypoint_registration_status"],
            "NOT_DECLARED_BY_ACRL_OWNER_ROUTING",
        )
        self.assertIn(
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T19_Unregistered_Physical_Owner",
            route_reconciliation["unregistered_owner_directories"],
        )

    def test_owner_reconciliation_rejects_invalid_git_mode_even_when_claim_matches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            context = self._context(root)
            owner_path = (
                "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
                "T07_New_Chat_Bootstrap/owner.py"
            )
            malformed_entries = tuple(
                {
                    **entry,
                    "mode": "100777",
                }
                if entry["path"] == owner_path
                else entry
                for entry in context.tracked_entries
            )
            context = replace(
                context,
                tracked_entries=malformed_entries,
            )

            result = build_ownership_intelligence(context)

        inventory = result.records[0]["inventory_reconciliation"]
        owner_record = next(
            item
            for item in inventory["records"]
            if item["path"] == owner_path
        )

        self.assertEqual(owner_record["ownership_status"], "UNRESOLVED")
        self.assertIsNone(owner_record["owner"])
        self.assertIn(
            "INVALID_GIT_MODE_OR_OBJECT_TYPE",
            owner_record["reason_codes"],
        )
        self.assertEqual(inventory["invalid_provenance_count"], 1)
        self.assertGreater(inventory["unresolved_count"], 0)

    def test_quality_adapter_never_claims_external_behavior_acceptance(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            result = build_quality_intelligence(
                self._context(root)
            )

        self.assertEqual(result.status.value, "UNKNOWN")
        self.assertEqual(
            result.records[0]["behavior_acceptance"][
                "external_chatgpt_behavior_acceptance_status"
            ],
            "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN",
        )

    def test_dependency_adapter_reuses_supplied_t16_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            fixture = root / "fixture"
            fixture.mkdir()

            (fixture / "alpha.py").write_text(
                "import fixture.beta\n",
                encoding="utf-8",
            )
            (fixture / "beta.py").write_text(
                "VALUE = 1\n",
                encoding="utf-8",
            )

            _git(root, "add", "-A")
            _git(root, "commit", "-m", "Add fixture modules")

            result = build_dependency_intelligence(
                self._context(root)
            )

        dependency_graph = result.records[0]["dependency_graph"]

        self.assertEqual(dependency_graph["module_count"], 2)
        self.assertTrue(any(
            edge["target_path"] == "fixture/beta.py"
            for edge in dependency_graph["resolved_static_import_edges"]
        ))
        self.assertFalse(
            dependency_graph["runtime_call_graph_proven"]
        )

    def test_contract_adapter_does_not_parse_system_contract_as_module_graph(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            contract_dir = root / T16_CONTRACT_DIRECTORY
            contract_dir.mkdir(parents=True)

            # This represents the tracked ACRL system-level contract shape.
            # It intentionally has no MicroModuleContract identity fields.
            system_contract = {
                "contract_version": "1.0",
                "system_id": "REOS-ACRL",
                "system_name": "Autonomous Continuity and Recovery Layer",
                "status": "ACTIVE",
                "owner": "REOS_CONTROL_CENTER",
                "modules": {
                    "identity_rule": (
                        "Each ACRL micro-module must have a unique module_id."
                    ),
                },
            }

            (contract_dir / "acrl.contract.json").write_text(
                json.dumps(system_contract, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            _git(root, "add", "-A")
            _git(root, "commit", "-m", "Add system-level ACRL contract fixture")

            result = build_contract_intelligence(
                self._context(root)
            )

        self.assertEqual(result.module, "contract_intelligence")
        self.assertEqual(result.status.value, "UNKNOWN")
        self.assertEqual(result.errors, ())

        record = result.records[0]
        self.assertEqual(
            record["status"],
            "UNKNOWN_NO_MICROMODULE_CONTRACT_INPUTS",
        )
        self.assertFalse(record["graph_reader_invoked"])

        reconciliation = record["reconciliation"]
        self.assertEqual(
            reconciliation["tracked_contract_file_count"],
            1,
        )
        self.assertEqual(
            reconciliation["module_contract_input_count"],
            0,
        )
        self.assertEqual(
            reconciliation["graph_contract_count"],
            0,
        )
        self.assertEqual(
            reconciliation["excluded_non_module_contract_paths"],
            [T16_CONTRACT_DIRECTORY + "/acrl.contract.json"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
