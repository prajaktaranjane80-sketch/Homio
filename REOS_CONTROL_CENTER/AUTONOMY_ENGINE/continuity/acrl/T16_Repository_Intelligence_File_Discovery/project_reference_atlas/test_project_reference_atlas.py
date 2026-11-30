from __future__ import annotations

import ast
import importlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class AtlasOrchestratorImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        root = str(HERE)
        if root not in sys.path:
            sys.path.insert(0, root)

    def test_orchestrator_has_valid_python_syntax(self):
        source = (
            HERE / "project_reference_atlas.py"
        ).read_text(encoding="utf-8-sig")
        ast.parse(source, filename="project_reference_atlas.py")

    def test_orchestrator_imports_without_running_generation(self):
        module = importlib.import_module("project_reference_atlas")

        self.assertTrue(callable(module.build_atlas))
        self.assertTrue(callable(module.build_atlas_from_context))
        self.assertTrue(callable(module.write_json_atomic))
        self.assertEqual(
            module.SOURCE_BRANCH,
            "reos-development",
        )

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
