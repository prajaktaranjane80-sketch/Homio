#!/usr/bin/env python3
"""Exact-evidence guarded completion for ATLAS-001-T04.

This adapter validates evidence and delegates canonical state mutation to the
existing REOS Control Center. It does not create a parallel state writer,
research cache, evidence database, or orchestration layer.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPRedirectHandler,
    Request,
    build_opener,
)

ROOT = Path(__file__).resolve().parents[2]
REPO = "prajaktaranjane80-sketch/Homio"
BRANCH = "reos-development"
OWNER = "prajaktaranjane80-sketch"
ATLAS_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
CONTROLLER = "REOS_CONTROL_CENTER/reos_control_center.py"
PREFIX = "[CONTROL-CENTER-COMPLETE-ATLAS-001-T04]"

PACKETS = {
    "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt",
    "REOS_CONTROL_CENTER/REOS_NEXT_CHAT.txt",
}

T04_TEST_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/project_reference_atlas/"
    "tests/test_research_evidence_reuse.py"
)

RESEARCH_ROOT = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research"
RESEARCH_OWNER_PATHS = tuple(
    f"{RESEARCH_ROOT}/{name}"
    for name in (
        "research_cache.py",
        "research_gate.py",
        "research_policy.py",
        "source_policy.json",
    )
)

REQUIRED_T04_TESTS = (
    "test_adapter_invokes_existing_cache_gate_and_t23_owners",
    "test_same_query_scope_and_owner_sources_reuse_same_finding",
    "test_changed_source_invalidates_only_dependent_findings",
    "test_gate_rejects_expired_evidence_even_when_verified_is_true",
    "test_corrupt_cache_is_not_treated_as_empty_valid_cache",
    "test_research_owner_blob_change_cannot_reuse_old_finding",
)

REQUIRED_RESEARCH_FINDINGS = (
    "Existing ResearchCache, ResearchGate and ResearchPolicy owners are reused.",
    "Reusable findings are bound to query, scope and exact owner source identity.",
    "Freshness and validation provenance are checked independently of a verified boolean.",
    "T14 validated changed paths can invalidate only dependent research records.",
    "T23 validates each reused source identity through its existing evidence contract.",
    "Atlas stores a short verified conclusion and provenance, not complete source pages.",
    "No cache path is invented and Atlas never creates a new research database.",
)

_SHA1 = re.compile(r"^[0-9a-f]{40}$")


class T04CompletionError(ValueError):
    """Raised when exact T04 acceptance or guarded transition evidence is invalid."""


class _CredentialsSafeHTTPRedirectHandler(HTTPRedirectHandler):
    """Prevent credentials from crossing an HTTP redirect origin boundary."""

    _CREDENTIAL_HEADERS = (
        "Authorization",
        "Proxy-Authorization",
        "Cookie",
    )

    @staticmethod
    def _origin(url: str) -> tuple[str, str, int] | None:
        """Return a normalized HTTP(S) origin, or None for invalid URLs."""
        try:
            parsed = urlsplit(url)
            scheme = parsed.scheme.lower()
            hostname = parsed.hostname
            port = parsed.port
        except ValueError:
            return None

        if scheme not in {"http", "https"} or not hostname:
            return None

        if port is None:
            port = 443 if scheme == "https" else 80

        return scheme, hostname.lower(), port

    def redirect_request(
        self,
        req,
        fp,
        code,
        msg,
        headers,
        newurl,
    ):
        redirected = super().redirect_request(
            req,
            fp,
            code,
            msg,
            headers,
            newurl,
        )

        if redirected is None:
            return None

        source_origin = self._origin(req.full_url)
        target_origin = self._origin(newurl)

        same_origin = (
            source_origin is not None
            and target_origin is not None
            and source_origin == target_origin
        )

        if not same_origin:
            for header in self._CREDENTIAL_HEADERS:
                redirected.remove_header(header)

        return redirected


def require(condition: bool, message: str) -> None:
    if not condition:
        raise T04CompletionError(message)


def json_object(raw: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise T04CompletionError(
            f"{label} is invalid JSON: {exc}"
        ) from exc

    require(
        isinstance(value, dict),
        f"{label} root is not an object.",
    )
    return value


def check_t04_state(
    state: Mapping[str, Any],
    *,
    completed: bool = False,
) -> None:
    """Require the exact authorized T04 position or its T05 successor."""
    execution = state.get("execution", {})
    gate_plans = state.get("gate_plans", {})
    gate = (
        gate_plans.get("ATLAS-001", {})
        if isinstance(gate_plans, Mapping)
        else {}
    )

    require(
        isinstance(execution, Mapping)
        and isinstance(gate, Mapping),
        "ATLAS-001 execution or gate state is malformed.",
    )

    subtasks = {
        item.get("id"): item
        for item in gate.get("subtasks", [])
        if isinstance(item, Mapping)
    }
    criteria = gate.get("criteria_state", [])

    require(
        gate.get("status") == "CURRENT"
        and len(criteria) == 16
        and all(
            isinstance(item, Mapping)
            and item.get("status") == "PENDING"
            for item in criteria
        ),
        "ATLAS-001 gate or its sixteen gate-level criteria changed unexpectedly.",
    )

    for task_id in (
        "ATLAS-001-T01",
        "ATLAS-001-T02",
        "ATLAS-001-T03",
    ):
        require(
            subtasks.get(task_id, {}).get("status") == "DONE",
            f"{task_id} must remain DONE before T04 completion.",
        )

    expected_t04_criteria = (
        "Existing ResearchCache and ResearchGate owners are invoked through approved interfaces.",
        "Reusable findings retain source identity, scope, retrieval time, freshness and validation provenance.",
        "Same-input reuse and affected-only invalidation are proven by tests.",
    )

    require(
        tuple(
            subtasks.get("ATLAS-001-T04", {}).get(
                "acceptance_criteria",
                (),
            )
        ) == expected_t04_criteria,
        "Authoritative T04 acceptance criteria do not match the guarded contract.",
    )

    require(
        execution.get("current_gate") == "ATLAS-001"
        and execution.get("status") == "CONTROL_CENTER_DRIVEN",
        "Execution is not inside the Control Center ATLAS-001 boundary.",
    )

    if completed:
        require(
            subtasks.get("ATLAS-001-T04", {}).get("status") == "DONE"
            and subtasks.get("ATLAS-001-T05", {}).get("status") == "CURRENT"
            and gate.get("current_subtask") == "ATLAS-001-T05"
            and execution.get("current_subtask") == "ATLAS-001-T05"
            and execution.get("current_task")
            == "ATLAS-001-T05: Requirement and code-delivery verification.",
            "Control Center did not advance T04 to DONE and T05 to CURRENT.",
        )

        events = state.get("events", [])

        require(
            any(
                isinstance(event, Mapping)
                and event.get("type") == "SUBTASK_COMPLETED"
                and isinstance(event.get("payload"), Mapping)
                and event["payload"].get("id") == "ATLAS-001-T04"
                for event in events
            ),
            "Canonical T04 completion event is missing.",
        )

    else:
        require(
            subtasks.get("ATLAS-001-T04", {}).get("status") == "CURRENT"
            and subtasks.get("ATLAS-001-T05", {}).get("status") == "PENDING"
            and gate.get("current_subtask") == "ATLAS-001-T04"
            and execution.get("current_subtask") == "ATLAS-001-T04"
            and execution.get("current_task")
            == "ATLAS-001-T04: Research evidence reuse.",
            "ATLAS-001-T04 is no longer the current authorized subtask.",
        )


def validate_t04_test_log(log_text: str) -> dict[str, Any]:
    """Require exact T04 proof cases to have passed in the publisher job log."""
    lines = log_text.splitlines()
    passed: list[str] = []

    for test_name in REQUIRED_T04_TESTS:
        matching = [
            line
            for line in lines
            if test_name in line
        ]

        require(
            len(matching) == 1
            and matching[0].rstrip().endswith("... ok"),
            f"Required T04 regression did not pass exactly once: {test_name}",
        )
        passed.append(test_name)

    summary = next(
        (
            line.strip()
            for line in reversed(lines)
            if re.search(r"Ran \d+ tests? in ", line)
        ),
        None,
    )

    require(
        summary is not None,
        "Atlas publisher test log has no unittest run summary.",
    )
    require(
        any(line.strip() == "OK" for line in lines),
        "Atlas publisher test log does not end with unittest OK.",
    )
    require(
        not any(
            "FAILED (" in line or line.strip() == "FAILED"
            for line in lines
        ),
        "Atlas publisher test log contains a failing unittest summary.",
    )

    count = int(
        re.search(r"Ran (\d+) tests? in ", summary).group(1)
    )

    require(
        count >= len(REQUIRED_T04_TESTS),
        "Atlas publisher test count is too small.",
    )

    return {
        "passed_tests": passed,
        "summary": summary,
        "test_count": count,
    }


def validate_research_module(
    atlas: Mapping[str, Any],
    source_sha: str,
    expected_blobs: Mapping[str, str],
) -> dict[str, Any]:
    """Validate exact research-owner provenance and truthful UNKNOWN runtime.

    The generated Atlas intentionally reports UNKNOWN when no runtime cache
    path exists. T04 execution proof comes from the isolated owner-invocation
    tests, not from inventing a production cache location or creating another
    database.
    """
    require(
        _SHA1.fullmatch(source_sha) is not None,
        "T04 source commit SHA is invalid.",
    )

    baseline = atlas.get("source_baseline", {})

    require(
        isinstance(baseline, Mapping)
        and baseline.get("repository") == REPO
        and baseline.get("source_branch") == BRANCH
        and baseline.get("publication_branch") == BRANCH
        and baseline.get("source_commit_sha") == source_sha,
        "Published Atlas is not bound to the exact T04 source commit and canonical branch.",
    )

    modules = atlas.get("modules", [])

    require(
        isinstance(modules, list),
        "Published Atlas modules are malformed.",
    )

    matches = [
        item
        for item in modules
        if isinstance(item, Mapping)
        and item.get("module") == "research_intelligence"
    ]

    require(
        len(matches) == 1,
        "Atlas must contain exactly one research_intelligence module.",
    )

    module = matches[0]

    require(
        module.get("status") == "UNKNOWN",
        "Unconfigured research runtime must remain UNKNOWN.",
    )
    require(
        not module.get("errors"),
        "Research module contains unresolved execution errors.",
    )

    records = module.get("records", [])

    require(
        isinstance(records, list) and len(records) == 1,
        "Research module record is missing or ambiguous.",
    )

    record = records[0]

    require(
        isinstance(record, Mapping),
        "Research module record is malformed.",
    )

    owner_entries = record.get("existing_research_owners", [])
    sources = module.get("sources", [])

    require(
        isinstance(owner_entries, list)
        and len(owner_entries) == len(RESEARCH_OWNER_PATHS),
        "Research owner inventory is incomplete.",
    )
    require(
        isinstance(sources, list)
        and len(sources) == len(RESEARCH_OWNER_PATHS),
        "Research source provenance is incomplete.",
    )
    require(
        not record.get("missing_or_invalid_owner_sources"),
        "A required research owner source is missing or invalid.",
    )

    expected_paths = set(RESEARCH_OWNER_PATHS)
    owner_map: dict[str, Mapping[str, Any]] = {}

    for item in owner_entries:
        require(
            isinstance(item, Mapping),
            "Research owner inventory contains a malformed entry.",
        )

        path = item.get("path")

        require(
            path in expected_paths and path not in owner_map,
            "Research owner inventory contains an unexpected or duplicate path.",
        )
        owner_map[path] = item

    source_map: dict[str, Mapping[str, Any]] = {}

    for item in sources:
        require(
            isinstance(item, Mapping),
            "Research provenance contains a malformed source.",
        )

        path = item.get("path")

        require(
            path in expected_paths and path not in source_map,
            "Research provenance contains an unexpected or duplicate path.",
        )
        source_map[path] = item

    require(
        set(owner_map) == expected_paths
        and set(source_map) == expected_paths,
        "Research owner/source paths do not reconcile.",
    )

    for path in RESEARCH_OWNER_PATHS:
        expected_sha = expected_blobs.get(path)

        require(
            isinstance(expected_sha, str)
            and _SHA1.fullmatch(expected_sha) is not None,
            f"Exact Git blob is unavailable for {path}.",
        )

        owner = owner_map[path]

        require(
            owner.get("blob_sha") == expected_sha
            and owner.get("source_status") == "TRACKED_EXACT_GIT_BLOB"
            and owner.get("syntax_status") == "VALID",
            f"Research owner inventory is not bound to the exact valid Git blob: {path}",
        )

        source = source_map[path]

        require(
            source.get("blob_sha") == expected_sha
            and source.get("source_commit_sha") == source_sha
            and source.get("authority") == "EXISTING_HOMIO_RESEARCH_OWNER"
            and source.get("status") == "CURRENT",
            f"Research source provenance is stale or mismatched: {path}",
        )

    cache = record.get("cache", {})
    policy = record.get("research_policy", {})
    metrics = module.get("metrics", {})

    require(
        isinstance(cache, Mapping)
        and isinstance(policy, Mapping)
        and isinstance(metrics, Mapping),
        "Research cache/policy/metrics are malformed.",
    )

    require(
        cache.get("configured") is False
        and cache.get("path_published") is False
        and cache.get("cache_created") is False
        and cache.get("new_research_database_created") is False
        and cache.get("status") == "NOT_CONFIGURED"
        and cache.get("owner") == RESEARCH_OWNER_PATHS[0],
        "Research cache configuration is not truthful or points to an unapproved owner.",
    )

    invalidation = cache.get("invalidation", {})

    require(
        isinstance(invalidation, Mapping)
        and invalidation.get("authority")
        == "T14_Repository_Intelligence_Context.ResumeAssessment.invalidated_paths"
        and invalidation.get("invalidated_count") == 0,
        "Research invalidation provenance does not retain the T14 authority.",
    )

    required_policy = {
        "policy_owner": "EXISTING_RESEARCH_POLICY_AND_SOURCE_POLICY",
        "research_cache_owner": "EXISTING_RESEARCH_CACHE",
        "research_gate_owner": "EXISTING_RESEARCH_GATE",
    }

    for key, expected in required_policy.items():
        require(
            policy.get(key) == expected,
            f"Research policy owner is not canonical: {key}",
        )

    for key in (
        "cache_owner_invoked",
        "gate_owner_invoked",
        "t23_evidence_validation_used",
        "t14_invalidated_paths_consumed",
        "new_cache_created",
        "new_database_created",
        "cache_path_published",
    ):
        require(
            policy.get(key) is False,
            f"Unconfigured research runtime falsely claims {key}.",
        )

    require(
        record.get("topics") == [],
        "Unconfigured research runtime cannot publish unrequested topics.",
    )

    require(
        metrics.get("research_owner_files_found") == 4
        and metrics.get("research_owner_files_missing_or_invalid") == 0
        and metrics.get("requested_topic_count") == 0
        and metrics.get("cache_owner_invoked") is False
        and metrics.get("research_gate_invoked") is False
        and metrics.get("t23_source_validation_invoked") is False,
        "Research runtime metrics falsely claim cache/gate/T23 execution.",
    )

    findings = module.get("findings", [])

    require(
        isinstance(findings, list),
        "Research findings are malformed.",
    )

    missing_findings = [
        item
        for item in REQUIRED_RESEARCH_FINDINGS
        if item not in findings
    ]

    require(
        not missing_findings,
        "Research module is missing required findings: "
        + "; ".join(missing_findings),
    )

    return {
        "module_status": module["status"],
        "owner_count": len(RESEARCH_OWNER_PATHS),
        "source_blob_shas": dict(expected_blobs),
        "runtime_cache": "NOT_CONFIGURED_TRUTHFULLY_UNKNOWN",
    }


def _publisher_log_text(
    repo: str,
    run: Mapping[str, Any],
    github_get,
) -> tuple[str, dict[str, Any]]:
    run_id = run.get("id")
    attempt = int(run.get("run_attempt", 1))

    require(
        isinstance(run_id, int),
        "Atlas publisher run ID is invalid.",
    )

    jobs_payload = github_get(
        f"https://api.github.com/repos/{repo}/actions/runs/"
        f"{run_id}/attempts/{attempt}/jobs?per_page=100"
    )
    jobs = jobs_payload.get("jobs", [])

    publisher = next(
        (
            job
            for job in jobs
            if isinstance(job, Mapping)
            and job.get("name")
            == "Generate, publish and independently read back canonical Atlas"
            and job.get("conclusion") == "success"
        ),
        None,
    )

    require(
        publisher is not None,
        "Exact-source canonical Atlas publisher job is missing or failed.",
    )

    job_id = publisher.get("id")

    require(
        isinstance(job_id, int),
        "Atlas publisher job ID is invalid.",
    )

    steps = {
        item.get("name"): item.get("conclusion")
        for item in publisher.get("steps", [])
        if isinstance(item, Mapping)
    }

    require(
        steps.get("Run complete modular Atlas tests") == "success"
        and steps.get(
            "Confirm publication and independently read back exact Atlas and EntryPoint source"
        ) == "success",
        "Exact-source Atlas tests or canonical readback step did not pass.",
    )

    token = os.environ.get("GITHUB_TOKEN", "")

    require(
        bool(token),
        "GitHub Actions token is unavailable for exact test-log verification.",
    )

    request = Request(
        f"https://api.github.com/repos/{repo}/actions/jobs/{job_id}/logs",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "HOMIO-ATLAS-T04-GUARD",
        },
    )

    try:
        opener = build_opener(
            _CredentialsSafeHTTPRedirectHandler()
        )

        with opener.open(request, timeout=60) as response:
            archive_bytes = response.read()

        archive = zipfile.ZipFile(io.BytesIO(archive_bytes))
        text_parts = []

        for name in archive.namelist():
            if name.lower().endswith(".txt"):
                text_parts.append(
                    archive.read(name).decode(
                        "utf-8",
                        errors="replace",
                    )
                )

        log_text = "\n".join(text_parts)

    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        zipfile.BadZipFile,
    ) as exc:
        raise T04CompletionError(
            "Unable to read exact Atlas publisher test logs: "
            f"{type(exc).__name__}: {exc}"
        ) from exc

    require(
        bool(log_text.strip()),
        "Atlas publisher job log archive is empty.",
    )

    return log_text, publisher


def main() -> None:
    # Reuse the established T01/T02 evidence readers and exact-SHA CI checks.
    from REOS_CONTROL_CENTER.context import (
        project_reference_atlas_t01_completion as t01,
        project_reference_atlas_t02_completion as t02,
    )

    source_sha = os.environ.get("GITHUB_SHA", "")
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    ref = os.environ.get("GITHUB_REF", "")
    actor = os.environ.get("GITHUB_ACTOR", "")

    require(
        event == "push"
        and ref == f"refs/heads/{BRANCH}"
        and actor == OWNER,
        "Only the repository-owner push to reos-development may authorize T04.",
    )
    require(
        _SHA1.fullmatch(source_sha) is not None,
        "GITHUB_SHA is invalid.",
    )

    message = t01.git(
        "show",
        "-s",
        "--format=%s",
        source_sha,
    )

    require(
        message.startswith(PREFIX),
        "Owner commit lacks the exact T04 completion authorization prefix.",
    )

    source_state = json_object(
        subprocess.check_output(
            ["git", "show", f"{source_sha}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "source state",
    )
    check_t04_state(source_state)

    test_source = subprocess.check_output(
        ["git", "show", f"{source_sha}:{T04_TEST_PATH}"],
        cwd=ROOT,
    ).decode("utf-8")

    require(
        all(test_name in test_source for test_name in REQUIRED_T04_TESTS),
        "T04 regression test source is missing one or more mandatory proof cases.",
    )

    test_blob_sha = t01.blob_sha(
        source_sha,
        T04_TEST_PATH,
    )

    # Both CI owners must pass for the exact owner-authorized source SHA.
    atlas_run = t01.publisher_run(source_sha)
    backend_run = t02.backend_run(source_sha)

    publisher_log, publisher_job = _publisher_log_text(
        REPO,
        atlas_run,
        t01.github_get,
    )
    test_evidence = validate_t04_test_log(publisher_log)

    t01.git(
        "fetch",
        "--no-tags",
        "origin",
        f"refs/heads/{BRANCH}",
    )
    publisher_head = t01.git("rev-parse", "FETCH_HEAD")
    t01.git(
        "merge-base",
        "--is-ancestor",
        source_sha,
        publisher_head,
    )

    changed_after_source = set(
        filter(
            None,
            t01.git(
                "diff",
                "--name-only",
                source_sha,
                publisher_head,
            ).splitlines(),
        )
    )

    require(
        changed_after_source == {ATLAS_PATH},
        "Only the canonical Atlas JSON may change after the exact tested T04 source commit.",
    )

    t01.git(
        "checkout",
        "--detach",
        publisher_head,
    )

    require(
        not t01.git(
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
        ),
        "Publisher checkout is not clean before T04 transition.",
    )

    atlas = json_object(
        subprocess.check_output(
            ["git", "show", f"{publisher_head}:{ATLAS_PATH}"],
            cwd=ROOT,
        ),
        "published Atlas",
    )

    atlas_metrics = t01.validate_atlas(
        atlas,
        source_sha,
    )

    owner_blobs = {
        path: t01.blob_sha(publisher_head, path)
        for path in RESEARCH_OWNER_PATHS
    }

    for path in RESEARCH_OWNER_PATHS:
        require(
            owner_blobs[path] == t01.blob_sha(source_sha, path),
            f"Research owner source changed after T04 tests: {path}",
        )

    research_metrics = validate_research_module(
        atlas,
        source_sha,
        owner_blobs,
    )

    atlas_blob_sha = t01.blob_sha(
        publisher_head,
        ATLAS_PATH,
    )

    state_path = ROOT / STATE_PATH
    canonical_state = json_object(
        state_path.read_bytes(),
        "canonical state",
    )
    check_t04_state(canonical_state)

    note = (
        "T04 acceptance verified through exact-source tests and owner provenance; "
        f"Atlas publisher run={atlas_run['id']} "
        f"({atlas_run.get('html_url', '')}); "
        f"Backend/ACRL run={backend_run['id']} "
        f"({backend_run.get('html_url', '')}); "
        f"owner source={source_sha}; publisher HEAD={publisher_head}; "
        f"T04 test blob={test_blob_sha}; "
        f"publisher job={publisher_job['id']}; "
        f"T04 regressions={','.join(test_evidence['passed_tests'])}; "
        f"test summary={test_evidence['summary']}; "
        f"research owner blobs={json.dumps(owner_blobs, sort_keys=True)}; "
        f"research runtime={research_metrics['runtime_cache']}; "
        f"Atlas status={atlas.get('status')}; "
        f"Atlas integrity={atlas_metrics.get('atlas_integrity')}; "
        f"published Atlas blob={atlas_blob_sha}; "
        "No production cache path or second research database was invented."
    )

    subprocess.run(
        [sys.executable, CONTROLLER, "verify-state"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))

    import REOS_CONTROL_CENTER.reos_control_center as control_center

    control_center.PACKETS = Path("REOS_CONTROL_CENTER/packets")

    sys.argv = [
        CONTROLLER,
        "complete-subtask",
        "ATLAS-001-T04",
        "--note",
        note,
    ]
    control_center.main()

    subprocess.run(
        [sys.executable, CONTROLLER, "verify-state"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )

    completed = json_object(
        state_path.read_bytes(),
        "post-transition state",
    )
    check_t04_state(
        completed,
        completed=True,
    )

    require(
        completed.get("session", {}).get("last_handoff")
        == "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt",
        "Control Center handoff path is not repository-relative.",
    )

    untracked = set(
        filter(
            None,
            t01.git(
                "ls-files",
                "--others",
                "--exclude-standard",
            ).splitlines(),
        )
    )

    snapshots = {
        path
        for path in untracked
        if path.startswith("REOS_CONTROL_CENTER/snapshots/state_")
        and path.endswith(".json")
    }

    require(
        len(snapshots) == 1 and untracked == snapshots,
        "Unexpected untracked files or missing canonical state snapshot.",
    )

    expected_tracked = {
        STATE_PATH,
        *PACKETS,
    }

    changed_tracked = set(
        filter(
            None,
            t01.git("diff", "--name-only").splitlines(),
        )
    )

    require(
        changed_tracked == expected_tracked,
        "Control Center modified files outside state and handoff outputs.",
    )

    staged = sorted(expected_tracked | snapshots)
    t01.git("add", "--", *staged)

    t01.git(
        "-c",
        "core.whitespace=cr-at-eol",
        "diff",
        "--cached",
        "--check",
    )

    staged_paths = set(
        filter(
            None,
            t01.git(
                "diff",
                "--cached",
                "--name-only",
            ).splitlines(),
        )
    )

    require(
        staged_paths == set(staged),
        "T04 staged-file allowlist mismatch.",
    )

    remote = t01.git(
        "ls-remote",
        "origin",
        f"refs/heads/{BRANCH}",
    ).split()

    require(
        len(remote) == 2 and remote[0] == publisher_head,
        "Branch changed during T04 transition; refusing non-fast-forward push.",
    )

    t01.git(
        "-c",
        "user.name=github-actions[bot]",
        "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit",
        "-m",
        PREFIX + " guarded evidence-backed completion",
        capture=False,
    )

    transition_sha = t01.git("rev-parse", "HEAD")

    t01.git(
        "push",
        "origin",
        f"HEAD:refs/heads/{BRANCH}",
        capture=False,
    )

    t01.git(
        "fetch",
        "--no-tags",
        "origin",
        f"refs/heads/{BRANCH}",
    )
    readback = t01.git("rev-parse", "FETCH_HEAD")

    require(
        readback == transition_sha,
        "GitHub branch HEAD does not match the T04 transition commit.",
    )

    for path in staged:
        remote_bytes = subprocess.check_output(
            ["git", "show", f"{readback}:{path}"],
            cwd=ROOT,
        )

        require(
            remote_bytes == (ROOT / path).read_bytes(),
            f"GitHub byte-for-byte readback failed: {path}",
        )

    remote_state = json_object(
        subprocess.check_output(
            ["git", "show", f"{readback}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "remote canonical state",
    )
    check_t04_state(
        remote_state,
        completed=True,
    )

    require(
        remote_state.get("integrity", {}).get("sha256")
        == control_center.calculate_hash(remote_state)
        and control_center.is_phase_coherent(remote_state),
        "Remote canonical state integrity or phase coherence failed.",
    )

    print(f"ATLAS_T04_SOURCE_COMMIT={source_sha}")
    print(f"ATLAS_T04_ATLAS_RUN={atlas_run['id']}")
    print(f"ATLAS_T04_BACKEND_RUN={backend_run['id']}")
    print(f"ATLAS_T04_TEST_BLOB={test_blob_sha}")
    print(f"ATLAS_T04_PUBLISHED_ATLAS_BLOB={atlas_blob_sha}")
    print(f"ATLAS_T04_TRANSITION_COMMIT={transition_sha}")
    print(f"ATLAS_T04_REMOTE_READBACK=PASS {readback}")
    print("ATLAS_T04_CONTROL_CENTER_TRANSITION=PASS T04=DONE T05=CURRENT")
    print("ATLAS_T04_GATE_CRITERIA=UNCHANGED_PENDING")


if __name__ == "__main__":
    main()
