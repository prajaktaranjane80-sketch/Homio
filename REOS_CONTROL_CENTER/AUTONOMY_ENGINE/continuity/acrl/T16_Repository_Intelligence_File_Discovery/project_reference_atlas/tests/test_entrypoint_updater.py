
from __future__ import annotations

import ast
import importlib.util
import unittest
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parents[1]
UPDATER_PATH = HERE / "update_entrypoint_atlas_reference.py"


def _load_updater() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "homio_project_reference_atlas_entrypoint_updater",
        UPDATER_PATH,
    )
    if spec is None or spec.loader is None:
        raise AssertionError(
            "The canonical EntryPoint updater could not be loaded."
        )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _find_live_entrypoint() -> Path:
    for parent in (HERE, *HERE.parents):
        candidate = (
            parent
            / "REOS_CONTROL_CENTER"
            / "AI_AGENT_ENTRYPOINT.py"
        )
        if candidate.is_file():
            return candidate

    raise AssertionError(
        "The canonical REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py "
        "could not be located."
    )


UPDATER = _load_updater()


class EntryPointUpdaterRegressionTests(unittest.TestCase):
    def test_effective_startup_wrapper_exposes_contract_and_is_idempotent(self):
        source_path = _find_live_entrypoint()
        original = source_path.read_text(encoding="utf-8-sig")

        replacement = UPDATER.update_entrypoint(original)
        tree = ast.parse(
            replacement,
            filename="AI_AGENT_ENTRYPOINT.generated.py",
        )

        startup_definitions = [
            node for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "startup_instructions"
        ]

        self.assertGreaterEqual(
            len(startup_definitions),
            2,
            "The original startup function and managed wrapper "
            "must both be preserved.",
        )

        effective_startup = startup_definitions[-1]

        referenced_names = {
            node.id for node in ast.walk(effective_startup)
            if isinstance(node, ast.Name)
        }

        self.assertIn(
            "PROACTIVE_ENGINEERING_QUALITY_CONTRACT",
            referenced_names,
        )
        self.assertIn(
            "PROJECT_REFERENCE_ATLAS_REFERENCE",
            referenced_names,
        )

        returned_keys = {
            node.value for node in ast.walk(effective_startup)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        }

        self.assertIn(
            "proactive_engineering_quality_contract",
            returned_keys,
        )
        self.assertIn(
            "project_reference_atlas",
            returned_keys,
        )

        self.assertEqual(
            UPDATER.update_entrypoint(replacement),
            replacement,
            "The updater must remain deterministic and idempotent.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
