from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = next(
    (
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "REOS_CONTROL_CENTER/data/state.json").is_file()
    ),
    None,
)

if ROOT is None:
    raise RuntimeError("Canonical HOMIO repository root was not found.")

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from intelligence.contracts import AtlasContext
from intelligence.research_intelligence import (
    RESEARCH_OWNER_FILES,
    RESEARCH_ROOT,
    build_research_intelligence,
)
from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.research.research_cache import (
    ResearchCache,
    ResearchCacheCorruptError,
)
from REOS_CONTROL_CENTER.AUTONOMY_ENGINE.research.research_gate import (
    ResearchEvidence,
    ResearchGate,
    ResearchRequirement,
)


REPOSITORY = "prajaktaranjane80-sketch/Homio"
BRANCH = "reos-development"
NOW = "2026-12-31T10:00:00Z"
RETRIEVED_AT = "2026-12-31T09:00:00Z"
VALIDATED_AT = "2026-12-31T09:05:00Z"


def canonical_fingerprint(value: object) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")

    return hashlib.sha256(raw).hexdigest()


class ResearchEvidenceReuseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "fixture-repository"
        self.root.mkdir(parents=True)

        self.context = self._build_context()

    def tearDown(self):
        self.temporary.cleanup()

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        return result.stdout.strip()

    def _build_context(self) -> AtlasContext:
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "init",
                "-b",
                BRANCH,
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        self._git("config", "user.name", "HOMIO Research Test")
        self._git(
            "config",
            "user.email",
            "research-tests@example.invalid",
        )

        for filename in RESEARCH_OWNER_FILES:
            source = ROOT / RESEARCH_ROOT / filename
            destination = (
                self.root
                / RESEARCH_ROOT
                / filename
            )

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            destination.write_bytes(source.read_bytes())

        self._git("add", "-A")
        self._git(
            "commit",
            "-m",
            "Create exact research-owner test fixture",
        )

        commit_sha = self._git("rev-parse", "HEAD")
        tree_sha = self._git("rev-parse", "HEAD^{tree}")

        tracked_entries = []

        for line in self._git("ls-tree", "-r", "HEAD").splitlines():
            metadata, path = line.split("\t", 1)
            mode, object_type, object_sha = metadata.split()

            tracked_entries.append({
                "path": path,
                "mode": mode,
                "type": object_type,
                "object_sha": object_sha,
            })

        context = AtlasContext(
            repository_root=self.root,
            repository=REPOSITORY,
            branch=BRANCH,
            branch_tip_sha=commit_sha,
            source_commit_sha=commit_sha,
            source_tree_sha=tree_sha,
            state_blob_sha="a" * 40,
            entrypoint_blob_sha="b" * 40,
            plan_blob_sha=None,
            tracked_entries=tuple(tracked_entries),
            t16_snapshot=None,
            source_snapshot_fingerprint=canonical_fingerprint({
                "commit": commit_sha,
                "tree": tree_sha,
            }),
        )

        context.validate()
        return context

    def _input_source_identity(self) -> list[dict[str, str]]:
        entries = {
            item["path"]: item
            for item in self.context.tracked_entries
        }

        result = []

        for filename in RESEARCH_OWNER_FILES:
            path = f"{RESEARCH_ROOT}/{filename}"
            entry = entries[path]

            result.append({
                "path": path,
                "blob_sha": entry["object_sha"],
                "authority": "EXISTING_HOMIO_RESEARCH_OWNER",
            })

        return result

    @staticmethod
    def _finding(
        conclusion: str = "The documented security control is required.",
    ) -> dict:
        return {
            "conclusion": conclusion,
            "decision_supported": "REQ-009",
            "verification_method": "Official source checked and validated.",
            "topics": ["security_guidance"],
        }

    def _put_reusable(
        self,
        cache: ResearchCache,
        *,
        query: str,
        category: str = "security_guidance",
        scope: dict | None = None,
        input_source_identity: list[dict] | None = None,
        source_identity: list[dict] | None = None,
        retrieved_at: str = RETRIEVED_AT,
        max_age_seconds: int = 86_400,
        finding: dict | None = None,
    ) -> str:
        active_finding = finding or self._finding()

        evidence_fingerprint = canonical_fingerprint(
            active_finding
        )

        return cache.put_reusable(
            query=query,
            category=category,
            scope=scope or {
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=(
                input_source_identity
                or self._input_source_identity()
            ),
            source_identity=(
                source_identity
                or [
                    {
                        "url": (
                            "https://docs.example.com/"
                            "security-guidance"
                        ),
                        "source_name": "Official security documentation",
                        "authority_tier": "tier_1",
                    }
                ]
            ),
            finding=active_finding,
            retrieved_at=retrieved_at,
            freshness_rule={
                "max_age_seconds": max_age_seconds,
                "policy_id": "RESEARCH_T04_TEST_POLICY",
            },
            validation_provenance={
                "status": "VERIFIED",
                "validator": "T23_Reference_Evidence_Resolution_Engine",
                "method": "SOURCE_IDENTITY_AND_FINDING_VALIDATION",
                "validated_at": VALIDATED_AT,
                "evidence_fingerprint": evidence_fingerprint,
            },
            requirement_id="REQ-009",
        )

    def test_same_query_scope_and_owner_sources_reuse_same_finding(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        key = self._put_reusable(
            cache,
            query="Security guidance",
        )

        first = cache.get_reusable(
            query="Security guidance",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=self._input_source_identity(),
            requirement_id="REQ-009",
            now=NOW,
        )

        second = cache.get_reusable(
            query="Security guidance",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=self._input_source_identity(),
            requirement_id="REQ-009",
            now=NOW,
        )

        self.assertEqual(first["status"], "REUSED")
        self.assertEqual(second["status"], "REUSED")
        self.assertEqual(first["cache_key"], key)
        self.assertEqual(second["cache_key"], key)
        self.assertEqual(
            first["record"]["record_fingerprint"],
            second["record"]["record_fingerprint"],
        )

    def test_scope_change_cannot_reuse_previous_finding(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        self._put_reusable(
            cache,
            query="Security guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
                "market": "global",
            },
        )

        result = cache.get_reusable(
            query="Security guidance",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
                "market": "india",
            },
            input_source_identity=self._input_source_identity(),
            requirement_id="REQ-009",
            now=NOW,
        )

        self.assertEqual(result["status"], "MISS")

    def test_research_owner_blob_change_cannot_reuse_old_finding(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        original = self._input_source_identity()

        self._put_reusable(
            cache,
            query="Security guidance",
            input_source_identity=original,
        )

        changed = [dict(item) for item in original]
        changed[0]["blob_sha"] = "f" * 40

        result = cache.get_reusable(
            query="Security guidance",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=changed,
            requirement_id="REQ-009",
            now=NOW,
        )

        self.assertEqual(result["status"], "MISS")

    def test_changed_source_invalidates_only_dependent_findings(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        self._put_reusable(
            cache,
            query="Finding about source A",
            category="security_guidance",
            source_identity=[
                {
                    "path": "docs/source-a.md",
                    "blob_sha": "1" * 40,
                }
            ],
        )

        self._put_reusable(
            cache,
            query="Finding about source B",
            category="security_guidance",
            source_identity=[
                {
                    "path": "docs/source-b.md",
                    "blob_sha": "2" * 40,
                }
            ],
        )

        outcome = cache.invalidate_changed_sources(
            ("docs/source-a.md",)
        )

        self.assertEqual(outcome["invalidated_count"], 1)
        self.assertEqual(outcome["retained_count"], 1)

        source_a = cache.get_reusable(
            query="Finding about source A",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=self._input_source_identity(),
            requirement_id="REQ-009",
            now=NOW,
        )

        source_b = cache.get_reusable(
            query="Finding about source B",
            category="security_guidance",
            scope={
                "repository": REPOSITORY,
                "branch": BRANCH,
            },
            input_source_identity=self._input_source_identity(),
            requirement_id="REQ-009",
            now=NOW,
        )

        self.assertEqual(source_a["status"], "MISS")
        self.assertEqual(source_b["status"], "REUSED")

    def test_gate_rejects_expired_evidence_even_when_verified_is_true(self):
        gate = ResearchGate()

        finding = self._finding()
        evidence_fingerprint = canonical_fingerprint(finding)

        evidence = ResearchEvidence(
            sources=("https://docs.example.com/security-guidance",),
            topics=("security_guidance",),
            verified=True,
            metadata={
                "source_identity": [
                    {
                        "url": "https://docs.example.com/security-guidance",
                        "authority_tier": "tier_1",
                    }
                ],
                "scope_fingerprint": "c" * 64,
                "retrieved_at": "2026-12-30T08:00:00Z",
                "expires_at": "2026-12-30T09:00:00Z",
                "freshness_status": "CURRENT",
                "freshness_rule": {
                    "max_age_seconds": 3600,
                },
                "validation_provenance": {
                    "status": "VERIFIED",
                    "validator": "T23",
                    "method": "SOURCE_VALIDATION",
                    "validated_at": "2026-12-30T08:05:00Z",
                    "evidence_fingerprint": evidence_fingerprint,
                },
                "evidence_fingerprint": evidence_fingerprint,
                "record_fingerprint": "d" * 64,
            },
        )

        result = gate.evaluate(
            ResearchRequirement(
                required=True,
                required_topics=("security_guidance",),
                require_current_freshness=True,
                require_validation_provenance=True,
                require_source_identity=True,
                required_scope_fingerprint="c" * 64,
            ),
            evidence,
            evaluated_at="2026-12-30T10:00:00Z",
        )

        self.assertFalse(result.allowed)
        self.assertEqual(
            result.reason,
            "research_evidence_stale",
        )

    def test_gate_rejects_missing_validation_provenance(self):
        gate = ResearchGate()

        evidence = ResearchEvidence(
            sources=("https://docs.example.com/security-guidance",),
            topics=("security_guidance",),
            verified=True,
            metadata={
                "source_identity": [
                    {
                        "url": "https://docs.example.com/security-guidance",
                    }
                ],
                "scope_fingerprint": "c" * 64,
                "retrieved_at": "2026-12-31T09:00:00Z",
                "expires_at": "2027-01-01T09:00:00Z",
                "freshness_status": "CURRENT",
                "freshness_rule": {
                    "max_age_seconds": 86_400,
                },
                "record_fingerprint": "d" * 64,
            },
        )

        result = gate.evaluate(
            ResearchRequirement(
                required=True,
                required_topics=("security_guidance",),
                require_current_freshness=True,
                require_validation_provenance=True,
                require_source_identity=True,
            ),
            evidence,
            evaluated_at=NOW,
        )

        self.assertFalse(result.allowed)
        self.assertEqual(
            result.reason,
            "research_validation_provenance_missing",
        )

    def test_corrupt_cache_is_not_treated_as_empty_valid_cache(self):
        path = self.root / "runtime-cache" / "research.json"
        path.parent.mkdir(parents=True)
        path.write_text("{not-json", encoding="utf-8")

        cache = ResearchCache(path)

        with self.assertRaises(ResearchCacheCorruptError):
            cache.get("security guidance")

        result = build_research_intelligence(
            self.context,
            cache_path=path,
            requested_topics=("security guidance",),
            now=NOW,
        )

        data = result.records[0]

        self.assertEqual(
            data["cache"]["status"],
            "INVALID_CHANGED_OR_CORRUPT_AT_READBACK",
        )
        self.assertFalse(
            data["research_policy"]["cache_owner_invoked"]
        )
        self.assertFalse(
            data["research_policy"]["gate_owner_invoked"]
        )

    def test_adapter_invokes_existing_cache_gate_and_t23_owners(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        self._put_reusable(
            cache,
            query="security guidance",
        )

        result = build_research_intelligence(
            self.context,
            cache_path=path,
            requested_topics=("security guidance",),
            now=NOW,
        )

        data = result.records[0]
        topic = data["topics"][0]

        self.assertTrue(
            data["research_policy"]["cache_owner_invoked"]
        )
        self.assertTrue(
            data["research_policy"]["gate_owner_invoked"]
        )
        self.assertTrue(
            data["research_policy"]["t23_evidence_validation_used"]
        )

        self.assertEqual(topic["status"], "REUSED")
        self.assertEqual(topic["t23"]["status"], "VALIDATED")
        self.assertTrue(topic["gate"]["allowed"])
        self.assertEqual(result.status.value, "CURRENT")

        cached = topic["cache"]

        self.assertTrue(cached["source_identity"])
        self.assertTrue(cached["scope_fingerprint"])
        self.assertEqual(cached["retrieved_at"], RETRIEVED_AT)
        self.assertTrue(cached["freshness_rule"])
        self.assertEqual(
            cached["validation_status"],
            "VERIFIED",
        )
        self.assertTrue(cached["validation_provenance"])

    def test_adapter_consumes_t14_invalidated_paths(self):
        path = self.root / "runtime-cache" / "research.json"
        cache = ResearchCache(path)

        self._put_reusable(
            cache,
            query="security guidance",
            source_identity=[
                {
                    "path": "docs/security-guidance.md",
                    "blob_sha": "a" * 40,
                }
            ],
        )

        result = build_research_intelligence(
            self.context,
            cache_path=path,
            requested_topics=("security guidance",),
            invalidated_paths=("docs/security-guidance.md",),
            now=NOW,
        )

        data = result.records[0]

        self.assertEqual(
            data["cache"]["invalidation"]["invalidated_count"],
            1,
        )
        self.assertEqual(
            data["topics"][0]["status"],
            "MISS",
        )
        self.assertEqual(result.status.value, "PARTIAL")

    def test_missing_cache_path_remains_unknown_without_creating_database(self):
        missing_path = (
            self.root
            / "runtime-cache"
            / "not-configured"
            / "research.json"
        )

        result = build_research_intelligence(
            self.context,
            requested_topics=("security guidance",),
        )

        data = result.records[0]

        self.assertEqual(result.status.value, "UNKNOWN")
        self.assertEqual(
            data["cache"]["status"],
            "NOT_CONFIGURED",
        )
        self.assertFalse(missing_path.exists())
        self.assertFalse(
            data["research_policy"]["cache_owner_invoked"]
        )
        self.assertFalse(
            data["research_policy"]["gate_owner_invoked"]
        )

    def test_legacy_cache_put_get_interface_is_preserved(self):
        path = self.root / "runtime-cache" / "legacy.json"
        cache = ResearchCache(path)

        cache.put(
            "legacy-topic",
            {"status": "legacy-compatible"},
        )

        self.assertEqual(
            cache.get("legacy-topic"),
            {"status": "legacy-compatible"},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
