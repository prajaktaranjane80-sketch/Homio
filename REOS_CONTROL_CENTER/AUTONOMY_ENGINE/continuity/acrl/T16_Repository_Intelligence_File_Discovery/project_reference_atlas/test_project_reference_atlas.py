
from __future__ import annotations

import ast
import importlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
