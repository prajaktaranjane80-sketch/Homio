
from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from intelligence.repository_intelligence import _classify_entry
from project_reference_atlas import build_atlas_from_context
from tests import test_end_to_end_acceptance as _acceptance
from tests.test_end_to_end_acceptance import _git


class AtlasSymlinkSecurityTests(unittest.TestCase):
    def test_symlink_target_is_never_followed_or_copied_into_atlas(self):
        fixture = _acceptance.EndToEndAtlasAcceptanceTests()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            fixture._fixture_repository(root)

            target = root / "private" / "secret-payload.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                "HOMIO_SYMLINK_SECRET_CONTENT_SENTINEL",
                encoding="utf-8",
            )

            symlink = root / "linked-secret.txt"
            symlink.symlink_to(
                Path("private") / "secret-payload.txt"
            )

            _git(root, "add", "-A")
            _git(
                root,
                "commit",
                "-m",
                "Add symlink security acceptance fixture",
            )

            context = fixture._make_context(root)

            normalized_entries = []
            symlink_classification = None

            for entry in context.tracked_entries:
                current = dict(entry)

                if current["path"] == "linked-secret.txt":
                    # Git must identify the link itself, not its target.
                    self.assertEqual(current["mode"], "120000")
                    self.assertTrue(current["is_symlink"])
                    self.assertFalse(current["is_submodule"])

                    # Reuse the actual production classifier.
                    # It must not read or follow the target.
                    classification = _classify_entry(
                        current,
                        {},
                    )

                    self.assertEqual(
                        classification["category"],
                        "SYMLINK",
                    )
                    self.assertEqual(
                        classification["source_kind"],
                        "UNKNOWN",
                    )
                    self.assertEqual(
                        classification["classification_evidence"],
                        "SYMLINK_TARGET_NOT_FOLLOWED",
                    )

                    symlink_classification = classification
                    current.update(classification)

                normalized_entries.append(current)

            self.assertIsNotNone(
                symlink_classification,
                "The exact Git symlink entry was not found.",
            )

            # AtlasContext is immutable. Preserve the same validated
            # snapshot and replace only the test fixture's bad metadata.
            context = replace(
                context,
                tracked_entries=tuple(normalized_entries),
            )

            atlas = build_atlas_from_context(context)

        inventory = atlas["inventory"]["entries"]

        symlink_records = [
            item for item in inventory
            if item["path"] == "linked-secret.txt"
        ]

        self.assertEqual(
            len(symlink_records),
            1,
            "The symlink must remain visible as one tracked inventory record.",
        )

        record = symlink_records[0]

        self.assertTrue(record["is_symlink"])
        self.assertEqual(record["mode"], "120000")
        self.assertEqual(record["category"], "SYMLINK")
        self.assertEqual(record["source_kind"], "UNKNOWN")
        self.assertEqual(
            record["classification_evidence"],
            "SYMLINK_TARGET_NOT_FOLLOWED",
        )

        serialized_atlas = json.dumps(
            atlas,
            sort_keys=True,
            ensure_ascii=False,
        )

        self.assertNotIn(
            "HOMIO_SYMLINK_SECRET_CONTENT_SENTINEL",
            serialized_atlas,
            "The Atlas must never copy symlink target contents.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
