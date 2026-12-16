
from types import SimpleNamespace
import unittest

from ..intelligence.acrl_integration.evidence_continuity import (
    _t14_is_current,
    _t23_request_scope,
    _t24_request_scope,
)


class T02EvidenceScopeTests(unittest.TestCase):

    @staticmethod
    def reference(evidence_id, canonical=False):
        return SimpleNamespace(
            evidence_id=evidence_id,
            canonical=canonical,
        )

    def test_t23_uses_canonical_scope_when_canonical_exists(self):
        references = (
            self.reference("canonical-state", True),
            self.reference("checkpoint"),
            self.reference("bootstrap"),
            self.reference("resume"),
        )

        scope = _t23_request_scope(references)

        self.assertEqual(
            tuple(item.evidence_id for item in scope),
            ("canonical-state",),
        )

    def test_t23_preserves_all_references_without_canonical_evidence(self):
        references = (
            self.reference("first"),
            self.reference("second"),
        )

        scope = _t23_request_scope(references)

        self.assertEqual(
            tuple(item.evidence_id for item in scope),
            ("first", "second"),
        )

    def test_t24_receives_exact_t23_request_in_request_order(self):
        references = (
            self.reference("canonical-state", True),
            self.reference("checkpoint"),
            self.reference("bootstrap"),
        )
        request = SimpleNamespace(
            evidence_ids=("canonical-state",),
        )

        scope = _t24_request_scope(references, request)

        self.assertEqual(
            tuple(item.evidence_id for item in scope),
            ("canonical-state",),
        )

    def test_t24_preserves_multiple_requested_canonical_candidates(self):
        references = (
            self.reference("canonical-one", True),
            self.reference("other"),
            self.reference("canonical-two", True),
        )
        request = SimpleNamespace(
            evidence_ids=("canonical-two", "canonical-one"),
        )

        scope = _t24_request_scope(references, request)

        self.assertEqual(
            tuple(item.evidence_id for item in scope),
            ("canonical-two", "canonical-one"),
        )

    def test_t24_rejects_missing_t23_reference(self):
        references = (
            self.reference("canonical-state", True),
        )
        request = SimpleNamespace(
            evidence_ids=("missing-reference",),
        )

        with self.assertRaises(ValueError):
            _t24_request_scope(references, request)

    def test_t24_rejects_duplicate_reference_identity(self):
        references = (
            self.reference("same-id", True),
            self.reference("same-id"),
        )
        request = SimpleNamespace(
            evidence_ids=("same-id",),
        )

        with self.assertRaises(ValueError):
            _t24_request_scope(references, request)

    def test_invalid_t14_manifest_is_not_current_evidence(self):
        assessment = SimpleNamespace(
            decision=SimpleNamespace(value="INVALID_MANIFEST"),
        )

        self.assertFalse(_t14_is_current(assessment))

    def test_fast_resume_t14_assessment_is_current_evidence(self):
        assessment = SimpleNamespace(
            decision=SimpleNamespace(value="FAST_RESUME"),
        )

        self.assertTrue(_t14_is_current(assessment))


if __name__ == "__main__":
    unittest.main()
