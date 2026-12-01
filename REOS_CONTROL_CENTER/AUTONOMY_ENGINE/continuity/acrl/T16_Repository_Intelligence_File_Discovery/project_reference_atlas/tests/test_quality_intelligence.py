from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from intelligence.contracts import AtlasContext, sha256_json
from intelligence.quality_intelligence import (
    REQUIRED_BEHAVIORS,
    build_quality_intelligence,
)

REPOSITORY = "prajaktaranjane80-sketch/Homio"
STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"

BEGIN = "# BEGIN HOMIO PROJECT REFERENCE ATLAS (managed)"
END = "# END HOMIO PROJECT REFERENCE ATLAS (managed)"


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=root,
        text=True,
    ).strip()


def _managed_entrypoint(*, shadowed: bool = False) -> str:
    contract = {name: True for name in REQUIRED_BEHAVIORS}

    source = (
        "def startup_instructions():\n"
        '    return {"original_owner": True}\n'
        "\n"
        f"{BEGIN}\n"
        f"{'PROACTIVE_ENGINEERING_QUALITY_CONTRACT: dict[str, bool] = '}{contract!r}\n"
        "_ATLAS_BASE_STARTUP = startup_instructions\n"
        "\n"
        "def startup_instructions():\n"
        "    instructions = dict(_ATLAS_BASE_STARTUP())\n"
        "    return {\n"
        "        **instructions,\n"
        '        "project_reference_atlas": {"path": "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"},\n'
        '        "proactive_engineering_quality_contract": dict(PROACTIVE_ENGINEERING_QUALITY_CONTRACT),\n'
        "    }\n"
        f"{END}\n"
    )

    if shadowed:
        source += (
            "\n"
            "def startup_instructions():\n"
            '    return {"shadowed": True}\n'
        )

    return source


def _build_context(root: Path, entrypoint: str) -> AtlasContext:
    _git(root, "init", "-b", "reos-development")
    _git(root, "config", "user.name", "Atlas Quality Test")
    _git(root, "config", "user.email", "atlas-quality@example.invalid")

    state_path = root / STATE_PATH
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"architecture": {}, "requirements": {}}) + "\n",
        encoding="utf-8",
    )

    entrypoint_path = root / ENTRYPOINT_PATH
    entrypoint_path.parent.mkdir(parents=True, exist_ok=True)
    entrypoint_path.write_text(entrypoint, encoding="utf-8")

    _git(root, "add", "-A")
    _git(root, "commit", "-m", "Create quality intelligence fixture")

    head = _git(root, "rev-parse", "HEAD")
    tree = _git(root, "rev-parse", "HEAD^{tree}")
    state_blob = _git(root, "rev-parse", f"HEAD:{STATE_PATH}")
    entrypoint_blob = _git(root, "rev-parse", f"HEAD:{ENTRYPOINT_PATH}")

    raw_tree = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", "--full-tree", "HEAD"],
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

        entries.append({
            "path": raw_path.decode("utf-8"),
            "mode": mode,
            "object_type": object_type,
            "object_sha": object_sha,
        })

    return AtlasContext(
        repository_root=root,
        repository=REPOSITORY,
        branch="reos-development",
        branch_tip_sha=head,
        source_commit_sha=head,
        source_tree_sha=tree,
        state_blob_sha=state_blob,
        entrypoint_blob_sha=entrypoint_blob,
        plan_blob_sha=None,
        tracked_entries=tuple(entries),
        t16_snapshot=SimpleNamespace(modules=()),
        source_snapshot_fingerprint=sha256_json({
            "head": head,
            "tree": tree,
            "entries": [
                [item["path"], item["object_sha"]]
                for item in entries
            ],
        }),
    )


class QualityIntelligenceRegressionTests(unittest.TestCase):
    def _run(self, entrypoint: str):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            context = _build_context(root, entrypoint)
            return build_quality_intelligence(context)

    def test_managed_original_plus_wrapper_is_valid_static_contract(self):
        result = self._run(_managed_entrypoint())

        self.assertEqual(result.status.value, "PARTIAL")
        self.assertEqual(result.errors, ())

        record = result.records[0]
        self.assertTrue(
            record["required_behavior_coverage"]["coverage_complete"]
        )
        self.assertTrue(
            record["policy_owner"]["startup_instructions_exposure_validated"]
        )
        self.assertEqual(
            record["behavior_acceptance"][
                "external_chatgpt_behavior_acceptance_status"
            ],
            "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN",
        )

    def test_unmanaged_later_startup_definition_is_rejected(self):
        result = self._run(_managed_entrypoint(shadowed=True))

        self.assertNotEqual(result.status.value, "PARTIAL")
        self.assertTrue(result.errors)
        self.assertFalse(
            result.records[0]["policy_owner"][
                "startup_instructions_exposure_validated"
            ]
        )

    def test_missing_quality_contract_is_unknown_not_verified(self):
        result = self._run(
            "def startup_instructions():\n    return {}\n"
        )

        self.assertEqual(result.status.value, "UNKNOWN")
        self.assertTrue(result.errors)
        self.assertFalse(
            result.records[0]["required_behavior_coverage"][
                "coverage_complete"
            ]
        )

    def test_contract_outside_managed_block_is_rejected(self):
        contract = {name: True for name in REQUIRED_BEHAVIORS}
        source = (
            f"PROACTIVE_ENGINEERING_QUALITY_CONTRACT = {contract!r}\n"
            "def startup_instructions():\n"
            "    return {}\n"
        )

        result = self._run(source)

        self.assertEqual(result.status.value, "UNKNOWN")
        self.assertTrue(result.errors)
        self.assertFalse(
            result.records[0]["policy_owner"][
                "contract_assignment_inside_managed_block"
            ]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
