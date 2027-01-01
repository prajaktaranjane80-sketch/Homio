from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import unittest
from urllib.request import Request
from unittest.mock import patch

ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "REOS_CONTROL_CENTER/data/state.json").is_file()
)
GUARD_PATH = ROOT / "REOS_CONTROL_CENTER/context/project_reference_atlas_t04_completion.py"


def load_guard():
    if not GUARD_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("atlas_t04_guard", GUARD_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class AtlasT04GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def require_guard(self):
        self.assertIsNotNone(
            self.guard,
            "T04 guarded completion owner has not been implemented yet",
        )
        return self.guard

    @staticmethod
    def state_fixture(*, completed=False):
        t04 = "DONE" if completed else "CURRENT"
        t05 = "CURRENT" if completed else "PENDING"
        current = "ATLAS-001-T05" if completed else "ATLAS-001-T04"
        task = (
            "ATLAS-001-T05: Requirement and code-delivery verification."
            if completed else "ATLAS-001-T04: Research evidence reuse."
        )
        subtasks = [
            {"id": "ATLAS-001-T01", "status": "DONE"},
            {"id": "ATLAS-001-T02", "status": "DONE"},
            {"id": "ATLAS-001-T03", "status": "DONE"},
            {"id": "ATLAS-001-T04", "status": t04, "acceptance_criteria": [
                "Existing ResearchCache and ResearchGate owners are invoked through approved interfaces.",
                "Reusable findings retain source identity, scope, retrieval time, freshness and validation provenance.",
                "Same-input reuse and affected-only invalidation are proven by tests.",
            ]},
            {"id": "ATLAS-001-T05", "status": t05},
        ]
        state = {
            "execution": {
                "current_gate": "ATLAS-001",
                "current_task": task,
                "current_subtask": current,
                "status": "CONTROL_CENTER_DRIVEN",
            },
            "gate_plans": {
                "ATLAS-001": {
                    "status": "CURRENT",
                    "current_subtask": current,
                    "subtasks": subtasks,
                    "criteria_state": [
                        {"id": f"ATLAS-001-AC{i:02d}", "status": "PENDING"}
                        for i in range(1, 17)
                    ],
                }
            },
            "events": [],
        }
        if completed:
            state["events"].append({
                "type": "SUBTASK_COMPLETED",
                "payload": {"id": "ATLAS-001-T04"},
            })
        return state

    @staticmethod
    def research_atlas_fixture(guard):
        source_sha = "1" * 40
        paths = guard.RESEARCH_OWNER_PATHS
        blobs = {
            path: f"{index + 1:040x}"
            for index, path in enumerate(paths)
        }
        owners = [
            {
                "path": path,
                "blob_sha": blobs[path],
                "source_status": "TRACKED_EXACT_GIT_BLOB",
                "syntax_status": "VALID",
            }
            for path in paths
        ]
        sources = [
            {
                "path": path,
                "blob_sha": blobs[path],
                "source_commit_sha": source_sha,
                "authority": "EXISTING_HOMIO_RESEARCH_OWNER",
                "status": "CURRENT",
            }
            for path in paths
        ]
        cache = {
            "configured": False,
            "path_published": False,
            "cache_created": False,
            "new_research_database_created": False,
            "owner": paths[0],
            "status": "NOT_CONFIGURED",
            "invalidation": {
                "authority": "T14_Repository_Intelligence_Context.ResumeAssessment.invalidated_paths",
                "invalidated_count": 0,
            },
        }
        policy = {
            "policy_owner": "EXISTING_RESEARCH_POLICY_AND_SOURCE_POLICY",
            "research_cache_owner": "EXISTING_RESEARCH_CACHE",
            "research_gate_owner": "EXISTING_RESEARCH_GATE",
            "cache_owner_invoked": False,
            "gate_owner_invoked": False,
            "t23_evidence_validation_used": False,
            "t14_invalidated_paths_consumed": False,
            "new_cache_created": False,
            "new_database_created": False,
            "cache_path_published": False,
        }
        findings = [
            "Existing ResearchCache, ResearchGate and ResearchPolicy owners are reused.",
            "Reusable findings are bound to query, scope and exact owner source identity.",
            "Freshness and validation provenance are checked independently of a verified boolean.",
            "T14 validated changed paths can invalidate only dependent research records.",
            "T23 validates each reused source identity through its existing evidence contract.",
            "Atlas stores a short verified conclusion and provenance, not complete source pages.",
            "No cache path is invented and Atlas never creates a new research database.",
        ]
        atlas = {
            "source_baseline": {
                "repository": guard.REPO,
                "source_branch": guard.BRANCH,
                "publication_branch": guard.BRANCH,
                "source_commit_sha": source_sha,
            },
            "modules": [{
                "module": "research_intelligence",
                "status": "UNKNOWN",
                "records": [{
                    "existing_research_owners": owners,
                    "missing_or_invalid_owner_sources": [],
                    "cache": cache,
                    "topics": [],
                    "research_policy": policy,
                }],
                "sources": sources,
                "findings": findings,
                "metrics": {
                    "research_owner_files_found": 4,
                    "research_owner_files_missing_or_invalid": 0,
                    "requested_topic_count": 0,
                    "cache_owner_invoked": False,
                    "research_gate_invoked": False,
                    "t23_source_validation_invoked": False,
                    "invalidated_research_finding_count": 0,
                },
                "errors": [],
            }],
        }
        return atlas, source_sha, blobs

    def test_accepts_t04_only_when_it_is_the_live_authorized_subtask(self):
        guard = self.require_guard()
        guard.check_t04_state(self.state_fixture())

    def test_rejects_a_non_current_t04_subtask(self):
        guard = self.require_guard()
        state = self.state_fixture()
        state["execution"]["current_subtask"] = "ATLAS-001-T05"
        with self.assertRaises(guard.T04CompletionError):
            guard.check_t04_state(state)

    def test_requires_all_sixteen_gate_acceptance_criteria_to_remain_pending(self):
        guard = self.require_guard()
        state = self.state_fixture()
        state["gate_plans"]["ATLAS-001"]["criteria_state"][3]["status"] = "VERIFIED"
        with self.assertRaises(guard.T04CompletionError):
            guard.check_t04_state(state)

    def test_accepts_only_the_control_center_t04_to_t05_transition(self):
        guard = self.require_guard()
        guard.check_t04_state(
            self.state_fixture(completed=True),
            completed=True,
        )

    def test_rejects_post_transition_state_without_t04_completion_event(self):
        guard = self.require_guard()
        state = self.state_fixture(completed=True)
        state["events"] = []
        with self.assertRaises(guard.T04CompletionError):
            guard.check_t04_state(state, completed=True)

    def test_t04_test_log_requires_owner_reuse_and_selective_invalidation_proofs(self):
        guard = self.require_guard()
        log = "\n".join(
            f"{name} (tests.test_research_evidence_reuse.ResearchEvidenceReuseTests) ... ok"
            for name in guard.REQUIRED_T04_TESTS
        ) + "\nRan 162 tests in 7.0s\nOK\n"
        guard.validate_t04_test_log(log)

    def test_t04_test_log_rejects_a_missing_selective_invalidation_test(self):
        guard = self.require_guard()
        log = "\n".join(
            f"{name} (tests.test_research_evidence_reuse.ResearchEvidenceReuseTests) ... ok"
            for name in guard.REQUIRED_T04_TESTS[:-1]
        ) + "\nRan 161 tests in 7.0s\nOK\n"
        with self.assertRaises(guard.T04CompletionError):
            guard.validate_t04_test_log(log)

    def test_accepts_truthful_unknown_research_runtime_without_inventing_cache(self):
        guard = self.require_guard()
        atlas, source_sha, blobs = self.research_atlas_fixture(guard)
        guard.validate_research_module(atlas, source_sha, blobs)

    def test_rejects_research_source_that_is_not_bound_to_exact_source_commit(self):
        guard = self.require_guard()
        atlas, source_sha, blobs = self.research_atlas_fixture(guard)
        atlas["modules"][0]["sources"][0]["source_commit_sha"] = "2" * 40
        with self.assertRaises(guard.T04CompletionError):
            guard.validate_research_module(atlas, source_sha, blobs)

    def test_rejects_fabricated_runtime_cache_path_when_owner_has_none(self):
        guard = self.require_guard()
        atlas, source_sha, blobs = self.research_atlas_fixture(guard)
        cache = atlas["modules"][0]["records"][0]["cache"]
        cache["configured"] = True
        cache["path_published"] = True
        cache["cache_created"] = True
        cache["path"] = "invented/research-cache.json"
        with self.assertRaises(guard.T04CompletionError):
            guard.validate_research_module(atlas, source_sha, blobs)

    def test_rejects_duplicate_research_source_paths(self):
        guard = self.require_guard()
        atlas, source_sha, blobs = self.research_atlas_fixture(guard)
        sources = atlas["modules"][0]["sources"]
        sources[1]["path"] = sources[0]["path"]
        with self.assertRaises(guard.T04CompletionError):
            guard.validate_research_module(atlas, source_sha, blobs)


class AtlasT04JobLogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def require_guard(self):
        self.assertIsNotNone(
            self.guard,
            "T04 guarded completion owner has not been implemented yet",
        )
        return self.guard

    def test_publisher_job_logs_are_decoded_as_plain_text(self):
        guard = self.require_guard()
        log_lines = [
            f"{name} (tests.test_research_evidence_reuse.ResearchEvidenceReuseTests.{name}) ... ok"
            for name in guard.REQUIRED_T04_TESTS
        ]
        log_text = (
            "\n".join(log_lines)
            + "\nRan 175 tests in 7.544s\n\nOK\n"
        )
        publisher_job = {
            "id": 1234,
            "name": "Generate, publish and independently read back canonical Atlas",
            "conclusion": "success",
            "steps": [
                {
                    "name": "Run complete modular Atlas tests",
                    "conclusion": "success",
                },
                {
                    "name": "Confirm publication and independently read back exact Atlas and EntryPoint source",
                    "conclusion": "success",
                },
            ],
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def read(self):
                return log_text.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                self.request = request
                self.timeout = timeout
                return FakeResponse()

        opener = FakeOpener()
        requested_urls = []

        def github_get(url):
            requested_urls.append(url)
            return {"jobs": [publisher_job]}

        with patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}):
            with patch.object(
                guard,
                "build_opener",
                return_value=opener,
            ):
                actual_log, actual_job = guard._publisher_log_text(
                    "example/repo",
                    {"id": 77, "run_attempt": 1},
                    github_get,
                )

        self.assertEqual(
            requested_urls,
            [
                "https://api.github.com/repos/example/repo/actions/runs/"
                "77/attempts/1/jobs?per_page=100"
            ],
        )
        self.assertEqual(
            opener.request.full_url,
            "https://api.github.com/repos/example/repo/actions/jobs/1234/logs",
        )
        self.assertEqual(
            opener.request.get_header("Authorization"),
            "Bearer test-token",
        )
        self.assertEqual(opener.timeout, 60)
        self.assertIs(actual_job, publisher_job)
        self.assertEqual(actual_log, log_text)
        self.assertEqual(
            guard.validate_t04_test_log(actual_log)["test_count"],
            175,
        )


