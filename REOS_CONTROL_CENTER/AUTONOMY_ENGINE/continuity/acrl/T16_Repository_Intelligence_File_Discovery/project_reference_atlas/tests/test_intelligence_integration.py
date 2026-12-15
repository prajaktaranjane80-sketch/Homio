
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
from unittest.mock import patch

from intelligence.change_impact_intelligence import (
    build_change_impact_intelligence,
    _build_t17_source_path_bindings,
    _is_recoverable_t17_case_normalization_mismatch,
    _T17PathIdentityAmbiguity,
    _T17PathIdentityError,
)

T16_CONTRACT_DIRECTORY = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/contracts"
)

ACRL_ROOT = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"
)

ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=root,
        text=True,
    ).strip()


class T17SourcePathIdentityTests(unittest.TestCase):
    """T17 lower-case identities must remain bound to exact Git paths."""

    @staticmethod
    def _normalize(path: str) -> str:
        normalized = path.replace("\\", "/").strip()
        while "//" in normalized:
            normalized = normalized.replace("//", "/")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        return normalized.lower()

    @staticmethod
    def _entry(path: str, sha: str) -> dict[str, str]:
        return {
            "path": path,
            "mode": "100644",
            "object_type": "blob",
            "object_sha": sha,
        }

    def test_unique_lowercase_t17_path_binds_to_exact_uppercase_git_path(self):
        git_path = (
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T02_Architecture_Lock/architecture_lock.py"
        )
        blob_sha = "a" * 40

        result = _build_t17_source_path_bindings(
            tracked_entries=(self._entry(git_path, blob_sha),),
            changed_paths=(git_path,),
            report_paths=(git_path.lower(),),
            path_blob_shas={git_path: blob_sha},
            normalize_path=self._normalize,
            report_ready_for_handoff=True,
            impact_paths=(git_path.lower(),),
            dependency_paths=(git_path.lower(),),
        )

        self.assertEqual(
            result["status"],
            "CASE_NORMALIZED_UNIQUE",
        )
        self.assertEqual(
            result["changed_path_bindings"],
            [{
                "git_path": git_path,
                "t17_path": git_path.lower(),
                "blob_sha": blob_sha,
            }],
        )
        self.assertEqual(
            result["impact_path_bindings"][0]["git_path"],
            git_path,
        )

    def test_exact_lowercase_path_is_preserved_without_recovery(self):
        git_path = "src/module.py"
        blob_sha = "b" * 40

        result = _build_t17_source_path_bindings(
            tracked_entries=(self._entry(git_path, blob_sha),),
            changed_paths=(git_path,),
            report_paths=(git_path,),
            path_blob_shas={git_path: blob_sha},
            normalize_path=self._normalize,
        )

        self.assertEqual(result["status"], "EXACT")
        self.assertEqual(
            result["changed_path_bindings"][0]["git_path"],
            git_path,
        )

    def test_case_normalized_git_path_collision_is_rejected(self):
        upper_path = "src/Module.py"
        lower_path = "src/module.py"

        with self.assertRaises(_T17PathIdentityAmbiguity):
            _build_t17_source_path_bindings(
                tracked_entries=(
                    self._entry(upper_path, "c" * 40),
                    self._entry(lower_path, "d" * 40),
                ),
                changed_paths=(upper_path,),
                report_paths=(lower_path,),
                path_blob_shas={upper_path: "c" * 40},
                normalize_path=self._normalize,
            )

    def test_report_path_must_match_the_normalized_git_delta(self):
        git_path = "src/Module.py"

        with self.assertRaises(_T17PathIdentityError):
            _build_t17_source_path_bindings(
                tracked_entries=(self._entry(git_path, "e" * 40),),
                changed_paths=(git_path,),
                report_paths=("src/not-the-changed-file.py",),
                path_blob_shas={git_path: "e" * 40},
                normalize_path=self._normalize,
            )

    def test_exact_git_blob_sha_must_match_source_delta_provenance(self):
        git_path = "src/Module.py"

        with self.assertRaises(_T17PathIdentityError):
            _build_t17_source_path_bindings(
                tracked_entries=(self._entry(git_path, "f" * 40),),
                changed_paths=(git_path,),
                report_paths=(git_path.lower(),),
                path_blob_shas={git_path: "0" * 40},
                normalize_path=self._normalize,
            )

    def test_only_the_exact_known_malformed_case_mismatch_is_recoverable(self):
        known_error = (
            "T17: ValueError: T17 changed-path identity differs from the exact Git delta."
        )

        self.assertTrue(
            _is_recoverable_t17_case_normalization_mismatch(
                (known_error,),
                "MALFORMED",
            )
        )
        self.assertFalse(
            _is_recoverable_t17_case_normalization_mismatch(
                ("T17: ValueError: unrelated malformed report",),
                "MALFORMED",
            )
        )
        self.assertFalse(
            _is_recoverable_t17_case_normalization_mismatch(
                (known_error,),
                "FAILED",
            )
        )
        self.assertFalse(
            _is_recoverable_t17_case_normalization_mismatch(
                (known_error, known_error),
                "MALFORMED",
            )
        )

    def test_adapter_recovers_only_validated_case_normalization_mismatch(self):
        git_path = (
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T02_Architecture_Lock/architecture_lock.py"
        )
        blob_sha = "9" * 40
        source_commit = "8" * 40

        class Report:
            changed_paths = (git_path.lower(),)
            impacts = (SimpleNamespace(relative_path=git_path.lower()),)
            dependency_impacts = ()
            fingerprint = "7" * 64
            ready_for_handoff = True
            state_mutated = False
            execution_authorized = False
            decision = SimpleNamespace(value="ANALYZE")

            def to_dict(self):
                return {
                    "changed_paths": list(self.changed_paths),
                    "fingerprint": self.fingerprint,
                    "ready_for_handoff": self.ready_for_handoff,
                }

        class Analyzer:
            def __init__(self, repository_root):
                self.repository_root = repository_root

            def validate_report(self, report):
                self.asserted_report = report

        class Delta:
            status = "CURRENT"
            changed_paths = (git_path,)
            deleted_paths = ()
            previous_source_commit_sha = "6" * 40
            current_source_commit_sha = source_commit
            path_blob_shas = {git_path: blob_sha}

            def to_dict(self):
                return {
                    "status": self.status,
                    "previous_source_commit_sha": self.previous_source_commit_sha,
                    "current_source_commit_sha": self.current_source_commit_sha,
                    "changed_paths": list(self.changed_paths),
                    "deleted_paths": [],
                    "path_blob_shas": dict(self.path_blob_shas),
                }

        class OwnerOutcome:
            def __init__(self, owner, status):
                self.owner = owner
                self.status = status

            def to_dict(self):
                return {
                    "owner": self.owner,
                    "status": self.status,
                }

        class T17Owner:
            ChangeImpactReport = Report
            ChangeImpactAnalyzer = Analyzer
            normalize_repository_path = staticmethod(T17SourcePathIdentityTests._normalize)

        report = Report()
        change_context = SimpleNamespace(
            source_delta=Delta(),
            t17_report=report,
            t19_plan=SimpleNamespace(
                decision=SimpleNamespace(value="SELECT")
            ),
            errors=(
                "T17: ValueError: T17 changed-path identity differs from the exact Git delta.",
            ),
        )
        bundle = SimpleNamespace(
            change_test_context=change_context,
            state_context=SimpleNamespace(
                owners=SimpleNamespace(t17=T17Owner)
            ),
            owner_outcomes={
                owner: OwnerOutcome(
                    owner,
                    "MALFORMED" if owner == "T17" else "CURRENT",
                )
                for owner in ("T16", "T17", "T19", "T23", "T07", "T14", "T24")
            },
        )
        context = SimpleNamespace(
            repository_root=Path("."),
            repository="prajaktaranjane80-sketch/Homio",
            branch="reos-development",
            branch_tip_sha=source_commit,
            source_commit_sha=source_commit,
            source_tree_sha="5" * 40,
            source_snapshot_fingerprint="4" * 64,
            tracked_entries=(self._entry(git_path, blob_sha),),
        )

        with patch(
            "intelligence.change_impact_intelligence.build_integration_bundle",
            return_value=bundle,
        ), patch(
            "intelligence.change_impact_intelligence.source_references",
            return_value=(),
        ):
            result = build_change_impact_intelligence(context)

        record = result.records[0]
        self.assertEqual(result.status.value, "CURRENT")
        self.assertEqual(
            record["reported_owner_outcome"]["status"],
            "MALFORMED",
        )
        self.assertEqual(
            record["effective_owner_outcome"]["status"],
            "CURRENT",
        )
        self.assertTrue(record["t17_case_normalization_recovered"])
        self.assertTrue(record["t19_engine_invoked"])
        self.assertEqual(
            record["source_identity_reconciliation"]["source_commit_sha"],
            source_commit,
        )


