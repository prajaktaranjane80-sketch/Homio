from __future__ import annotations

import ast
import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"


class AtlasOrchestratorImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = str(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)

    def test_orchestrator_has_valid_python_syntax(self):
        source = (HERE / "project_reference_atlas.py").read_text(
            encoding="utf-8-sig"
        )
        ast.parse(source, filename="project_reference_atlas.py")

    def test_orchestrator_imports_without_running_generation(self):
        module = importlib.import_module("project_reference_atlas")

        self.assertTrue(callable(module.build_atlas))
        self.assertTrue(callable(module.build_atlas_from_context))
        self.assertTrue(callable(module.write_json_atomic))
        self.assertEqual(module.SOURCE_BRANCH, "reos-development")

    def test_all_intelligence_modules_parse(self):
        intelligence_dir = HERE / "intelligence"
        files = sorted(intelligence_dir.glob("*.py"))

        self.assertTrue(files)

        for path in files:
            with self.subTest(path=path.name):
                ast.parse(
                    path.read_text(encoding="utf-8-sig"),
                    filename=path.name,
                )

    def test_orchestrator_does_not_define_a_second_owner_registry(self):
        source = (
            HERE / "project_reference_atlas.py"
        ).read_text(encoding="utf-8-sig")
        tree = ast.parse(source)

        definitions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
        }

        self.assertNotIn("RepositoryIntelligenceEngine", definitions)
        self.assertNotIn("EvidenceRegistry", definitions)
        self.assertNotIn("ResearchCache", definitions)
        self.assertNotIn("ContractGraphReader", definitions)


class AtlasRegistryExtractionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = str(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)

        cls.atlas = importlib.import_module("project_reference_atlas")

    @staticmethod
    def _git(root: Path, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        return completed.stdout.strip()

    def _extract_registries(self, root: Path, source: str):
        entrypoint = root / ENTRYPOINT_PATH
        entrypoint.parent.mkdir(parents=True, exist_ok=True)
        entrypoint.write_text(
            source,
            encoding="utf-8",
            newline="\n",
        )

        self._git(root, "init", "-q")
        self._git(root, "config", "user.name", "Atlas Registry Tests")
        self._git(
            root,
            "config",
            "user.email",
            "atlas-registry-tests@example.invalid",
        )
        self._git(root, "add", ENTRYPOINT_PATH)
        self._git(
            root,
            "commit",
            "-qm",
            "Create static registry fixture",
        )

        blob_sha = self._git(
            root,
            "rev-parse",
            f"HEAD:{ENTRYPOINT_PATH}",
        )

        context = SimpleNamespace(
            repository_root=root,
            entrypoint_blob_sha=blob_sha,
        )

        return (
            self.atlas._extract_entrypoint_registries(context),
            blob_sha,
        )

    def test_dynamic_registry_entry_does_not_erase_literal_entries(self):
        source = '''
def dynamic_registry_value():
    raise RuntimeError("must never execute")

DOCUMENT_REGISTRY = {
    "kept": {"path": "literal/path.md"},
    "kept": dynamic_registry_value(),
    "also_kept": {"path": "second/path.md"},
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, _ = self._extract_registries(
                Path(temporary),
                source,
            )

        registry = result["registries"]["DOCUMENT_REGISTRY"]

        self.assertEqual(
            registry["entries"]["kept"],
            {"path": "literal/path.md"},
        )
        self.assertEqual(
            registry["entries"]["also_kept"],
            {"path": "second/path.md"},
        )
        self.assertIn(
            "DUPLICATE_REGISTRY_KEY_REJECTED",
            {
                item["reason"]
                for item in registry["unresolved_entries"]
            },
        )
        self.assertEqual(registry["status"], "PARTIAL")

    def test_safe_literal_dictionary_references_resolve(self):
        source = '''
def dynamic_registry_value():
    raise RuntimeError("must never execute")

BASE_PATH = "canonical/state.json"

DOCUMENT_REGISTRY = {
    "canonical": {"path": BASE_PATH},
    "dynamic_sibling": dynamic_registry_value(),
}

WORKSTREAM_ROUTING = {
    "BACKEND": {
        "master_reference": DOCUMENT_REGISTRY["canonical"]["path"],
    },
}

SOURCE_OF_TRUTH = {
    "state": WORKSTREAM_ROUTING["BACKEND"]["master_reference"],
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, _ = self._extract_registries(
                Path(temporary),
                source,
            )

        self.assertEqual(
            result["registries"]["DOCUMENT_REGISTRY"]["entries"]
            ["canonical"]["path"],
            "canonical/state.json",
        )
        self.assertEqual(
            result["registries"]["WORKSTREAM_ROUTING"]["entries"]
            ["BACKEND"]["master_reference"],
            "canonical/state.json",
        )
        self.assertEqual(
            result["registries"]["SOURCE_OF_TRUTH"]["entries"]["state"],
            "canonical/state.json",
        )

    def test_unknown_dynamic_expression_is_not_executed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            marker = root / "dynamic-expression-was-executed"

            source = """
from pathlib import Path

def dynamic_registry_value():
    Path(%r).write_text("executed", encoding="utf-8")
    return "runtime-only"

DOCUMENT_REGISTRY = {
    "safe": "literal-value",
    "dynamic": dynamic_registry_value(),
}
""" % str(marker)

            result, _ = self._extract_registries(root, source)

            self.assertFalse(marker.exists())

        registry = result["registries"]["DOCUMENT_REGISTRY"]

        self.assertEqual(
            registry["entries"]["safe"],
            "literal-value",
        )
        self.assertTrue(
            any(
                item["entry_key"] == "dynamic"
                and item["reason"] == "DYNAMIC_EXPRESSION_NOT_EXECUTED"
                for item in registry["unresolved_entries"]
            )
        )

    def test_unresolved_owner_is_explicit(self):
        source = '''
def dynamic_owner():
    raise RuntimeError("must never execute")

ACRL_OWNER_ROUTING = {
    "bootstrap": "acrl_t07",
    "dynamic_owner": dynamic_owner(),
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, _ = self._extract_registries(
                Path(temporary),
                source,
            )

        registry = result["registries"]["ACRL_OWNER_ROUTING"]

        self.assertEqual(
            registry["entries"],
            {"bootstrap": "acrl_t07"},
        )
        self.assertTrue(
            any(
                item["entry_key"] == "dynamic_owner"
                and item["reason"] == "DYNAMIC_EXPRESSION_NOT_EXECUTED"
                for item in registry["unresolved_entries"]
            )
        )

    def test_duplicate_owner_is_rejected(self):
        source = '''
ACRL_OWNER_ROUTING = {
    "bootstrap": "acrl_t07",
    "resume": "acrl_t07",
    "evidence": "acrl_t23",
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, _ = self._extract_registries(
                Path(temporary),
                source,
            )

        registry = result["registries"]["ACRL_OWNER_ROUTING"]

        self.assertEqual(
            registry["entries"],
            {"evidence": "acrl_t23"},
        )

        rejected = [
            item
            for item in registry["unresolved_entries"]
            if item["reason"] == "DUPLICATE_OWNER_ID_REJECTED"
        ]

        self.assertEqual(
            {item["entry_key"] for item in rejected},
            {"bootstrap", "resume"},
        )
        self.assertTrue(
            all(item["owner_id"] == "acrl_t07" for item in rejected)
        )

    def test_acrl_route_identifiers_are_not_mistaken_for_secret_fields(self):
        source = '''
ACRL_OWNER_ROUTING = {
    "context_token_and_work_budget": "acrl_t25",
    "secret_probe": "ghp_0123456789abcdefghijklmnopqrstuvwxyz",
}
DOCUMENT_REGISTRY = {
    "api_token": "non-secret fixture value",
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, blob_sha = self._extract_registries(
                Path(temporary),
                source,
            )

        routing = result["registries"]["ACRL_OWNER_ROUTING"]
        documents = result["registries"]["DOCUMENT_REGISTRY"]

        self.assertEqual(
            routing["entries"]["context_token_and_work_budget"],
            "acrl_t25",
        )
        self.assertEqual(
            routing["entries"]["secret_probe"],
            "[REDACTED]",
        )
        self.assertEqual(
            documents["entries"]["api_token"],
            "[REDACTED]",
        )
        self.assertEqual(routing["status"], "STATIC_ENTRIES_RESOLVED")
        self.assertTrue(routing["entries_are_authoritative"])
        self.assertTrue(
            all(
                item["source_blob_sha"] == blob_sha
                for item in routing["entry_provenance"]
            )
        )

    def test_owner_source_sha_is_recorded(self):
        source = '''
DOCUMENT_REGISTRY = {
    "agent_entrypoint": {
        "path": "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py",
    },
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, blob_sha = self._extract_registries(
                Path(temporary),
                source,
            )

        provenance = (
            result["registries"]["DOCUMENT_REGISTRY"]["entry_provenance"]
        )

        self.assertTrue(provenance)
        self.assertTrue(
            all(
                item["source_path"] == ENTRYPOINT_PATH
                and item["source_blob_sha"] == blob_sha
                and isinstance(item["line"], int)
                for item in provenance
            )
        )

    def test_multiple_assignments_preserve_static_evidence_and_mark_ambiguity(self):
        source = '''
DOCUMENT_REGISTRY = {
    "literal_candidate": "preserved-evidence"
}
DOCUMENT_REGISTRY = runtime_registry()
'''
        with tempfile.TemporaryDirectory() as temporary:
            result, _ = self._extract_registries(
                Path(temporary),
                source,
            )

        registry = result["registries"]["DOCUMENT_REGISTRY"]

        self.assertEqual(
            registry["entries"]["literal_candidate"],
            "preserved-evidence",
        )
        self.assertEqual(registry["assignment_count"], 2)
        self.assertFalse(registry["entries_are_authoritative"])
        self.assertIn(
            "MULTIPLE_REGISTRY_ASSIGNMENTS_STATIC_LOWER_BOUND",
            {
                item["reason"]
                for item in registry["unresolved_entries"]
            },
        )


class AtlasOwnerInventoryReconciliationTests(unittest.TestCase):
    COMMIT_SHA = "1" * 40
    ENTRYPOINT_SHA = "2" * 40
    OWNER_FILE_SHA = "a" * 40

    def setUp(self):
        self.atlas = importlib.import_module("project_reference_atlas")
        from intelligence.ownership_intelligence import (
            _inventory_owner_reconciliation,
        )

        self.reconcile = _inventory_owner_reconciliation
        self.owner_path = (
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T07_New_Chat_Bootstrap/owner.py"
        )
        self.entries = {
            self.owner_path: {
                "path": self.owner_path,
                "mode": "100644",
                "object_type": "blob",
                "object_sha": self.OWNER_FILE_SHA,
                "category": "CODE",
                "source_kind": "PYTHON",
            },
            "docs/guide.md": {
                "path": "docs/guide.md",
                "mode": "100644",
                "object_type": "blob",
                "object_sha": "b" * 40,
                "category": "DOCUMENT",
                "source_kind": "DOCUMENTATION",
            },
            "linked-secret.txt": {
                "path": "linked-secret.txt",
                "mode": "120000",
                "object_type": "blob",
                "object_sha": "c" * 40,
                "category": "SYMLINK",
                "source_kind": "UNKNOWN",
                "is_symlink": True,
            },
            "private/.env": {
                "path": "private/.env",
                "mode": "100644",
                "object_type": "blob",
                "object_sha": "d" * 40,
                "category": "CONFIG",
                "source_kind": "CONFIGURATION",
            },
        }
        self.owner = {
            "owner_key": "acrl_t07",
            "owner_directory": (
                "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
                "T07_New_Chat_Bootstrap"
            ),
            "entrypoint_registration_status": "EXACT",
            "owner_source_path": self.owner_path,
            "owner_source_blob_sha": self.OWNER_FILE_SHA,
            "owner_source_mode": "100644",
            "tracked_files": [{
                "path": self.owner_path,
                "blob_sha": self.OWNER_FILE_SHA,
                "mode": "100644",
            }],
        }

    def _reconcile(self, entries=None, owners=None):
        return self.reconcile(
            entries or self.entries,
            owners if owners is not None else [self.owner],
            source_commit_sha=self.COMMIT_SHA,
            entrypoint_blob_sha=self.ENTRYPOINT_SHA,
        )

    def test_every_inventory_path_has_one_explicit_outcome_and_exact_provenance(self):
        result = self._reconcile()
        self.assertTrue(result["inventory_coverage_complete"])
        self.assertEqual(result["record_count"], len(self.entries))

        by_path = {item["path"]: item for item in result["records"]}
        owner_record = by_path[self.owner_path]

        self.assertEqual(owner_record["ownership_status"], "RESOLVED")
        self.assertEqual(owner_record["object_sha"], self.OWNER_FILE_SHA)
        self.assertEqual(owner_record["mode"], "100644")
        self.assertEqual(owner_record["source_commit_sha"], self.COMMIT_SHA)
        self.assertEqual(
            owner_record["authority_provenance"]["entrypoint_blob_sha"],
            self.ENTRYPOINT_SHA,
        )
        self.assertEqual(
            owner_record["owner"]["owner_source_blob_sha"],
            self.OWNER_FILE_SHA,
        )
        self.assertEqual(
            owner_record["owner"]["owner_source_mode"],
            "100644",
        )

        self.assertEqual(
            by_path["docs/guide.md"]["reason_codes"],
            ["NO_DECLARED_DOCUMENT_OWNER"],
        )
        self.assertEqual(
            by_path["linked-secret.txt"]["reason_codes"],
            ["SYMLINK_TARGET_NOT_FOLLOWED_OWNER_UNRESOLVED"],
        )
        self.assertNotIn(
            "INVALID_GIT_MODE_OR_OBJECT_TYPE",
            by_path["linked-secret.txt"]["reason_codes"],
        )
        sensitive = next(item for item in result["records"] if item["path_redacted"])
        self.assertTrue(sensitive["path"].startswith("REDACTED/SENSITIVE/"))
        self.assertNotIn("private/.env", str(result))
        self.assertEqual(result["resolved_count"], 1)
        self.assertEqual(result["unresolved_count"], 3)
        self.assertEqual(result["status"], "PARTIAL")

    def test_overlapping_owner_claims_are_conflicted_not_selected(self):
        second_owner = dict(
            self.owner,
            owner_key="acrl_t16",
            owner_directory="another/owner",
        )
        second_owner["tracked_files"] = list(self.owner["tracked_files"])

        result = self._reconcile(owners=[self.owner, second_owner])
        record = next(
            item for item in result["records"]
            if item["path"] == self.owner_path
        )
        self.assertEqual(record["ownership_status"], "CONFLICTED")
        self.assertIn(
            "MULTIPLE_OWNER_CLAIMS_FOR_ONE_TRACKED_PATH",
            record["reason_codes"],
        )
        self.assertEqual(result["conflicted_count"], 1)
    def test_stale_owner_paths_and_blob_or_mode_mismatches_are_reported(self):
        owner = dict(self.owner)
        owner["tracked_files"] = list(self.owner["tracked_files"]) + [
            {
                "path": "deleted/owner.py",
                "blob_sha": self.OWNER_FILE_SHA,
                "mode": "100644",
            },
            {
                "path": "docs/guide.md",
                "blob_sha": "e" * 40,
                "mode": "100755",
            },
        ]

        result = self._reconcile(owners=[owner])
        reasons = {
            item["reason"] for item in result["stale_owner_references"]
        }
        self.assertEqual(result["stale_owner_reference_count"], 2)
        self.assertIn(
            "OWNER_REFERENCE_PATH_NOT_IN_CURRENT_GIT_INVENTORY",
            reasons,
        )
        self.assertIn("OWNER_REFERENCE_GIT_PROVENANCE_MISMATCH", reasons)
        self.assertEqual(result["status"], "PARTIAL")

    def test_noncanonical_owner_paths_cannot_claim_a_tracked_path(self):
        invalid_paths = (
            f"./{self.owner_path}",
            self.owner_path.replace("/", "//", 1),
            self.owner_path.replace("/", "/./", 1),
            "../" + self.owner_path,
            "/" + self.owner_path,
            "C:/" + self.owner_path,
        )

        for invalid_path in invalid_paths:
            with self.subTest(path=invalid_path):
                owner = dict(self.owner)
                owner["tracked_files"] = [
                    {
                        **self.owner["tracked_files"][0],
                        "path": invalid_path,
                    }
                ]

                result = self._reconcile(owners=[owner])
                record = next(
                    item for item in result["records"]
                    if item["path"] == self.owner_path
                )

                self.assertEqual(record["ownership_status"], "UNRESOLVED")
                self.assertIsNone(record["owner"])
                self.assertIn("NO_DECLARED_CODE_OWNER", record["reason_codes"])
                self.assertEqual(result["stale_owner_reference_count"], 1)
                self.assertEqual(
                    result["stale_owner_references"][0]["reason"],
                    "INVALID_OWNER_REFERENCE_PATH",
                )
                self.assertEqual(result["resolved_count"], 0)

    def test_invalid_file_provenance_is_never_reported_resolved(self):
        entries = dict(self.entries)
        entries[self.owner_path] = dict(
            entries[self.owner_path],
            object_sha="invalid-sha",
        )
        result = self._reconcile(entries=entries)
        record = next(
            item for item in result["records"]
            if item["path"] == self.owner_path
        )
        self.assertEqual(record["ownership_status"], "UNRESOLVED")
        self.assertIn(
            "MISSING_OR_INVALID_EXACT_GIT_PROVENANCE",
            record["reason_codes"],
        )
        self.assertEqual(result["invalid_provenance_count"], 1)

    def test_valid_git_leaf_mode_object_type_pairs_remain_eligible(self):
        valid_pairs = (
            ("100644", "blob"),
            ("100755", "blob"),
            ("120000", "blob"),
            ("160000", "commit"),
        )

        for mode, object_type in valid_pairs:
            with self.subTest(mode=mode, object_type=object_type):
                entries = {
                    self.owner_path: {
                        **self.entries[self.owner_path],
                        "mode": mode,
                        "object_type": object_type,
                    }
                }
                owner = dict(self.owner)
                owner["tracked_files"] = [
                    {
                        **self.owner["tracked_files"][0],
                        "mode": mode,
                    }
                ]

                result = self._reconcile(
                    entries=entries,
                    owners=[owner],
                )
                record = result["records"][0]

                self.assertEqual(record["ownership_status"], "RESOLVED")
                self.assertNotIn(
                    "INVALID_GIT_MODE_OR_OBJECT_TYPE",
                    record["reason_codes"],
                )
                self.assertEqual(result["invalid_provenance_count"], 0)

    def test_invalid_git_mode_or_object_type_cannot_be_resolved_by_matching_claim(self):
        invalid_pairs = (
            ("100777", "blob"),
            ("100644", "commit"),
            ("120000", "commit"),
            ("160000", "blob"),
            ("040000", "tree"),
            ("unknown-mode", "blob"),
        )

        for mode, object_type in invalid_pairs:
            with self.subTest(mode=mode, object_type=object_type):
                entries = {
                    self.owner_path: {
                        **self.entries[self.owner_path],
                        "mode": mode,
                        "object_type": object_type,
                    }
                }
                owner = dict(self.owner)
                owner["tracked_files"] = [
                    {
                        **self.owner["tracked_files"][0],
                        "mode": mode,
                    }
                ]

                result = self._reconcile(
                    entries=entries,
                    owners=[owner],
                )
                record = result["records"][0]

                self.assertEqual(record["ownership_status"], "UNRESOLVED")
                self.assertIsNone(record["owner"])
                self.assertIn(
                    "MISSING_OR_INVALID_EXACT_GIT_PROVENANCE",
                    record["reason_codes"],
                )
                self.assertIn(
                    "INVALID_GIT_MODE_OR_OBJECT_TYPE",
                    record["reason_codes"],
                )
                self.assertEqual(result["invalid_provenance_count"], 1)
                self.assertEqual(result["resolved_count"], 0)
                self.assertEqual(result["conflicted_count"], 0)

    def test_running_generator_is_reused_without_loading_a_second_parser_module(self):
        import sys
        from intelligence.ownership_intelligence import _canonical_registry_extractor

        sentinel = lambda context: {"source_blob_sha": context.entrypoint_blob_sha}
        running_generator = SimpleNamespace(
            __file__=(
                "/repo/REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
                "T16_Repository_Intelligence_File_Discovery/project_reference_atlas/"
                "project_reference_atlas.py"
            ),
            _extract_entrypoint_registries=sentinel,
        )
        with patch.dict(sys.modules, {"__main__": running_generator}):
            self.assertIs(_canonical_registry_extractor(), sentinel)

    def test_owner_adapter_uses_canonical_extractor_and_preserves_dynamic_sibling(self):
        from intelligence.ownership_intelligence import build_ownership_intelligence

        entrypoint_path = ENTRYPOINT_PATH
        owner_path = self.owner_path
        docs_path = "docs/guide.md"
        extraction = {
            "source_path": entrypoint_path,
            "source_blob_sha": self.ENTRYPOINT_SHA,
            "extraction_method": "BOUNDED_AST_STATIC_ANALYSIS_NO_EVAL_NO_EXEC",
            "dynamic_expressions_executed": False,
            "registries": {
                "ACRL_OWNER_ROUTING": {
                    "status": "PARTIAL",
                    "assignment_count": 1,
                    "entries": {"bootstrap": "acrl_t07"},
                    "unresolved_entries": [{
                        "entry_key": "dynamic_owner",
                        "reason": "DYNAMIC_EXPRESSION_NOT_EXECUTED",
                    }],
                },
            },
        }
        owner_directory = (
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T07_New_Chat_Bootstrap"
        )
        owner_init_path = owner_directory + "/__init__.py"
        owner_init_entry = {
            "path": owner_init_path,
            "mode": "100644",
            "object_type": "blob",
            "object_sha": "9" * 40,
            "category": "CODE",
            "source_kind": "PYTHON",
        }
        extraction["registries"]["ACRL_OWNER_ROUTING"]["entries"][
            "repository_discovery_and_snapshot"
        ] = "acrl_t16"
        context = SimpleNamespace(
            repository_root=Path("/tmp"),
            entrypoint_blob_sha=self.ENTRYPOINT_SHA,
            source_commit_sha=self.COMMIT_SHA,
            source_snapshot_fingerprint="f" * 64,
            tracked_entries=(
                {
                    "path": entrypoint_path,
                    "mode": "100644",
                    "object_type": "blob",
                    "object_sha": self.ENTRYPOINT_SHA,
                    "category": "CODE",
                    "source_kind": "PYTHON",
                },
                owner_init_entry,
                self.entries[owner_path],
                self.entries[docs_path],
            ),
        )
        with patch.object(
            self.atlas,
            "_extract_entrypoint_registries",
            return_value=extraction,
        ) as extractor:
            result = build_ownership_intelligence(context)

        extractor.assert_called_once_with(context)
        self.assertEqual(result.status.value, "PARTIAL")
        data = result.records[0]
        self.assertTrue(data["registry_extraction"]["canonical_parser_reused"])
        self.assertEqual(
            data["registry_extraction"]["unresolved_entries"][0]["reason"],
            "DYNAMIC_EXPRESSION_NOT_EXECUTED",
        )
        t07 = next(
            item for item in data["owners"]
            if item["directory_name"] == "T07_New_Chat_Bootstrap"
        )
        self.assertEqual(t07["entrypoint_registration_status"], "EXACT")
        self.assertEqual(t07["owner_key"], "acrl_t07")
        self.assertIn(
            "acrl_t16",
            data["missing_owner_directories"],
        )
        reconciliation = data["inventory_reconciliation"]
        self.assertEqual(reconciliation["record_count"], 4)
        self.assertTrue(reconciliation["inventory_coverage_complete"])
        self.assertEqual(reconciliation["resolved_count"], 2)
        self.assertEqual(reconciliation["unresolved_count"], 2)

    def test_route_directory_binding_uses_live_routes_and_never_guesses_duplicate_families(self):
        from intelligence.ownership_intelligence import (
            _discover_owner_directories,
            _reconcile_route_directories,
        )

        prefix = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        folders = (
            "T14_Repository_Intelligence_Context",
            "T14_Full_Regression",
            "T15_AI_Operator_Autonomy",
            "T18_Safe_Execution_Authorization_Guard",
        )
        entries = {}
        for index, folder in enumerate(folders, start=1):
            init_path = prefix + folder + "/__init__.py"
            entries[init_path] = {
                "path": init_path,
                "mode": "100644",
                "object_type": "blob",
                "object_sha": str(index) * 40,
            }

        discovered = _discover_owner_directories(entries)
        result = _reconcile_route_directories(
            {
                "resume_and_repository_context": "acrl_t14",
                "operator_autonomy": "acrl_t15",
                "execution_authorization": "acrl_t18",
            },
            discovered,
        )

        self.assertEqual(len(discovered), 4)
        by_route = {item["route_key"]: item for item in result["routes"]}
        self.assertEqual(
            by_route["resume_and_repository_context"]["binding_status"],
            "AMBIGUOUS_OWNER_DIRECTORY_MATCH",
        )
        self.assertEqual(
            by_route["resume_and_repository_context"]["candidate_owner_directories"],
            [
                prefix + "T14_Full_Regression",
                prefix + "T14_Repository_Intelligence_Context",
            ],
        )
        self.assertIsNone(
            by_route["resume_and_repository_context"]["matched_owner_directory"]
        )
        self.assertEqual(by_route["operator_autonomy"]["binding_status"], "EXACT")
        self.assertEqual(by_route["execution_authorization"]["binding_status"], "EXACT")

        t14 = [
            item for item in result["owner_directories"]
            if item["family"] == "T14"
        ]
        self.assertEqual(len(t14), 2)
        self.assertTrue(all(
            item["entrypoint_registration_status"] == "AMBIGUOUS_OWNER_DIRECTORY_MATCH"
            for item in t14
        ))
        self.assertFalse(result["route_bindings_are_unambiguous"])

    def test_uninitialized_directory_and_missing_or_duplicate_routes_are_not_promoted(self):
        from intelligence.ownership_intelligence import (
            _discover_owner_directories,
            _reconcile_route_directories,
        )

        prefix = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        init_path = prefix + "T15_AI_Operator_Autonomy/__init__.py"
        loose_path = prefix + "T18_Safe_Execution_Authorization_Guard/owner.py"
        entries = {
            init_path: {
                "path": init_path,
                "mode": "100644",
                "object_type": "blob",
                "object_sha": "a" * 40,
            },
            loose_path: {
                "path": loose_path,
                "mode": "100644",
                "object_type": "blob",
                "object_sha": "b" * 40,
            },
        }
        discovered = _discover_owner_directories(entries)
        by_name = {item["directory_name"]: item for item in discovered}
        self.assertEqual(
            by_name["T18_Safe_Execution_Authorization_Guard"]["package_boundary_status"],
            "MISSING_PACKAGE_INITIALIZER",
        )
        self.assertFalse(
            by_name["T18_Safe_Execution_Authorization_Guard"]["eligible_for_ownership"]
        )

        result = _reconcile_route_directories(
            {
                "operator_autonomy": "acrl_t15",
                "operator_autonomy_alias": "acrl_t15",
                "execution_authorization": "acrl_t18",
            },
            discovered,
        )
        by_route = {item["route_key"]: item for item in result["routes"]}
        self.assertEqual(
            by_route["operator_autonomy"]["binding_status"],
            "DUPLICATE_OWNER_ID_ROUTE_BINDING",
        )
        self.assertEqual(
            by_route["operator_autonomy_alias"]["binding_status"],
            "DUPLICATE_OWNER_ID_ROUTE_BINDING",
        )
        self.assertEqual(
            by_route["execution_authorization"]["binding_status"],
            "OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID",
        )
        self.assertEqual(result["exact_registration_count"], 0)
        self.assertEqual(result["duplicate_owner_id_route_count"], 2)
        self.assertFalse(result["route_bindings_are_unambiguous"])

    def test_registry_extraction_fails_closed_on_wrong_source_or_execution_claim(self):
        from intelligence.ownership_intelligence import _load_registry_extraction

        context = SimpleNamespace(entrypoint_blob_sha=self.ENTRYPOINT_SHA)
        valid = {
            "source_path": ENTRYPOINT_PATH,
            "source_blob_sha": self.ENTRYPOINT_SHA,
            "dynamic_expressions_executed": False,
            "registries": {
                "ACRL_OWNER_ROUTING": {
                    "entries": {"bootstrap": "acrl_t07"},
                    "assignment_count": 1,
                    "unresolved_entries": [],
                }
            },
        }
        with patch(
            "intelligence.ownership_intelligence._canonical_registry_extractor",
            return_value=lambda _context: {**valid, "source_path": "wrong.py"},
        ):
            with self.assertRaisesRegex(ValueError, "canonical EntryPoint path"):
                _load_registry_extraction(context)

        with patch(
            "intelligence.ownership_intelligence._canonical_registry_extractor",
            return_value=lambda _context: {**valid, "dynamic_expressions_executed": True},
        ):
            with self.assertRaisesRegex(ValueError, "dynamic expressions were not executed"):
                _load_registry_extraction(context)


class AtlasSerializationMetricsRegressionTests(unittest.TestCase):
    """Focused contracts for canonical payload references and final metrics."""

    @classmethod
    def setUpClass(cls) -> None:
        root = str(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)

        cls.atlas = importlib.import_module(
            f"{__package__}.project_reference_atlas"
            if __package__
            else "project_reference_atlas"
        )

    @staticmethod
    def _sample_atlas() -> dict[str, Any]:
        return {
            "atlas_schema_version": "2.0.0",
            "status": "PARTIAL",
            "repository": "prajaktaranjane80-sketch/Homio",
            "source_baseline": {},
            "authority_model": {},
            "session_pack": {
                "status": "AVAILABLE",
                "task": {"current_subtask": "ATLAS-001-T03"},
            },
            "inventory": {"entries": [{"path": "docs/owner.md"}]},
            "ownership": {
                "existing_acrl_owner_reconciliation": {
                    "canonical_module_record_ref": "ownership_intelligence",
                    "status": "CURRENT",
                }
            },
            "architecture": {
                "canonical_module_record_ref": "architecture_intelligence",
                "status": "PARTIAL",
            },
            "requirements": {
                "canonical_module_record_ref": "architecture_intelligence",
                "status": "PARTIAL",
            },
            "relationships": {
                "contract_relationships": {
                    "canonical_module_record_ref": "contract_intelligence",
                    "status": "CURRENT",
                }
            },
            "symbols": {
                "canonical_module_record_ref": "dependency_intelligence",
                "status": "PARTIAL",
            },
            "modules": [
                {
                    "module": "repository_intelligence",
                    "status": "CURRENT",
                    "records": [],
                    "canonical_records_ref": "inventory.entries",
                },
                {
                    "module": "ownership_intelligence",
                    "status": "CURRENT",
                    "records": [{"owners": [{"owner_id": "acrl_t07"}]}],
                },
                {
                    "module": "architecture_intelligence",
                    "status": "PARTIAL",
                    "records": [{"requirements": [{"id": "ARCH-001"}]}],
                },
                {
                    "module": "contract_intelligence",
                    "status": "CURRENT",
                    "records": [{"contracts": []}],
                },
                {
                    "module": "dependency_intelligence",
                    "status": "PARTIAL",
                    "records": [{
                        "dependency_graph": {
                            "unresolved_imports": [{
                                "source_path": "example.py",
                                "import_name": "unresolved_package",
                            }],
                        },
                        "symbol_intelligence": {
                            "errors": [{
                                "path": "example.py",
                                "error_type": "SYNTAX_ERROR",
                            }],
                        },
                    }],
                },
            ],
            "integrity_validation": {"status": "CURRENT", "errors": []},
            "integrity": {"algorithm": "sha256", "sha256": "0" * 64},
        }

    @staticmethod
    def _walk(value: Any):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from AtlasSerializationMetricsRegressionTests._walk(child)
        elif isinstance(value, list):
            for child in value:
                yield from AtlasSerializationMetricsRegressionTests._walk(child)

    def test_serialization_metrics_count_all_top_level_keys_and_nested_refs(self):
        atlas = self._sample_atlas()
        metrics = self.atlas._serialization_metrics(atlas)

        self.assertEqual(metrics["top_level_key_count"], len(atlas) + 1)
        self.assertEqual(metrics["canonical_module_reference_count"], 5)
        self.assertEqual(metrics["canonical_module_record_count"], 4)
        self.assertEqual(metrics["session_pack_top_level_index"], 5)

    def test_unresolved_imports_and_symbol_errors_have_exact_counts(self):
        metrics = self.atlas._serialization_metrics(self._sample_atlas())

        self.assertTrue(metrics["unresolved_imports_preserved"])
        self.assertEqual(metrics["unresolved_import_count"], 1)
        self.assertTrue(metrics["unresolved_symbol_errors_preserved"])
        self.assertEqual(metrics["unresolved_symbol_error_count"], 1)

    def test_missing_dependency_payload_remains_unknown_not_zero(self):
        atlas = self._sample_atlas()
        atlas["modules"] = [
            item for item in atlas["modules"]
            if item["module"] != "dependency_intelligence"
        ]

        metrics = self.atlas._serialization_metrics(atlas)

        self.assertFalse(metrics["unresolved_imports_preserved"])
        self.assertIsNone(metrics["unresolved_import_count"])
        self.assertFalse(metrics["unresolved_symbol_errors_preserved"])
        self.assertIsNone(metrics["unresolved_symbol_error_count"])

    def test_session_pack_is_serialized_immediately_after_identity_header(self):
        atlas = self._sample_atlas()
        serialized = json.dumps(
            self.atlas._ordered_atlas_payload(atlas),
            ensure_ascii=False,
            allow_nan=False,
        )
        parsed = json.loads(serialized)

        self.assertEqual(
            list(parsed)[:6],
            [
                "atlas_schema_version",
                "status",
                "repository",
                "source_baseline",
                "authority_model",
                "session_pack",
            ],
        )

    def test_session_pack_is_retrievable_without_full_module_payload(self):
        atlas = self._sample_atlas()
        serialized = json.dumps(
            self.atlas._ordered_atlas_payload(atlas),
            ensure_ascii=False,
            allow_nan=False,
        )
        key_start = serialized.index('"session_pack":')
        object_start = serialized.index("{", key_start)
        session_pack, consumed = json.JSONDecoder().raw_decode(
            serialized[object_start:]
        )

        self.assertEqual(session_pack, atlas["session_pack"])
        self.assertLess(
            object_start + consumed,
            serialized.index('"modules":'),
        )
        self.assertNotIn(
            '"modules":',
            serialized[object_start:object_start + consumed],
        )

    def test_builder_rejects_duplicate_full_module_payload_outside_modules(self):
        atlas = self._sample_atlas()
        canonical_record = atlas["modules"][1]["records"][0]
        atlas["engineering_quality"] = {
            "policy_record": dict(canonical_record),
        }

        with self.assertRaisesRegex(
            self.atlas.AtlasGenerationError,
            "Duplicate full module record payload detected outside modules",
        ):
            self.atlas._validate_compact_module_payload(atlas)

    def test_builder_accepts_compact_canonical_module_references(self):
        atlas = self._sample_atlas()
        atlas["engineering_quality"] = {
            "policy_record": {
                "canonical_module_record_ref": "quality_intelligence",
                "status": "PARTIAL",
            },
        }

        self.atlas._validate_compact_module_payload(atlas)

    def test_full_module_record_is_serialized_once(self):
        atlas = self._sample_atlas()
        serialized = json.dumps(
            atlas,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        signatures = set()

        for module in atlas["modules"]:
            for record in module.get("records", []):
                signature = json.dumps(
                    record,
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                self.assertNotIn(signature, signatures)
                signatures.add(signature)
                self.assertEqual(serialized.count(signature), 1)

    def test_module_record_references_resolve_to_canonical_records(self):
        atlas = self._sample_atlas()
        modules = {
            item["module"]: item
            for item in atlas["modules"]
        }
        references = [
            node["canonical_module_record_ref"]
            for node in self._walk(atlas)
            if isinstance(node.get("canonical_module_record_ref"), str)
        ]

        self.assertEqual(len(references), 5)
        for module_name in references:
            self.assertIn(module_name, modules)
            module = modules[module_name]
            if module_name == "repository_intelligence":
                self.assertEqual(module["records"], [])
                self.assertEqual(
                    module["canonical_records_ref"],
                    "inventory.entries",
                )
            else:
                self.assertTrue(module["records"])

    def test_older_schema_version_is_not_reused_as_current_atlas(self):
        context = SimpleNamespace(
            repository_root=HERE,
            branch_tip_sha="a" * 40,
        )
        old_payload = json.dumps({
            "repository": "prajaktaranjane80-sketch/Homio",
            "atlas_schema_version": "1.9.0",
        }).encode("utf-8")

        with patch.object(self.atlas, "_git_text", return_value="b" * 40):
            with patch.object(
                self.atlas,
                "_read_exact_blob",
                return_value=old_payload,
            ):
                self.assertIsNone(self.atlas._previous_atlas(context))

    def test_unknown_module_status_is_not_promoted_to_current(self):
        result = SimpleNamespace(status=self.atlas.ModuleStatus.UNKNOWN)
        self.assertEqual(
            self.atlas._overall_status([result]),
            self.atlas.AtlasStatus.PARTIAL.value,
        )
class AtlasPublishedArtifactContractTests(unittest.TestCase):
    """Validate the checked-in Atlas blob, schema and independently readable pack."""

    ATLAS_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
    SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
    GENERATOR_PATH = (
        "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        "T16_Repository_Intelligence_File_Discovery/"
        "project_reference_atlas/project_reference_atlas.py"
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.repository_root = next(
            (
                candidate
                for candidate in (HERE, *HERE.parents)
                if (candidate / cls.ATLAS_PATH).is_file()
                and (candidate / cls.SCHEMA_PATH).is_file()
            ),
            None,
        )
        if cls.repository_root is None:
            raise unittest.SkipTest(
                "Published Atlas and schema files are not present in this checkout."
            )

        cls.atlas_path = cls.repository_root / cls.ATLAS_PATH
        cls.schema_path = cls.repository_root / cls.SCHEMA_PATH
        cls.atlas_raw = cls.atlas_path.read_bytes()
        cls.atlas_text = cls.atlas_raw.decode("utf-8-sig")
        cls.atlas = json.loads(cls.atlas_text)
        cls.schema = json.loads(cls.schema_path.read_text(encoding="utf-8-sig"))
        try:
            cls.generator_blob_sha = subprocess.check_output(
                ["git", "rev-parse", f"HEAD:{cls.GENERATOR_PATH}"],
                cwd=cls.repository_root,
                text=True,
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            cls.generator_blob_sha = None

    @staticmethod
    def _walk_mappings(value: Any):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from AtlasPublishedArtifactContractTests._walk_mappings(child)
        elif isinstance(value, list):
            for child in value:
                yield from AtlasPublishedArtifactContractTests._walk_mappings(child)

    @staticmethod
    def _walk_references(value: Any):
        if isinstance(value, dict):
            reference = value.get("canonical_module_record_ref")
            if isinstance(reference, str) and reference.strip():
                yield reference
            for child in value.values():
                yield from AtlasPublishedArtifactContractTests._walk_references(child)
        elif isinstance(value, list):
            for child in value:
                yield from AtlasPublishedArtifactContractTests._walk_references(child)

    @staticmethod
    def _read_json_object_slice(path: Path, key: str) -> str:
        marker = f'"{key}":'
        started = False
        depth = 0
        in_string = False
        escaped = False
        captured: list[str] = []

        with path.open("r", encoding="utf-8-sig") as handle:
            for line in handle:
                if not started:
                    marker_index = line.find(marker)
                    if marker_index < 0:
                        continue
                    object_index = line.find("{", marker_index + len(marker))
                    if object_index < 0:
                        continue
                    segment = line[object_index:]
                    started = True
                else:
                    segment = line

                for character in segment:
                    captured.append(character)
                    if in_string:
                        if escaped:
                            escaped = False
                        elif character == "\\":
                            escaped = True
                        elif character == '"':
                            in_string = False
                        continue

                    if character == '"':
                        in_string = True
                    elif character == "{":
                        depth += 1
                    elif character == "}":
                        depth -= 1
                        if depth == 0:
                            return "".join(captured)

        raise AssertionError(f"JSON object key {key!r} could not be isolated.")

    def _require_published_atlas_for_current_generator(self) -> None:
        if (
            not self.generator_blob_sha
            or self.atlas.get("provenance", {}).get("generator_blob_sha")
            != self.generator_blob_sha
        ):
            self.skipTest(
                "The checked-in Atlas is a prior generated snapshot; "
                "the publisher must refresh it before current-generator metrics are asserted."
            )

    def test_current_atlas_schema_version_matches_real_published_blob(self):
        schema_version = (
            self.schema.get("properties", {})
            .get("atlas_schema_version", {})
            .get("const")
        )
        self.assertEqual(self.atlas.get("atlas_schema_version"), schema_version)

        expected_schema_blob = subprocess.check_output(
            ["git", "rev-parse", f"HEAD:{self.SCHEMA_PATH}"],
            cwd=self.repository_root,
            text=True,
        ).strip()
        self.assertEqual(
            self.atlas.get("source_baseline", {}).get("atlas_schema_blob_sha"),
            expected_schema_blob,
        )

    def test_current_atlas_blob_passes_schema_validation(self):
        try:
            import jsonschema
        except ImportError as exc:
            self.fail(f"jsonschema is required for Atlas contract validation: {exc}")

        validator_class = jsonschema.validators.validator_for(self.schema)
        validator_class.check_schema(self.schema)
        errors = sorted(
            validator_class(self.schema).iter_errors(self.atlas),
            key=lambda error: (
                tuple(str(part) for part in error.absolute_path),
                error.message,
            ),
        )
        self.assertFalse(
            errors,
            msg="Published Atlas schema errors: "
            + json.dumps(
                [
                    {"path": list(error.absolute_path), "message": error.message}
                    for error in errors[:20]
                ],
                ensure_ascii=False,
            ),
        )

    def test_schema_keeps_additive_serialization_metrics_compatible(self):
        metrics_schema = (
            self.schema.get("properties", {})
            .get("serialization_metrics", {})
        )
        self.assertIs(metrics_schema.get("additionalProperties"), True)

        candidate = dict(self.atlas)
        candidate_metrics = dict(self.atlas["serialization_metrics"])
        candidate_metrics.update({
            "unresolved_imports_preserved": False,
            "unresolved_import_count": None,
            "unresolved_symbol_errors_preserved": False,
            "unresolved_symbol_error_count": None,
        })
        candidate["serialization_metrics"] = candidate_metrics

        validator_class = __import__("jsonschema").validators.validator_for(
            self.schema
        )
        validator_class(self.schema).validate(candidate)

    def test_current_atlas_blob_sha_matches_checked_in_git_object(self):
        git_sha = subprocess.check_output(
            ["git", "rev-parse", f"HEAD:{self.ATLAS_PATH}"],
            cwd=self.repository_root,
            text=True,
        ).strip()
        actual_sha = hashlib.sha1(
            f"blob {len(self.atlas_raw)}\0".encode("ascii") + self.atlas_raw
        ).hexdigest()
        self.assertEqual(actual_sha, git_sha)

    def test_session_pack_is_serialized_immediately_after_identity_header(self):
        expected_prefix = [
            "atlas_schema_version",
            "status",
            "repository",
            "source_baseline",
            "authority_model",
            "session_pack",
        ]
        self.assertEqual(list(self.atlas)[:6], expected_prefix)
        self.assertEqual(
            self.atlas.get("serialization_metrics", {}).get(
                "session_pack_top_level_index"
            ),
            5,
        )

    def test_session_pack_is_retrievable_without_full_module_payload(self):
        session_slice = self._read_json_object_slice(
            self.atlas_path,
            "session_pack",
        )
        session_pack = json.loads(session_slice)

        self.assertEqual(session_pack, self.atlas["session_pack"])
        self.assertNotIn('"modules":', session_slice)
        self.assertLess(len(session_slice.encode("utf-8")), len(self.atlas_raw))

    def test_full_module_record_is_serialized_once(self):
        self._require_published_atlas_for_current_generator()
        signatures: set[str] = set()
        module_records: list[dict[str, Any]] = []

        for module in self.atlas.get("modules", []):
            for record in module.get("records", []):
                signature = json.dumps(
                    record,
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                self.assertNotIn(signature, signatures)
                signatures.add(signature)
                module_records.append(record)

        for record in module_records:
            for key, section in self.atlas.items():
                if key == "modules":
                    continue
                for candidate in self._walk_mappings(section):
                    self.assertNotEqual(
                        candidate,
                        record,
                        msg=f"Full module record was duplicated outside modules: {key}",
                    )

    def test_module_record_references_resolve_to_canonical_records(self):
        modules = {
            item.get("module"): item
            for item in self.atlas.get("modules", [])
            if isinstance(item, dict) and isinstance(item.get("module"), str)
        }
        references = list(self._walk_references(self.atlas))
        self.assertTrue(references)

        for module_name in references:
            self.assertIn(module_name, modules)
            module = modules[module_name]
            records = module.get("records", [])
            if module_name == "repository_intelligence":
                self.assertEqual(records, [])
                self.assertEqual(
                    module.get("canonical_records_ref"),
                    "inventory.entries",
                )
            else:
                self.assertTrue(
                    isinstance(records, list) and records,
                    msg=f"{module_name} has a dangling canonical module reference.",
                )

    def test_atlas_size_report_includes_per_section_bytes(self):
        metrics = self.atlas["serialization_metrics"]
        compact = json.dumps(
            self.atlas,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        pretty = (
            json.dumps(
                self.atlas,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n"
        ).encode("utf-8")
        section_bytes = {
            key: len(
                json.dumps(
                    value,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode("utf-8")
            )
            for key, value in self.atlas.items()
        }

        self.assertEqual(metrics["pretty_printed_bytes"], len(pretty))
        self.assertEqual(metrics["compact_bytes"], len(compact))
        self.assertEqual(
            metrics["section_bytes"],
            dict(sorted(section_bytes.items())),
        )

    def test_current_published_structural_metrics_are_recursive_and_complete(self):
        self._require_published_atlas_for_current_generator()
        metrics = self.atlas["serialization_metrics"]
        references = list(self._walk_references(self.atlas))

        self.assertEqual(metrics["top_level_key_count"], len(self.atlas))
        self.assertEqual(
            metrics["canonical_module_reference_count"],
            len(references),
        )

    def test_unresolved_imports_are_not_dropped_to_reduce_size(self):
        self._require_published_atlas_for_current_generator()
        modules = {
            item.get("module"): item
            for item in self.atlas.get("modules", [])
            if isinstance(item, dict)
        }
        dependency = modules["dependency_intelligence"]["records"][0]
        unresolved = dependency["dependency_graph"]["unresolved_imports"]

        self.assertIsInstance(unresolved, list)
        self.assertTrue(self.atlas["serialization_metrics"]["unresolved_imports_preserved"])
        self.assertEqual(
            self.atlas["serialization_metrics"]["unresolved_import_count"],
            len(unresolved),
        )

    def test_unresolved_symbol_errors_remain_visible(self):
        self._require_published_atlas_for_current_generator()
        modules = {
            item.get("module"): item
            for item in self.atlas.get("modules", [])
            if isinstance(item, dict)
        }
        dependency = modules["dependency_intelligence"]["records"][0]
        errors = dependency["symbol_intelligence"]["errors"]

        self.assertIsInstance(errors, list)
        self.assertTrue(
            self.atlas["serialization_metrics"]["unresolved_symbol_errors_preserved"]
        )
        self.assertEqual(
            self.atlas["serialization_metrics"]["unresolved_symbol_error_count"],
            len(errors),
        )

    def test_unverified_module_status_does_not_become_current(self):
        statuses = self.atlas.get("provenance", {}).get("module_statuses", {})
        if any(status != "CURRENT" for status in statuses.values()):
            self.assertNotEqual(self.atlas.get("status"), "CURRENT")


if __name__ == "__main__":
    unittest.main(verbosity=2)