class AtlasT04RedirectSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard = load_guard()

    def require_handler(self):
        self.assertIsNotNone(
            self.guard,
            "T04 guarded completion owner has not been implemented yet",
        )
        return self.guard._CredentialsSafeHTTPRedirectHandler()

    def test_cross_origin_redirect_strips_authentication_and_cookie_headers(self):
        handler = self.require_handler()
        request = Request(
            "https://api.github.com/repos/example/repo/actions/jobs/42/logs",
            headers={
                "Authorization": "Bearer test-token",
                "Proxy-Authorization": "Basic test-proxy-token",
                "Cookie": "session=test-cookie",
                "Accept": "application/vnd.github+json",
            },
        )

        redirected = handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://signed-log-storage.example/archive.zip?signature=test",
        )

        self.assertIsNotNone(redirected)
        self.assertIsNone(redirected.get_header("Authorization"))
        self.assertIsNone(redirected.get_header("Proxy-Authorization"))
        self.assertIsNone(redirected.get_header("Cookie"))
        self.assertEqual(
            redirected.get_header("Accept"),
            "application/vnd.github+json",
        )

    def test_same_origin_redirect_preserves_github_authorization(self):
        handler = self.require_handler()
        request = Request(
            "https://api.github.com/repos/example/repo/actions/jobs/42/logs",
            headers={
                "Authorization": "Bearer test-token",
                "Accept": "application/vnd.github+json",
            },
        )

        redirected = handler.redirect_request(
            request,
            None,
            302,
            "Found",
            {},
            "https://API.GITHUB.COM:443/repos/example/repo/actions/jobs/42/logs?retry=1",
        )

        self.assertIsNotNone(redirected)
        self.assertEqual(
            redirected.get_header("Authorization"),
            "Bearer test-token",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

