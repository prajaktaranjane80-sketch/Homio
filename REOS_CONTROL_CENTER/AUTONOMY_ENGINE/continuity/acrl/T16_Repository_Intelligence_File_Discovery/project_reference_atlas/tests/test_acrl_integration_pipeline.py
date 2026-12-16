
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

from intelligence.acrl_integration.evidence_continuity import (
    build_evidence_continuity_context,
)

from intelligence.acrl_integration.models import (
    EvidenceContinuityContext,
    OwnerOutcome,
    PipelineBundle,
    ResumeContext,
)

from intelligence.acrl_integration.owner_loader import (
    ACRL_ROOT,
    OWNER_SOURCE_PATHS,
    load_owners,
    source_references,
)

from intelligence.acrl_integration.pipeline import (
    _change_outcomes,
    _evidence_outcomes,
    _resume_outcomes,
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

    @staticmethod
    def clean_t23_result():
        return SimpleNamespace(
            decision=SimpleNamespace(value="RESOLVED"),
            selected_evidence={"evidence_id": "selected-evidence"},
            missing_evidence_ids=(),
            conflicting_evidence=(),
            stale_evidence=(),
            explanation="T23 evidence resolution is current.",
        )

    @staticmethod
    def clean_t24_result():
        return SimpleNamespace(
            decision=SimpleNamespace(value="RECOVERED"),
            snapshot={"recovered": True},
            explanation="T24 continuity recovery is current.",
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

    def test_owner_exception_status_classifies_import_failures_as_unavailable(self):
        from intelligence.acrl_integration.models import (
            owner_exception_status,
        )

        self.assertEqual(
            owner_exception_status(ModuleNotFoundError("missing owner")),
            "UNAVAILABLE",
        )
        self.assertEqual(
            owner_exception_status(FileNotFoundError("missing source")),
            "UNAVAILABLE",
        )

    def test_owner_exception_status_classifies_invalid_contract_as_malformed(self):
        from intelligence.acrl_integration.models import (
            owner_exception_status,
        )

        self.assertEqual(
            owner_exception_status(TypeError("wrong result type")),
            "MALFORMED",
        )
        self.assertEqual(
            owner_exception_status(ValueError("invalid owner result")),
            "MALFORMED",
        )
        self.assertEqual(
            owner_exception_status(KeyError("missing required field")),
            "MALFORMED",
        )

    def test_owner_exception_status_keeps_runtime_failure_distinct(self):
        from intelligence.acrl_integration.models import (
            owner_exception_status,
        )

        self.assertEqual(
            owner_exception_status(RuntimeError("owner runtime failed")),
            "FAILED",
        )

    def test_owner_loader_source_has_one_valid_canonical_module(self):
        loader_path = (
            Path(__file__).resolve().parents[1]
            / "intelligence"
            / "acrl_integration"
            / "owner_loader.py"
        )
        source = loader_path.read_text(encoding="utf-8")

        self.assertEqual(
            source.count("from __future__ import annotations"),
            1,
        )
        self.assertEqual(source.count("OWNER_MODULES = {"), 1)
        self.assertEqual(source.count("__all__ = ["), 1)
        self.assertNotIn("]from __future__ import annotations", source)
        compile(source, str(loader_path), "exec")

    def test_owner_loader_is_lazy_and_memoizes_imported_modules(self):
        fake_module = object()

        with (
            patch(
                "intelligence.acrl_integration.owner_loader.prepare_import_paths"
            ) as prepare,
            patch(
                "intelligence.acrl_integration.owner_loader.importlib.import_module",
                return_value=fake_module,
            ) as importer,
        ):
            owners = load_owners(Path("."))

            prepare.assert_called_once()
            importer.assert_not_called()

            first = owners.t17
            second = owners.t17

            self.assertIs(first, fake_module)
            self.assertIs(second, fake_module)
            importer.assert_called_once()

    def test_missing_optional_owner_does_not_block_other_owner_imports(self):
        fake_core_owner = object()

        def import_side_effect(module_name):
            if module_name.endswith(
                "T17_Change_Impact_Dependency_Analysis.change_impact_analysis"
            ):
                raise ModuleNotFoundError("T17 source is unavailable")

            return fake_core_owner

        with (
            patch(
                "intelligence.acrl_integration.owner_loader.prepare_import_paths"
            ),
            patch(
                "intelligence.acrl_integration.owner_loader.importlib.import_module",
                side_effect=import_side_effect,
            ),
        ):
            owners = load_owners(Path("."))

            with self.assertRaises(ModuleNotFoundError):
                _ = owners.t17

            self.assertIs(owners.t01, fake_core_owner)

    def test_failed_optional_owner_import_is_memoized(self):
        with (
            patch(
                "intelligence.acrl_integration.owner_loader.prepare_import_paths"
            ),
            patch(
                "intelligence.acrl_integration.owner_loader.importlib.import_module",
                side_effect=ModuleNotFoundError("T23 unavailable"),
            ) as importer,
        ):
            owners = load_owners(Path("."))

            with self.assertRaises(ModuleNotFoundError):
                _ = owners.t23_models

            with self.assertRaises(ModuleNotFoundError):
                _ = owners.t23_models

            self.assertEqual(importer.call_count, 1)

    def test_t07_t14_t17_t19_and_t24_source_dependencies_keep_exact_blob_provenance(self):
        requested_keys = ("t07", "t14", "t17", "t24_coordinator")

        expanded_keys = {
            "t07",
            "t14",
            "t17",
            "t19",
            "t19_validation",
            "t24_coordinator",
            "t24_store",
        }

        tracked_entries = []
        expected_paths = set()
        expected_blob_shas = {}

        for index, key in enumerate(sorted(expanded_keys), start=1):
            path = ACRL_ROOT + OWNER_SOURCE_PATHS[key]
            blob_sha = f"{index:040x}"

            tracked_entries.append({
                "path": path,
                "object_sha": blob_sha,
                "mode": "100644",
                "object_type": "blob",
            })

            expected_paths.add(path)
            expected_blob_shas[path] = blob_sha

        context = SimpleNamespace(
            tracked_entries=tuple(tracked_entries),
            source_commit_sha="b" * 40,
        )

        references = source_references(
            context,
            requested_keys,
        )

        actual_paths = {
            reference.path
            for reference in references
        }

        self.assertEqual(actual_paths, expected_paths)

        for reference in references:
            self.assertEqual(
                reference.blob_sha,
                expected_blob_shas[reference.path],
            )
            self.assertEqual(
                reference.source_commit_sha,
                context.source_commit_sha,
            )
            reference.validate()

    def test_t14_malformed_status_is_preserved_by_pipeline(self):
        context = ResumeContext(
            t12_report=None,
            t14_assessment=None,
            live_snapshot={},
            status="PARTIAL",
            errors=("T14 manifest is malformed.",),
            t14_status="MALFORMED",
            t14_reason="T14 manifest is malformed.",
            t14_error_type="ValueError",
        )

        outcome = _resume_outcomes(context)["T14"]

        self.assertEqual(outcome.status, "MALFORMED")
        self.assertEqual(outcome.error_type, "ValueError")
        self.assertIn("malformed", outcome.reason)

    def test_t14_unavailable_status_is_not_promoted_to_current(self):
        context = ResumeContext(
            t12_report=None,
            t14_assessment=None,
            live_snapshot={},
            status="PARTIAL",
            errors=("T14 manifest is unavailable.",),
            t14_status="UNAVAILABLE",
            t14_reason="T14 manifest is unavailable.",
            t14_error_type="FileNotFoundError",
        )

        outcome = _resume_outcomes(context)["T14"]

        self.assertEqual(outcome.status, "UNAVAILABLE")
        self.assertEqual(
            outcome.error_type,
            "FileNotFoundError",
        )

    def test_t17_and_t19_failure_classes_remain_independent(self):
        context = SimpleNamespace(
            t17_report=None,
            t19_plan=None,
            t17_status="UNAVAILABLE",
            t19_status="BLOCKED",
            errors=(
                "T17: ModuleNotFoundError: T17 owner unavailable",
                "T19 was blocked because T17 could not run.",
            ),
        )

        outcomes = _change_outcomes(context)

        self.assertEqual(
            outcomes["T17"].status,
            "UNAVAILABLE",
        )
        self.assertEqual(
            outcomes["T17"].error_type,
            "ModuleNotFoundError",
        )
        self.assertEqual(
            outcomes["T19"].status,
            "BLOCKED",
        )

    def test_t23_unavailable_owner_blocks_t24_without_becoming_failed(self):
        context = EvidenceContinuityContext(
            t23_result=None,
            t24_result=None,
            resolution_store=None,
            evidence_items=(),
            status="PARTIAL",
            errors=("T23 owner is unavailable.",),
            t23_status="UNAVAILABLE",
            t23_reason="T23 owner is unavailable.",
            t23_error_type="ModuleNotFoundError",
            t24_status="BLOCKED",
            t24_reason="T24 requires T23 evidence.",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "UNAVAILABLE",
        )
        self.assertEqual(
            outcomes["T23"].error_type,
            "ModuleNotFoundError",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "BLOCKED",
        )

    def test_t23_malformed_owner_response_is_preserved(self):
        context = EvidenceContinuityContext(
            t23_result=None,
            t24_result=None,
            resolution_store=None,
            evidence_items=(),
            status="PARTIAL",
            errors=("T23 result contract is invalid.",),
            t23_status="MALFORMED",
            t23_reason="T23 result contract is invalid.",
            t23_error_type="TypeError",
            t24_status="BLOCKED",
            t24_reason="T24 requires a validated T23 result.",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "MALFORMED",
        )
        self.assertEqual(
            outcomes["T23"].error_type,
            "TypeError",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "BLOCKED",
        )

    def test_t23_runtime_failure_is_preserved(self):
        context = EvidenceContinuityContext(
            t23_result=None,
            t24_result=None,
            resolution_store=None,
            evidence_items=(),
            status="PARTIAL",
            errors=("T23 coordinator failed.",),
            t23_status="FAILED",
            t23_reason="T23 coordinator failed.",
            t23_error_type="RuntimeError",
            t24_status="BLOCKED",
            t24_reason="T24 requires a validated T23 result.",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "FAILED",
        )
        self.assertEqual(
            outcomes["T23"].error_type,
            "RuntimeError",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "BLOCKED",
        )

    def test_t23_partial_result_does_not_hide_valid_t24_recovery(self):
        t23 = self.clean_t23_result()
        t23.missing_evidence_ids = ("missing-evidence",)

        context = EvidenceContinuityContext(
            t23_result=t23,
            t24_result=self.clean_t24_result(),
            resolution_store=object(),
            evidence_items=(),
            status="PARTIAL",
            errors=("T23 has unresolved evidence.",),
            t23_status="PARTIAL",
            t23_reason="T23 has unresolved evidence.",
            t24_status="CURRENT",
            t24_reason="T24 recovered the continuity snapshot.",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "PARTIAL",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "CURRENT",
        )

    def test_t24_unavailable_is_not_collapsed_into_blocked_or_failed(self):
        context = EvidenceContinuityContext(
            t23_result=self.clean_t23_result(),
            t24_result=None,
            resolution_store=object(),
            evidence_items=(),
            status="PARTIAL",
            errors=("T24 owner is unavailable.",),
            t23_status="CURRENT",
            t23_reason="T23 resolution is current.",
            t24_status="UNAVAILABLE",
            t24_reason="T24 owner is unavailable.",
            t24_error_type="ModuleNotFoundError",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "CURRENT",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "UNAVAILABLE",
        )
        self.assertEqual(
            outcomes["T24"].error_type,
            "ModuleNotFoundError",
        )

    def test_t24_malformed_response_is_preserved_independently_of_t23(self):
        context = EvidenceContinuityContext(
            t23_result=self.clean_t23_result(),
            t24_result=None,
            resolution_store=object(),
            evidence_items=(),
            status="PARTIAL",
            errors=("T24 recovery result is malformed.",),
            t23_status="CURRENT",
            t23_reason="T23 resolution is current.",
            t24_status="MALFORMED",
            t24_reason="T24 recovery result is malformed.",
            t24_error_type="ValueError",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "CURRENT",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "MALFORMED",
        )
        self.assertEqual(
            outcomes["T24"].error_type,
            "ValueError",
        )

    def test_t24_runtime_failure_is_preserved_independently_of_t23(self):
        context = EvidenceContinuityContext(
            t23_result=self.clean_t23_result(),
            t24_result=None,
            resolution_store=object(),
            evidence_items=(),
            status="PARTIAL",
            errors=("T24 coordinator failed.",),
            t23_status="CURRENT",
            t23_reason="T23 resolution is current.",
            t24_status="FAILED",
            t24_reason="T24 coordinator failed.",
            t24_error_type="RuntimeError",
        )

        outcomes = _evidence_outcomes(context)

        self.assertEqual(
            outcomes["T23"].status,
            "CURRENT",
        )
        self.assertEqual(
            outcomes["T24"].status,
            "FAILED",
        )
        self.assertEqual(
            outcomes["T24"].error_type,
            "RuntimeError",
        )

    def test_t23_import_failure_is_not_reported_as_failed(self):
        with patch(
            "intelligence.acrl_integration.evidence_continuity._build_t23",
            side_effect=ModuleNotFoundError("T23 owner is unavailable"),
        ):
            context = build_evidence_continuity_context(
                None,
                None,
                None,
                None,
            )

        self.assertEqual(
            context.t23_status,
            "UNAVAILABLE",
        )
        self.assertEqual(
            context.t23_error_type,
            "ModuleNotFoundError",
        )
        self.assertEqual(
            context.t24_status,
            "BLOCKED",
        )

    def test_t24_malformed_failure_does_not_erase_valid_t23_result(self):
        t23 = self.clean_t23_result()
        request = SimpleNamespace(
            resolution_id="ATLAS-T23-test",
        )
        store = object()

        with (
            patch(
                "intelligence.acrl_integration.evidence_continuity._build_t23",
                return_value=(t23, (), request, store),
            ),
            patch(
                "intelligence.acrl_integration.evidence_continuity._build_t24",
                side_effect=ValueError("invalid T24 recovery result"),
            ),
        ):
            context = build_evidence_continuity_context(
                None,
                None,
                None,
                None,
            )

        self.assertIs(context.t23_result, t23)
        self.assertEqual(context.t23_status, "CURRENT")
        self.assertIsNone(context.t23_error_type)

        self.assertIsNone(context.t24_result)
        self.assertEqual(context.t24_status, "MALFORMED")
        self.assertEqual(context.t24_error_type, "ValueError")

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
