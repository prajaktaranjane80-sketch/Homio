
from __future__ import annotations

import tempfile
import unittest

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from intelligence.contracts import (
    AtlasContext,
    CANONICAL_BRANCH,
    REPOSITORY_FULL_NAME,
)

from intelligence.acrl_integration import (
    build_integration_bundle,
    clear_integration_cache,
)

from intelligence.acrl_integration.models import (
    OwnerOutcome,
    PipelineBundle,
)

from intelligence.acrl_integration.source_delta import (
    _parse_name_status_z,
)


class ACRLIntegrationPackageTests(unittest.TestCase):
    def setUp(self):
        clear_integration_cache()

    def tearDown(self):
        clear_integration_cache()

    @staticmethod
    def make_context(
        root: Path,
        *,
        state_blob_sha: str = "d" * 40,
        snapshot_fingerprint: str = "f" * 64,
    ) -> AtlasContext:
        return AtlasContext(
            repository_root=root,
            repository=REPOSITORY_FULL_NAME,
            branch=CANONICAL_BRANCH,
            branch_tip_sha="a" * 40,
            source_commit_sha="b" * 40,
            source_tree_sha="c" * 40,
            state_blob_sha=state_blob_sha,
            entrypoint_blob_sha="e" * 40,
            plan_blob_sha=None,
            tracked_entries=(),
            t16_snapshot=SimpleNamespace(
                fingerprint="1" * 64
            ),
            source_snapshot_fingerprint=snapshot_fingerprint,
        )

    def test_package_exports_both_required_pipeline_functions(self):
        self.assertTrue(callable(build_integration_bundle))
        self.assertTrue(callable(clear_integration_cache))

    def test_owner_outcomes_keep_failure_classes_distinct(self):
        statuses = {
            OwnerOutcome("T17", "CURRENT").to_dict()["status"],
            OwnerOutcome("T17", "PARTIAL").to_dict()["status"],
            OwnerOutcome("T17", "UNAVAILABLE").to_dict()["status"],
            OwnerOutcome("T17", "MALFORMED").to_dict()["status"],
            OwnerOutcome("T17", "FAILED").to_dict()["status"],
        }

        self.assertEqual(
            statuses,
            {
                "CURRENT",
                "PARTIAL",
                "UNAVAILABLE",
                "MALFORMED",
                "FAILED",
            },
        )

    def test_source_delta_parser_preserves_deleted_and_renamed_paths(self):
        raw = (
            b"M\0src/modified.py\0"
            b"A\0src/added.py\0"
            b"D\0src/deleted.py\0"
            b"R100\0src/old_name.py\0src/new_name.py\0"
        )

        changed, deleted = _parse_name_status_z(raw)

        self.assertEqual(
            changed,
            (
                "src/added.py",
                "src/modified.py",
                "src/new_name.py",
            ),
        )

        self.assertEqual(
            deleted,
            (
                "src/deleted.py",
                "src/old_name.py",
            ),
        )

    def test_exact_same_snapshot_reuses_one_pipeline_bundle(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = self.make_context(
                Path(temporary)
            )

            def make_bundle(_context, key):
                return PipelineBundle(
                    cache_key=key,
                    owner_outcomes={},
                    module_results={},
                    state_context=None,
                    resume_context=None,
                    change_test_context=None,
                    evidence_continuity_context=None,
                    errors=(),
                )

            with patch(
                "intelligence.acrl_integration.pipeline._build_bundle",
                side_effect=make_bundle,
            ) as builder:
                first = build_integration_bundle(context)
                second = build_integration_bundle(context)

            self.assertIs(first, second)
            self.assertEqual(builder.call_count, 1)

    def test_changed_state_source_invalidates_cached_bundle(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = self.make_context(
                Path(temporary)
            )

            changed_context = replace(
                context,
                state_blob_sha="9" * 40,
                source_snapshot_fingerprint="8" * 64,
            )

            def make_bundle(_context, key):
                return PipelineBundle(
                    cache_key=key,
                    owner_outcomes={},
                    module_results={},
                    state_context=None,
                    resume_context=None,
                    change_test_context=None,
                    evidence_continuity_context=None,
                    errors=(),
                )

            with patch(
                "intelligence.acrl_integration.pipeline._build_bundle",
                side_effect=make_bundle,
            ) as builder:
                first = build_integration_bundle(context)
                second = build_integration_bundle(changed_context)

            self.assertIsNot(first, second)
            self.assertEqual(builder.call_count, 2)

    def test_clear_cache_forces_one_new_snapshot_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = self.make_context(
                Path(temporary)
            )

            def make_bundle(_context, key):
                return PipelineBundle(
                    cache_key=key,
                    owner_outcomes={},
                    module_results={},
                    state_context=None,
                    resume_context=None,
                    change_test_context=None,
                    evidence_continuity_context=None,
                    errors=(),
                )

            with patch(
                "intelligence.acrl_integration.pipeline._build_bundle",
                side_effect=make_bundle,
            ) as builder:
                first = build_integration_bundle(context)

                clear_integration_cache()

                second = build_integration_bundle(context)

            self.assertIsNot(first, second)
            self.assertEqual(builder.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
