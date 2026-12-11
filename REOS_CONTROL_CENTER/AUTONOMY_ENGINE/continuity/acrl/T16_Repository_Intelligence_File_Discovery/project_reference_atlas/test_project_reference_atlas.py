from __future__ import annotations

import ast
import importlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
