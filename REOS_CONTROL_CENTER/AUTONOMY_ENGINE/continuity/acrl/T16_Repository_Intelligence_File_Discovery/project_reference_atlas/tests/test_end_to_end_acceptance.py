from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from intelligence.contracts import AtlasContext, sha256_json
from intelligence.integrity_validation import atlas_fingerprint
from project_reference_atlas import build_atlas_from_context

REPOSITORY = "prajaktaranjane80-sketch/Homio"

STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
PLAN_PATH = (
    "REOS_CONTROL_CENTER/architecture/"
    "PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
)
GENERATION_PLAN_PATH = (
    "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan"
)
SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
GENERATOR_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "project_reference_atlas/project_reference_atlas.py"
)


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args],
        cwd=root,
        text=True,
    ).strip()


def _find_live_schema() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / SCHEMA_PATH
        if candidate.is_file():
            return candidate
    raise AssertionError("The checked-in Atlas schema could not be located.")


class EndToEndAtlasAcceptanceTests(unittest.TestCase):
    def _fixture_repository(self, root: Path) -> None:
        _git(root, "init", "-b", "reos-development")
        _git(root, "config", "user.name", "Atlas Acceptance")
        _git(root, "config", "user.email", "atlas@example.invalid")
        _git(
            root,
            "remote",
            "add",
            "origin",
            "https://github.com/prajaktaranjane80-sketch/Homio.git",
        )

        state = {
            "architecture": {
                "approved": [
                    {
                        "id": "ARCH-ACCEPTANCE-001",
                        "name": "Synthetic approved architecture",
                        "status": "APPROVED",
                    }
                ],
                "pending": [],
                "locked": True,
            },
            "requirements": {
                "business": [
                    {
                        "id": "BUS-ACCEPTANCE-001",
                        "text": "Preserve exact lead enquiry ownership.",
                    }
                ],
                "technical": [
                    "Record auditable source evidence.",
                ],
            },
        }

        state_file = root / STATE_PATH
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(
            json.dumps(state, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        entrypoint = root / ENTRYPOINT_PATH
        entrypoint.parent.mkdir(parents=True, exist_ok=True)
        entrypoint.write_text(
            """ACRL_OWNER_ROUTING = {
    "bootstrap": "acrl_t07",
    "resume_and_repository_context": "acrl_t14",
}

def startup_instructions():
    return {"mode": "synthetic-test"}
""",
            encoding="utf-8",
        )

        plan = root / PLAN_PATH
        plan.parent.mkdir(parents=True, exist_ok=True)
        plan.write_text(
            "# Atlas implementation plan\n",
            encoding="utf-8",
        )

        generation_plan = root / GENERATION_PLAN_PATH
        generation_plan.parent.mkdir(parents=True, exist_ok=True)
        generation_plan.write_text(
            "Synthetic modular Atlas plan.\n",
            encoding="utf-8",
        )

        schema = root / SCHEMA_PATH
        schema.parent.mkdir(parents=True, exist_ok=True)
        schema.write_bytes(_find_live_schema().read_bytes())

        generator = root / GENERATOR_PATH
        generator.parent.mkdir(parents=True, exist_ok=True)
        generator.write_text(
            '"""Synthetic generator path for source provenance."""\n',
            encoding="utf-8",
        )

        architecture_doc = root / "REOS_CONTROL_CENTER/architecture/MASTER.md"
        architecture_doc.write_text(
            "# Master architecture\n"
            "Canonical state: `../data/state.json`\n",
            encoding="utf-8",
        )

        acrl_root = (
            root
            / "REOS_CONTROL_CENTER"
            / "AUTONOMY_ENGINE"
            / "continuity"
            / "acrl"
        )
        for name in (
            "T07_New_Chat_Bootstrap",
            "T14_Repository_Intelligence_Context",
            "T14_Full_Regression",
        ):
            directory = acrl_root / name
            directory.mkdir(parents=True, exist_ok=True)

            # Every numbered ACRL owner must be an explicit tracked package.
            (directory / "__init__.py").write_text(
                '"""Synthetic ACRL owner package boundary."""\n',
                encoding="utf-8",
            )
            (directory / "owner.py").write_text(
                "OWNER_PRESENT = True\n",
                encoding="utf-8",
            )

        (root / "fixture").mkdir(exist_ok=True)
        (root / "fixture" / "alpha.py").write_text(
            "import fixture.beta\n",
            encoding="utf-8",
        )
        (root / "fixture" / "beta.py").write_text(
            "VALUE = 1\n",
            encoding="utf-8",
        )

        (root / "tests").mkdir(exist_ok=True)
        (root / "tests" / "test_alpha.py").write_text(
            "import fixture.alpha\n",
            encoding="utf-8",
        )

        # A deliberately non-secret marker verifies sensitive path redaction.
        (root / ".env").write_text(
            "ATLAS_TEST_SENTINEL=NOT_A_SECRET\n",
            encoding="utf-8",
        )

        _git(root, "add", "-A")
        _git(root, "commit", "-m", "Create Atlas acceptance fixture")

    def _make_context(self, root: Path) -> AtlasContext:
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

            suffix = Path(path).suffix.casefold()

            if path.startswith("tests/") or Path(path).name.startswith("test_"):
                category = "TEST"
                source_kind = "TEST"
            elif suffix in {".md", ".rst", ".txt"}:
                category = "DOCUMENT"
                source_kind = "DOCUMENTATION"
            elif suffix in {".py", ".pyi"}:
                category = "CODE"
                source_kind = "PYTHON"
            elif suffix in {".json", ".yaml", ".yml"}:
                category = "CONFIG"
                source_kind = "CONFIGURATION"
            else:
                category = "DATA"
                source_kind = "DATA"

            entries.append({
                "path": path,
                "mode": mode,
                "object_type": object_type,
                "object_sha": object_sha,
                "byte_size": size,
                "is_symlink": mode == "120000",
                "is_submodule": mode == "160000",
                "category": category,
                "source_kind": source_kind,
                "authority_classification": "UNKNOWN",
                "risk_classification": (
                    "SENSITIVE" if path == ".env" else "NORMAL"
                ),
                "classification_evidence": "SYNTHETIC_GIT_TREE_FIXTURE",
                "owner": {
                    "status": "UNKNOWN",
                    "owner_id": None,
                    "source_path": None,
                    "source_blob_sha": None,
                },
                "domains": [],
            })

        lookup = {item["path"]: item for item in entries}
        head = _git(root, "rev-parse", "HEAD")
        tree_sha = _git(root, "rev-parse", "HEAD^{tree}")

        t16_snapshot = SimpleNamespace(
            modules=(
                SimpleNamespace(
                    module_name="fixture.alpha",
                    relative_path="fixture/alpha.py",
                    imports=("fixture.beta",),
                    parse_valid=True,
                ),
                SimpleNamespace(
                    module_name="fixture.beta",
                    relative_path="fixture/beta.py",
                    imports=(),
                    parse_valid=True,
                ),
                SimpleNamespace(
                    module_name="tests.test_alpha",
                    relative_path="tests/test_alpha.py",
                    imports=("fixture.alpha",),
                    parse_valid=True,
                ),
            ),
            fingerprint="a" * 64,
            excluded_paths=(),
        )

        return AtlasContext(
            repository_root=root,
            repository=REPOSITORY,
            branch="reos-development",
            branch_tip_sha=head,
            source_commit_sha=head,
            source_tree_sha=tree_sha,
            state_blob_sha=lookup[STATE_PATH]["object_sha"],
            entrypoint_blob_sha=lookup[ENTRYPOINT_PATH]["object_sha"],
            plan_blob_sha=lookup[PLAN_PATH]["object_sha"],
            tracked_entries=tuple(entries),
            t16_snapshot=t16_snapshot,
            t16_metadata={},
            source_snapshot_fingerprint=sha256_json({
                "head": head,
                "tree": tree_sha,
                "entries": [
                    [item["path"], item["object_sha"]]
                    for item in entries
                ],
            }),
        )

    def test_full_modular_generation_is_deterministic_and_read_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._fixture_repository(root)
            context = self._make_context(root)

            state_before = (root / STATE_PATH).read_bytes()
            atlas_one = build_atlas_from_context(context)
            state_after_one = (root / STATE_PATH).read_bytes()
            atlas_two = build_atlas_from_context(context)
            state_after_two = (root / STATE_PATH).read_bytes()

        self.assertEqual(state_before, state_after_one)
        self.assertEqual(state_before, state_after_two)

        self.assertEqual(atlas_one["atlas_schema_version"], "2.0.0")
        self.assertEqual(atlas_one["repository"], REPOSITORY)
        self.assertTrue(atlas_one["coverage"]["inventory_complete"])

        integrity_errors = atlas_one.get(
            "integrity_validation",
            {},
        ).get("errors", [])

        self.assertNotEqual(
            atlas_one["status"],
            "INVALID",
            msg=(
                "Atlas integrity validation failed: "
                + json.dumps(
                    integrity_errors,
                    ensure_ascii=False,
                    sort_keys=True,
                )
            ),
        )

        self.assertEqual(
            atlas_one["integrity"]["sha256"],
            atlas_fingerprint(atlas_one),
        )
        metrics = atlas_one["serialization_metrics"]
        pretty = (
            json.dumps(atlas_one, indent=2, ensure_ascii=False, allow_nan=False)
            + "\n"
        ).encode("utf-8")
        compact = json.dumps(
            atlas_one,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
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
            for key, value in atlas_one.items()
        }
        self.assertEqual(metrics["pretty_printed_bytes"], len(pretty))
        self.assertEqual(metrics["compact_bytes"], len(compact))
        self.assertEqual(
            metrics["section_bytes"],
            dict(sorted(section_bytes.items())),
        )
        self.assertEqual(
            atlas_one["integrity"]["sha256"],
            atlas_two["integrity"]["sha256"],
        )

    def test_sensitive_path_names_are_redacted_without_losing_inventory_count(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._fixture_repository(root)
            context = self._make_context(root)
            atlas = build_atlas_from_context(context)

        paths = [
            item["path"]
            for item in atlas["inventory"]["entries"]
        ]

        self.assertNotIn(".env", paths)
        self.assertTrue(any(
            item.get("sensitive_path_redacted") is True
            for item in atlas["inventory"]["entries"]
        ))
        self.assertEqual(
            len(atlas["inventory"]["entries"]),
            atlas["coverage"]["tracked_entry_count"],
        )

    def test_t14_context_and_full_regression_remain_separate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._fixture_repository(root)
            context = self._make_context(root)
            atlas = build_atlas_from_context(context)

        ownership_module = next(
            item
            for item in atlas["modules"]
            if item["module"] == "ownership_intelligence"
        )
        owners = ownership_module["records"][0]["owners"]
        t14 = [item for item in owners if item["family"] == "T14"]

        expected_t14_directories = {
            "T14_Full_Regression",
            "T14_Repository_Intelligence_Context",
        }
        self.assertEqual(
            {item["directory_name"] for item in t14},
            expected_t14_directories,
        )
        self.assertEqual(
            len({item["owner_directory"] for item in t14}),
            2,
        )
        for owner in t14:
            self.assertEqual(
                owner["package_boundary_status"],
                "EXPLICIT_PACKAGE_BOUNDARY",
            )
            self.assertEqual(
                owner["package_initializer_path"],
                owner["owner_directory"] + "/__init__.py",
            )
            self.assertRegex(
                owner["package_initializer_blob_sha"],
                r"^[0-9a-f]{40}$",
            )

    def test_unknown_external_acceptance_is_not_promoted_to_verified(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._fixture_repository(root)
            context = self._make_context(root)
            atlas = build_atlas_from_context(context)

        quality = next(
            item for item in atlas["modules"]
            if item["module"] == "quality_intelligence"
        )

        self.assertEqual(quality["status"], "UNKNOWN")
        self.assertEqual(
            quality["records"][0]["behavior_acceptance"][
                "external_chatgpt_behavior_acceptance_status"
            ],
            "UNKNOWN_NOT_PROVEN_BY_REPOSITORY_SCAN",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
