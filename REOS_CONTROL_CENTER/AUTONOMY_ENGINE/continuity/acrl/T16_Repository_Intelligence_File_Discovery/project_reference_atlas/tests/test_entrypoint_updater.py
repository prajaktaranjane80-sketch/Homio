
from __future__ import annotations

import ast
import importlib.util
import unittest
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = HERE.parents[5]
UPDATER_PATH = HERE / "update_entrypoint_atlas_reference.py"
WORKFLOW_PATH = (
    REPOSITORY_ROOT
    / ".github"
    / "workflows"
    / "homio-project-reference-atlas.yml"
)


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


def _read_workflow() -> str:
    if not WORKFLOW_PATH.is_file():
        raise AssertionError(
            "The canonical Project Reference Atlas workflow is missing."
        )

    return WORKFLOW_PATH.read_text(encoding="utf-8")


def _extract_step(workflow: str, step_name: str) -> str:
    marker = f"      - name: {step_name}\n"

    if marker not in workflow:
        raise AssertionError(
            f"Required workflow step is missing: {step_name}"
        )

    start = workflow.index(marker)
    next_step = workflow.find("\n      - name:", start + len(marker))

    if next_step == -1:
        return workflow[start:]

    return workflow[start:next_step]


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

    def test_workflow_reuses_canonical_updater_validator(self):
        workflow = _read_workflow()

        validator_step = _extract_step(
            workflow,
            "Verify generated EntryPoint policy and startup integration",
        )

        self.assertIn(
            "updater.update_entrypoint(entrypoint)",
            validator_step,
        )

        self.assertIn(
            "validated != entrypoint",
            validator_step,
        )

        self.assertNotIn(
            "len(startup) != 1",
            validator_step,
            "Workflow must not reject the designed original-plus-wrapper structure.",
        )

    def test_workflow_manifest_compares_candidate_with_saved_source(self):
        workflow = _read_workflow()

        manifest_step = _extract_step(
            workflow,
            "Create generated delivery manifest",
        )

        self.assertIn(
            "candidate_saved = candidate_bytes == source_bytes",
            manifest_step,
        )

        self.assertIn(
            '"entrypoint_candidate_saved_to_repository": candidate_saved',
            manifest_step,
        )

        self.assertIn(
            '"entrypoint_source_blob_sha": source_blob_sha',
            manifest_step,
        )

        self.assertIn(
            "PENDING_OWNER_GITHUB_WEB_EDITOR_SAVE",
            manifest_step,
        )

    def test_workflow_requires_remote_entrypoint_readback(self):
        workflow = _read_workflow()

        readback_step = _extract_step(
            workflow,
            "Confirm publication and independently read back exact Atlas and EntryPoint source",
        )

        self.assertIn(
            "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py",
            readback_step,
        )

        self.assertIn(
            "ENTRYPOINT_SOURCE_REMOTE_READBACK=PASS",
            readback_step,
        )

        self.assertIn(
            "candidate_matches_source",
            readback_step,
        )

        self.assertIn(
            "PENDING_OWNER_SAVE",
            readback_step,
        )

    def test_workflow_artifact_contains_candidate_and_source_readback(self):
        workflow = _read_workflow()

        upload_step = _extract_step(
            workflow,
            "Upload Atlas, EntryPoint candidate, source readback and evidence",
        )

        self.assertIn(
            "${{ runner.temp }}/AI_AGENT_ENTRYPOINT.py",
            upload_step,
        )

        self.assertIn(
            "${{ runner.temp }}/AI_AGENT_ENTRYPOINT_SOURCE_READBACK.py",
            upload_step,
        )

        self.assertIn(
            "${{ runner.temp }}/HOMIO_REFERENCE_GENERATED_MANIFEST.txt",
            upload_step,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