class AtlasAdapterIntegrationTests(unittest.TestCase):

    def _document_registry_fixture(self) -> dict[str, dict[str, str]]:
        """Build explicit physical path references for the fixture owners."""
        return {
            "acrl_t07": {
                "path": (
                    ACRL_ROOT
                    + "/T07_New_Chat_Bootstrap/new_chat_bootstrap.py"
                ),
            },
            "acrl_t14": {
                "path": (
                    ACRL_ROOT
                    + "/T14_Repository_Intelligence_Context"
                ),
            },
            "acrl_t14_full_regression": {
                "path": ACRL_ROOT + "/T14_Full_Regression",
            },
            "acrl_t15": {
                "path": ACRL_ROOT + "/T15_AI_Operator_Autonomy",
            },
            "acrl_t18": {
                "path": (
                    ACRL_ROOT
                    + "/T18_Safe_Execution_Authorization_Guard"
                ),
            },
            "acrl_t22": {
                "path": (
                    ACRL_ROOT
                    + "/T22_Commit_Execution_Checkpoint_Coordination"
                ),
            },
            "acrl_t26": {
                "path": (
                    ACRL_ROOT
                    + "/T26_Autonomous_Execution_Loop_Controller"
                ),
            },
            "acrl_t27": {
                "path": (
                    ACRL_ROOT
                    + "/T27_Dependency_Aware_Work_Scheduler"
                ),
            },
        }

    def _entrypoint_source(self) -> str:
        """Create the same two existing registry owners used by production."""
        routes = {
            "bootstrap": "acrl_t07",
            "resume_and_repository_context": "acrl_t14",
            "operator_autonomy": "acrl_t15",
            "execution_authorization": "acrl_t18",
            "commit_and_checkpoint": "acrl_t22",
            "bounded_execution_loop_control": "acrl_t26",
            "dependency_aware_scheduling": "acrl_t27",
        }

        document_registry = self._document_registry_fixture()

        return (
            "ACRL_OWNER_ROUTING = "
            + json.dumps(routes, indent=4)
            + "\n\nDOCUMENT_REGISTRY = "
            + json.dumps(document_registry, indent=4)
            + "\n\ndef startup_instructions():\n"
            + "    return {}\n"
        )

    def _create_repository(self, root: Path) -> None:
        _git(root, "init", "-b", "reos-development")
        _git(root, "config", "user.name", "Atlas Test")
        _git(
            root,
            "config",
            "user.email",
            "atlas-test@example.invalid",
        )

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

        entrypoint = self._entrypoint_source()

        (
            root
            / "REOS_CONTROL_CENTER"
            / "AI_AGENT_ENTRYPOINT.py"
        ).write_text(
            entrypoint,
            encoding="utf-8",
        )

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

        owner_directories = (
            "T07_New_Chat_Bootstrap",
            "T14_Repository_Intelligence_Context",
            "T14_Full_Regression",
            "T15_AI_Operator_Autonomy",
            "T18_Safe_Execution_Authorization_Guard",
            "T19_Unregistered_Physical_Owner",
            "T22_Commit_Execution_Checkpoint_Coordination",
            "T26_Autonomous_Execution_Loop_Controller",
            "T27_Dependency_Aware_Work_Scheduler",
        )

        for owner_dir in owner_directories:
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

            if owner_dir == "T07_New_Chat_Bootstrap":
                (directory / "new_chat_bootstrap.py").write_text(
                    "BOOTSTRAP_OWNER = True\n",
                    encoding="utf-8",
                )

        _git(root, "add", "-A")
        _git(root, "commit", "-m", "Create synthetic Atlas fixture")

    def _context(self, root: Path) -> AtlasContext:
        """Build context from the exact Git HEAD, independently of checkout mode.

        This helper is used by ownership tests. It deliberately reads the
        immutable Git tree rather than asking repository_intelligence to
        validate the symbolic branch. The publisher and backend workflows
        perform their own exact repository/branch/ancestry validation.

        This allows the same ownership regression test to execute when
        GitHub Actions checks out a named branch or an exact detached commit.
        """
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
                "category": (
                    "CODE" if path.endswith(".py") else "DOCUMENT"
                ),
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
            if item["path"] == ENTRYPOINT_PATH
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

        self.assertEqual(
            result.module,
            "architecture_intelligence",
        )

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

    def test_owner_reconciliation_binds_t14_to_exact_document_registry_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            result = build_ownership_intelligence(
                self._context(root)
            )

        data = result.records[0]
        owners = data["owners"]

        t14_owners = [
            item for item in owners
            if item["family"] == "T14"
        ]

        self.assertEqual(len(t14_owners), 2)

        context_owner = next(
            item for item in t14_owners
            if item["directory_name"]
            == "T14_Repository_Intelligence_Context"
        )

        regression_owner = next(
            item for item in t14_owners
            if item["directory_name"] == "T14_Full_Regression"
        )

        self.assertNotEqual(
            context_owner["owner_directory"],
            regression_owner["owner_directory"],
        )

        self.assertEqual(
            context_owner["entrypoint_registration_status"],
            "EXACT",
        )

        self.assertEqual(
            regression_owner["entrypoint_registration_status"],
            "NOT_DECLARED_BY_ACRL_OWNER_ROUTING",
        )

        route_reconciliation = (
            data["entrypoint_route_directory_reconciliation"]
        )

        t14_route = next(
            item
            for item in route_reconciliation["routes"]
            if item["route_key"] == "resume_and_repository_context"
        )

        expected_context_directory = (
            ACRL_ROOT + "/T14_Repository_Intelligence_Context"
        )

        self.assertEqual(
            t14_route["binding_status"],
            "EXACT",
        )

        self.assertEqual(
            t14_route["candidate_owner_directories"],
            [expected_context_directory],
        )

        self.assertEqual(
            t14_route["matched_owner_directory"],
            expected_context_directory,
        )

        self.assertEqual(
            t14_route["document_registry_path"],
            expected_context_directory,
        )

        self.assertEqual(
            data["registered_route_count"],
            7,
        )

        self.assertEqual(
            data["exact_entrypoint_registrations"],
            7,
        )

        self.assertEqual(
            data["ambiguous_entrypoint_registrations"],
            0,
        )

        self.assertEqual(
            data["document_registry_reference_error_count"],
            0,
        )

        self.assertTrue(
            data["document_registry_path_bindings_complete"]
        )

        self.assertEqual(
            route_reconciliation["document_registry_status"],
            "STATIC_ENTRIES_RESOLVED",
        )

        self.assertTrue(
            route_reconciliation["document_registry_path_bindings_complete"]
        )

        self.assertTrue(
            route_reconciliation["document_registry_paths_are_source_bound"]
        )

        self.assertTrue(
            data["physical_directory_ownership_independent_of_route_registration"]
        )

        self.assertTrue(
            data["t14_context_and_full_regression_distinct"]
        )

        self.assertEqual(
            data["unregistered_owner_directory_count"],
            2,
        )

        inventory_records = data["inventory_reconciliation"]["records"]

        context_file = next(
            item
            for item in inventory_records
            if item["path"].endswith(
                "T14_Repository_Intelligence_Context/owner.py"
            )
        )

        regression_file = next(
            item
            for item in inventory_records
            if item["path"].endswith(
                "T14_Full_Regression/owner.py"
            )
        )

        self.assertEqual(
            context_file["ownership_status"],
            "RESOLVED",
        )

        self.assertEqual(
            context_file["owner"]["entrypoint_registration_status"],
            "EXACT",
        )

        self.assertEqual(
            regression_file["ownership_status"],
            "RESOLVED",
        )

        self.assertEqual(
            regression_file["owner"]["entrypoint_registration_status"],
            "NOT_DECLARED_BY_ACRL_OWNER_ROUTING",
        )

        unregistered_owner_file = next(
            item
            for item in inventory_records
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
            ACRL_ROOT + "/T14_Full_Regression",
            route_reconciliation["unregistered_owner_directories"],
        )

        self.assertIn(
            ACRL_ROOT + "/T19_Unregistered_Physical_Owner",
            route_reconciliation["unregistered_owner_directories"],
        )

    def test_wrong_document_registry_path_fails_closed_without_family_guessing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            entrypoint_file = root / ENTRYPOINT_PATH
            source = entrypoint_file.read_text(encoding="utf-8")

            source = source.replace(
                (
                    '"path": "'
                    + ACRL_ROOT
                    + '/T14_Repository_Intelligence_Context"'
                ),
                (
                    '"path": "'
                    + ACRL_ROOT
                    + '/T14_Not_Tracked"'
                ),
            )

            entrypoint_file.write_text(
                source,
                encoding="utf-8",
            )

            _git(root, "add", ENTRYPOINT_PATH)
            _git(
                root,
                "commit",
                "-m",
                "Introduce an invalid Document Registry path",
            )

            result = build_ownership_intelligence(
                self._context(root)
            )

        data = result.records[0]
        reconciliation = (
            data["entrypoint_route_directory_reconciliation"]
        )

        t14_route = next(
            item
            for item in reconciliation["routes"]
            if item["route_key"] == "resume_and_repository_context"
        )

        self.assertEqual(
            t14_route["binding_status"],
            "DOCUMENT_REGISTRY_PATH_NOT_TRACKED",
        )

        self.assertEqual(
            t14_route["candidate_owner_directories"],
            [],
        )

        self.assertIsNone(
            t14_route["matched_owner_directory"]
        )

        self.assertEqual(
            data["exact_entrypoint_registrations"],
            6,
        )

        self.assertEqual(
            data["ambiguous_entrypoint_registrations"],
            0,
        )

        self.assertEqual(
            data["document_registry_path_not_tracked_count"],
            1,
        )

        self.assertEqual(
            data["document_registry_reference_error_count"],
            1,
        )

        self.assertFalse(
            data["document_registry_path_bindings_complete"]
        )

        self.assertEqual(
            reconciliation["status"],
            "PARTIAL",
        )

        # Physical owner records belong to data["owners"]. The route summary
        # intentionally contains routes and route metrics, not a duplicate
        # copy of the physical owner directory registry.
        t14_directories = [
            item
            for item in data["owners"]
            if item["family"] == "T14"
        ]

        self.assertEqual(len(t14_directories), 2)

        self.assertTrue(all(
            item["entrypoint_registration_status"]
            == "ROUTE_DIRECTORY_NOT_RESOLVED"
            for item in t14_directories
        ))
        self.assertTrue(all(
            item["entrypoint_registration_status"]
            == "ROUTE_DIRECTORY_NOT_RESOLVED"
            for item in t14_directories
        ))

    def test_owner_reconciliation_rejects_invalid_git_mode_even_when_claim_matches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._create_repository(root)

            context = self._context(root)

            owner_path = (
                ACRL_ROOT
                + "/T07_New_Chat_Bootstrap/owner.py"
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

        self.assertEqual(
            owner_record["ownership_status"],
            "UNRESOLVED",
        )

        self.assertIsNone(owner_record["owner"])

        self.assertIn(
            "INVALID_GIT_MODE_OR_OBJECT_TYPE",
            owner_record["reason_codes"],
        )

        self.assertEqual(
            inventory["invalid_provenance_count"],
            1,
        )

        self.assertGreater(
            inventory["unresolved_count"],
            0,
        )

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

        self.assertEqual(
            dependency_graph["module_count"],
            2,
        )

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

            system_contract = {
                "contract_version": "1.0",
                "system_id": "REOS-ACRL",
                "system_name": (
                    "Autonomous Continuity and Recovery Layer"
                ),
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
            _git(
                root,
                "commit",
                "-m",
                "Add system-level ACRL contract fixture",
            )

            result = build_contract_intelligence(
                self._context(root)
            )

        self.assertEqual(
            result.module,
            "contract_intelligence",
        )

        self.assertEqual(
            result.status.value,
            "UNKNOWN",
        )

        self.assertEqual(
            result.errors,
            (),
        )

        record = result.records[0]

        self.assertEqual(
            record["status"],
            "UNKNOWN_NO_MICROMODULE_CONTRACT_INPUTS",
        )

        self.assertFalse(
            record["graph_reader_invoked"]
        )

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

    def test_live_repository_has_exact_route_bindings_and_explicit_inventory_outcomes(self):
        """Exercise all T01 ownership conditions against the real checked-out tree."""
        repository_root = Path(__file__).resolve().parents[7]

        # Build the ownership input from the exact Git tree. Do not route this
        # ownership test through the branch-identity adapter: backend CI
        # intentionally checks out the exact triggering SHA in detached-HEAD
        # mode, while the Atlas publisher checks out reos-development by name.
        context = self._context(repository_root)
        repository_tracked_count = len(context.tracked_entries)

        result = build_ownership_intelligence(context)
        data = result.records[0]

        route_reconciliation = (
            data["entrypoint_route_directory_reconciliation"]
        )

        routes = route_reconciliation["routes"]

        self.assertEqual(
            len(routes),
            18,
        )

        self.assertTrue(all(
            item["binding_status"] == "EXACT"
            for item in routes
        ))

        self.assertEqual(
            route_reconciliation["exact_registration_count"],
            18,
        )

        self.assertEqual(
            route_reconciliation["ambiguous_registration_count"],
            0,
        )

        self.assertEqual(
            route_reconciliation["missing_directory_count"],
            0,
        )

        self.assertEqual(
            route_reconciliation["duplicate_owner_id_route_count"],
            0,
        )

        self.assertEqual(
            route_reconciliation["invalid_route_count"],
            0,
        )

        self.assertEqual(
            route_reconciliation["document_registry_status"],
            "STATIC_ENTRIES_RESOLVED",
        )

        self.assertTrue(
            route_reconciliation["document_registry_entries_are_authoritative"]
        )

        self.assertTrue(
            route_reconciliation["document_registry_path_bindings_complete"]
        )

        self.assertTrue(
            route_reconciliation["document_registry_paths_are_source_bound"]
        )

        self.assertEqual(
            route_reconciliation["document_registry_path_binding_count"],
            18,
        )

        self.assertEqual(
            route_reconciliation["document_registry_reference_error_count"],
            0,
        )

        self.assertEqual(
            route_reconciliation["status"],
            "CURRENT",
        )

        self.assertEqual(
            data["registered_route_count"],
            18,
        )

        self.assertEqual(
            data["exact_entrypoint_registrations"],
            18,
        )

        self.assertEqual(
            data["ambiguous_entrypoint_registrations"],
            0,
        )

        self.assertEqual(
            data["document_registry_reference_error_count"],
            0,
        )

        self.assertTrue(
            data["document_registry_path_bindings_complete"]
        )

        self.assertTrue(
            data["t14_context_and_full_regression_distinct"]
        )

        t14_context = next(
            item
            for item in data["owners"]
            if item["directory_name"]
            == "T14_Repository_Intelligence_Context"
        )

        t14_regression = next(
            item
            for item in data["owners"]
            if item["directory_name"] == "T14_Full_Regression"
        )

        self.assertEqual(
            t14_context["entrypoint_registration_status"],
            "EXACT",
        )

        self.assertEqual(
            t14_regression["entrypoint_registration_status"],
            "NOT_DECLARED_BY_ACRL_OWNER_ROUTING",
        )

        inventory = data["inventory_reconciliation"]
        records = inventory["records"]

        self.assertEqual(
            inventory["inventory_count"],
            repository_tracked_count,
        )

        self.assertEqual(
            inventory["record_count"],
            repository_tracked_count,
        )

        self.assertTrue(
            inventory["inventory_coverage_complete"]
        )

        self.assertTrue(
            inventory["all_tracked_paths_have_one_explicit_outcome"]
        )

        self.assertTrue(
            inventory["no_default_or_guessed_owner_assigned"]
        )

        paths = [item["path"] for item in records]

        self.assertEqual(
            len(paths),
            len(set(paths)),
        )

        allowed_statuses = {
            "RESOLVED",
            "UNRESOLVED",
            "CONFLICTED",
        }

        for record in records:
            self.assertIn(
                record["ownership_status"],
                allowed_statuses,
            )

            self.assertEqual(
                record["authority_provenance"]["entrypoint_path"],
                ENTRYPOINT_PATH,
            )

            self.assertEqual(
                record["authority_provenance"]["entrypoint_blob_sha"],
                context.entrypoint_blob_sha,
            )

            if record["ownership_status"] in {
                "UNRESOLVED",
                "CONFLICTED",
            }:
                self.assertTrue(
                    record["reason_codes"],
                    msg=(
                        "An unresolved/conflicted path must retain an "
                        "explicit reason: " + record["path"]
                    ),
                )

            if record["ownership_status"] == "CONFLICTED":
                self.assertGreaterEqual(
                    len(record["owner_candidates"]),
                    2,
                )

        self.assertEqual(
            inventory["resolved_count"]
            + inventory["unresolved_count"]
            + inventory["conflicted_count"],
            repository_tracked_count,
        )

        self.assertEqual(
            inventory["conflicted_count"],
            0,
        )

        self.assertEqual(
            inventory["stale_owner_reference_count"],
            0,
        )

        self.assertEqual(
            inventory["invalid_provenance_count"],
            0,
        )

        self.assertEqual(
            data["registry_extraction"]["status"],
            "STATIC_ENTRIES_RESOLVED",
        )

        self.assertFalse(
            data["registry_extraction"]["dynamic_expressions_executed"]
        )

        self.assertEqual(
            data["registry_extraction"]["assignment_count"],
            1,
        )

        self.assertEqual(
            data["registry_extraction"]["document_registry_status"],
            "STATIC_ENTRIES_RESOLVED",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
