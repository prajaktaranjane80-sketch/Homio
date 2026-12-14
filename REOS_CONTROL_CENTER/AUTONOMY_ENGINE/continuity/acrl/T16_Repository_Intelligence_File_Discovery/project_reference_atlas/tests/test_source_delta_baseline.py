
"""Regression tests for version-bound Atlas source-baseline discovery."""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from intelligence.contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
)
from intelligence.integrity_validation import atlas_fingerprint
from intelligence.acrl_integration.source_delta import _previous_source_baseline


class PreviousSourceBaselineTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(".").resolve()
        self.context = SimpleNamespace(
            repository_root=self.root,
            branch_tip_sha="a" * 40,
            repository=REPOSITORY_FULL_NAME,
        )
        self.blob_sha = "b" * 40
        self.previous_source_sha = "c" * 40

    def _payload(self, *, schema_version=ATLAS_SCHEMA_VERSION):
        payload = {
            "atlas_schema_version": schema_version,
            "repository": REPOSITORY_FULL_NAME,
            "source_baseline": {
                "source_commit_sha": self.previous_source_sha,
            },
        }
        payload["integrity"] = {
            "sha256": atlas_fingerprint(payload),
        }
        return payload

    def _baseline(self, payload):
        raw = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

        def fake_git(_root, *args, check=True):
            if args[0] == "rev-parse":
                return self.blob_sha.encode("ascii")
            if args[0] == "cat-file":
                return raw
            raise AssertionError(f"Unexpected Git operation: {args!r}")

        with patch(
            "intelligence.acrl_integration.source_delta._git",
            side_effect=fake_git,
        ):
            return _previous_source_baseline(self.context)

    def test_accepts_exact_checked_in_schema_version(self):
        self.assertEqual(
            self._baseline(self._payload()),
            self.previous_source_sha,
        )

    def test_rejects_old_truncated_schema_version(self):
        self.assertIsNone(
            self._baseline(self._payload(schema_version="2.0")),
        )

    def test_rejects_wrong_repository(self):
        payload = self._payload()
        payload["repository"] = "other/repository"
        payload["integrity"]["sha256"] = atlas_fingerprint(payload)
        self.assertIsNone(self._baseline(payload))

    def test_rejects_invalid_integrity_fingerprint(self):
        payload = self._payload()
        payload["integrity"]["sha256"] = "0" * 64
        self.assertIsNone(self._baseline(payload))

    def test_rejects_invalid_previous_commit_sha(self):
        payload = self._payload()
        payload["source_baseline"]["source_commit_sha"] = "not-a-commit"
        payload["integrity"]["sha256"] = atlas_fingerprint(payload)
        self.assertIsNone(self._baseline(payload))


if __name__ == "__main__":
    unittest.main()
