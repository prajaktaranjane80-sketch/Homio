from __future__ import annotations

import unittest

from intelligence.contracts import (
    AtlasSecurityError,
    AtlasValidationError,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    canonical_json,
    make_module_result,
    normalize_repo_path,
    sha256_json,
)


class SharedContractBoundaryTests(unittest.TestCase):
    def test_repository_paths_reject_traversal_and_absolute_paths(self):
        for value in (
            "../state.json",
            "a/../../state.json",
            "/etc/passwd",
            "a\\b",
        ):
            with self.subTest(value=value):
                with self.assertRaises(AtlasSecurityError):
                    normalize_repo_path(value)

    def test_repository_path_normalization_preserves_safe_unicode_and_spaces(self):
        self.assertEqual(
            normalize_repo_path(
                "REOS_CONTROL_CENTER/project reference/plan.md"
            ),
            "REOS_CONTROL_CENTER/project reference/plan.md",
        )

    def test_source_reference_requires_exact_git_blob_and_commit_shas(self):
        source = SourceReference(
            "README.md",
            "bad",
            "0" * 40,
            "DOCUMENT",
        )
        with self.assertRaises(AtlasValidationError):
            source.validate()

    def test_current_module_cannot_hide_errors(self):
        result = ModuleResult(
            module="unit",
            status=ModuleStatus.CURRENT,
            errors=("one unresolved source",),
        )
        with self.assertRaises(AtlasValidationError):
            result.validate()

    def test_failed_module_must_supply_a_diagnosis(self):
        result = ModuleResult(
            module="unit",
            status=ModuleStatus.FAILED,
        )
        with self.assertRaises(AtlasValidationError):
            result.validate()

    def test_partial_module_can_preserve_explicit_unresolved_findings(self):
        result = make_module_result(
            "unit",
            ModuleStatus.PARTIAL,
            findings=("owner not found",),
            errors=("one owner remains UNKNOWN",),
        )
        self.assertEqual(result.status, ModuleStatus.PARTIAL)
        self.assertEqual(result.findings, ("owner not found",))

    def test_deterministic_json_and_fingerprint_ignore_mapping_insertion_order(self):
        left = {"a": 1, "b": {"x": True, "y": None}}
        right = {"b": {"y": None, "x": True}, "a": 1}
        self.assertEqual(canonical_json(left), canonical_json(right))
        self.assertEqual(sha256_json(left), sha256_json(right))

    def test_non_finite_numbers_are_rejected(self):
        with self.assertRaises(AtlasValidationError):
            canonical_json({"unsafe": float("nan")})

    def test_json_object_keys_must_be_strings(self):
        with self.assertRaises(AtlasValidationError):
            canonical_json({1: "not allowed"})


if __name__ == "__main__":
    unittest.main()
