
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from project_reference_atlas import build_atlas_from_context
from tests.test_end_to_end_acceptance import (
    EndToEndAtlasAcceptanceTests,
    _git,
)


class AtlasSymlinkSecurityTests(unittest.TestCase):
    def test_symlink_target_is_never_followed_or_copied_into_atlas(self):
        fixture = EndToEndAtlasAcceptanceTests()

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
        self.assertEqual(record["category"], "SYMLINK")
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
