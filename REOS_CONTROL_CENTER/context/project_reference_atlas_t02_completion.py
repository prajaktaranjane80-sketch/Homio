from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from REOS_CONTROL_CENTER.context import (
    project_reference_atlas_t01_completion as t01,
)


ROOT = t01.ROOT
REPO = t01.REPO
BRANCH = t01.BRANCH
ATLAS_PATH = t01.ATLAS_PATH
STATE_PATH = t01.STATE_PATH
CONTROLLER = t01.CONTROLLER
PACKETS = t01.PACKETS
OWNER = t01.OWNER

EVIDENCE_PATH = (
    "REOS_CONTROL_CENTER/evidence/PROJECT-REFERENCE-ATLAS/"
    "T02-guarded-completion-evidence.md"
)

PREFIX = "[CONTROL-CENTER-COMPLETE-ATLAS-001-T02]"
SHA256_LENGTH = 64

T16_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "repository_intelligence.py"
)

T17_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T17_Change_Impact_Dependency_Analysis/"
    "change_impact_analysis.py"
)

T19_PATHS = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T19_Intelligent_Test_Selection_Failure_Diagnosis/"
    "selection_engine.py",
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T19_Intelligent_Test_Selection_Failure_Diagnosis/"
    "t19_validation.py",
)

T23_PATHS = tuple(
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T23_Reference_Evidence_Resolution_Engine/"
    + filename
    for filename in (
        "evidence_models.py",
        "evidence_registry.py",
        "resolution_store.py",
        "resolution_coordinator.py",
    )
)

T07_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T07_New_Chat_Bootstrap/new_chat_bootstrap.py"
)

T14_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T14_Repository_Intelligence_Context/"
    "audit_resume_manifest.py"
)

T24_PATHS = tuple(
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T24_Cross_Chat_Continuity_Recovery_Engine/"
    + filename
    for filename in (
        "continuity_models.py",
        "continuity_coordinator.py",
        "continuity_store.py",
    )
)


def stop(message: str) -> None:
    raise SystemExit("ATLAS_T02_GUARD=FAIL: " + message)


def require(condition: bool, message: str) -> None:
    if not condition:
        stop(message)


def module_map(atlas: dict[str, Any]) -> dict[str, dict[str, Any]]:
    modules = atlas.get("modules")

    require(
        isinstance(modules, list),
        "Atlas modules collection is missing.",
    )

    result: dict[str, dict[str, Any]] = {}

    for item in modules:
        require(
            isinstance(item, dict)
            and isinstance(item.get("module"), str),
            "Atlas contains a malformed module record.",
        )

        name = item["module"]

        require(
            name not in result,
            f"Duplicate Atlas module: {name}",
        )

        result[name] = item

    return result


def one_record(
    module: dict[str, Any],
    name: str,
) -> dict[str, Any]:
    records = module.get("records")

    require(
        isinstance(records, list)
        and len(records) == 1
        and isinstance(records[0], dict),
        f"{name} must contain exactly one integration record.",
    )

    return records[0]


def verify_source_references(
    module: dict[str, Any],
    expected_paths: tuple[str, ...],
    source_sha: str,
    module_name: str,
) -> None:
    sources = module.get("sources")

    require(
        isinstance(sources, list),
        f"{module_name} source references are missing.",
    )

    by_path: dict[str, dict[str, Any]] = {}

    for item in sources:
        require(
            isinstance(item, dict)
            and isinstance(item.get("path"), str),
            f"{module_name} has a malformed source reference.",
        )

        path = item["path"]

        require(
            path not in by_path,
            f"{module_name} has duplicate source identity: {path}",
        )

        by_path[path] = item

    for path in expected_paths:
        reference = by_path.get(path)

        require(
            isinstance(reference, dict),
            f"{module_name} is missing exact owner source: {path}",
        )

        require(
            reference.get("status") == "CURRENT"
            and reference.get("source_commit_sha") == source_sha,
            f"{module_name} source is not bound to the exact source commit: {path}",
        )

        expected_blob = t01.blob_sha(source_sha, path)

        require(
            reference.get("blob_sha") == expected_blob,
            f"{module_name} Git blob provenance mismatch: {path}",
        )


def validate_t02_atlas(
    atlas: dict[str, Any],
    source_sha: str,
) -> dict[str, Any]:
    modules = module_map(atlas)

    required_modules = (
        "repository_intelligence",
        "change_impact_intelligence",
        "test_intelligence",
        "evidence_intelligence",
        "continuity_intelligence",
    )

    for name in required_modules:
        require(
            name in modules,
            f"Required T02 module is missing: {name}",
        )

    repository = modules["repository_intelligence"]
    change = modules["change_impact_intelligence"]
    tests = modules["test_intelligence"]
    evidence = modules["evidence_intelligence"]
    continuity = modules["continuity_intelligence"]

    repo_metrics = repository.get("metrics", {})
    change_metrics = change.get("metrics", {})
    test_metrics = tests.get("metrics", {})
    evidence_metrics = evidence.get("metrics", {})
    continuity_metrics = continuity.get("metrics", {})

    require(
        repository.get("status") == "CURRENT"
        and repo_metrics.get("t16_classified_entry_count", 0) > 0
        and repo_metrics.get("unclassified_count") == 0,
        "T16 repository snapshot is not completely classified.",
    )

    require(
        change_metrics.get("t17_engine_invoked") is True
        and change_metrics.get("t17_ready_for_handoff") is True
        and change_metrics.get("t19_engine_invoked") is True,
        "T17/T19 actual owner invocation or handoff evidence is missing.",
    )

    require(
        change.get("status") == "CURRENT",
        "T17 change-impact integration is not CURRENT.",
    )

    test_record = one_record(tests, "test_intelligence")
    selection = test_record.get("selection", {})

    require(
        test_metrics.get("t16_test_inventory_available") is True
        and test_metrics.get("git_blob_match_count")
        == test_metrics.get("t16_test_file_count")
        and test_metrics.get("unmatched_t16_path_count") == 0,
        "T16 test inventory does not match the exact Git blobs.",
    )

    require(
        test_metrics.get("t19_selection_invoked") is True
        and test_metrics.get("test_execution_performed") is False
        and selection.get("selection_invoked") is True
        and selection.get("owner_outcome", {}).get("decision") == "SELECT"
        and selection.get("owner_outcome", {}).get("status") == "CURRENT",
        "T19 did not return a validated typed test-selection plan.",
    )

    evidence_record = one_record(evidence, "evidence_intelligence")

    require(
        evidence_metrics.get("t23_invoked") is True
        and evidence_metrics.get("exact_store_readback") is True
        and evidence_record.get("resolution_store_readback_verified") is True
        and evidence_record.get("second_t23_invocation_by_adapter") is False
        and evidence_record.get("registry_owner_reused") is True
        and evidence_record.get("store_owner_reused") is True
        and evidence_record.get("resolution_status") == "RESOLVED",
        "T23 owner invocation or exact stored-resolution readback failed.",
    )

    t23_outcome = evidence_record.get("owner_outcome", {})

    require(
        t23_outcome.get("decision") == "RESOLVED"
        and t23_outcome.get("status") == "CURRENT",
        "T23 outcome is not a current resolved result.",
    )

    continuity_record = one_record(
        continuity,
        "continuity_intelligence",
    )

    require(
        continuity_metrics.get("t07_bootstrap_validated") is True
        and continuity_metrics.get("t14_assessment_validated") is True
        and continuity_metrics.get("t24_result_validated") is True,
        "T07/T14/T24 typed owner validation is incomplete.",
    )

    require(
        continuity_metrics.get("internal_continuity_recovered") is True,
        "T24 did not produce a recovered current continuity snapshot.",
    )

    outcomes = continuity_record.get("owner_outcomes", {})

    require(
        isinstance(outcomes, dict)
        and all(name in outcomes for name in ("T07", "T14", "T24")),
        "T07/T14/T24 owner outcomes are incomplete.",
    )

    t07 = outcomes["T07"]
    t14 = outcomes["T14"]
    t24 = outcomes["T24"]

    require(
        t07.get("decision") == "OWNER_RESULT_VALIDATED"
        and t07.get("status") == "CURRENT",
        "T07 bootstrap evidence is not validated and current.",
    )

    t14_decision = t14.get("decision")
    t14_status = t14.get("status")

    require(
        t14_decision in {
            "FAST_RESUME",
            "TARGETED_REAUDIT",
            "FULL_AUDIT_REQUIRED",
            "INVALID_MANIFEST",
        },
        "T14 returned an unrecognized or missing decision.",
    )

    if t14_decision == "FAST_RESUME":
        require(
            t14_status == "CURRENT",
            "T14 FAST_RESUME was not recorded as CURRENT.",
        )
    else:
        require(
            t14_status == "PARTIAL",
            "T14 non-fast-resume decision was incorrectly promoted.",
        )

    require(
        t24.get("decision") in {"RECOVERED", "READ_ONLY"}
        and t24.get("status") == "CURRENT"
        and continuity_record.get("t24_decision") == t24.get("decision"),
        "T24 did not return a validated current recovery result.",
    )

    for name, outcome in (
        ("T07", t07),
        ("T14", t14),
        ("T24", t24),
    ):
        fingerprint = outcome.get("result_fingerprint")

        require(
            isinstance(fingerprint, str)
            and len(fingerprint) == SHA256_LENGTH
            and all(c in "0123456789abcdef" for c in fingerprint),
            f"{name} result fingerprint is invalid.",
        )

    verify_source_references(
        tests,
        (T16_PATH, *T19_PATHS),
        source_sha,
        "T16/T19 test intelligence",
    )

    verify_source_references(
        change,
        (T17_PATH, *T19_PATHS),
        source_sha,
        "T17/T19 change intelligence",
    )

    verify_source_references(
        evidence,
        T23_PATHS,
        source_sha,
        "T23 evidence intelligence",
    )

    verify_source_references(
        continuity,
        (T07_PATH, T14_PATH, *T24_PATHS),
        source_sha,
        "T07/T14/T24 continuity intelligence",
    )

    return {
        "t16_test_file_count": test_metrics["t16_test_file_count"],
        "t16_git_blob_match_count": test_metrics["git_blob_match_count"],
        "t17_ready_for_handoff": True,
        "t19_selection": selection["owner_outcome"]["decision"],
        "t23_resolution": t23_outcome["decision"],
        "t23_store_readback": True,
        "t07_status": t07["status"],
        "t14_decision": t14_decision,
        "t14_status": t14_status,
        "t24_decision": t24["decision"],
        "t24_status": t24["status"],
        "internal_continuity_recovered": True,
    }


def backend_run(source_sha: str) -> dict[str, Any]:
    url = (
        f"https://api.github.com/repos/{REPO}/actions/workflows/"
        f"backend-ci.yml/runs"
        f"?branch={BRANCH}&event=push&per_page=100"
    )

    deadline = time.monotonic() + 42 * 60

    while time.monotonic() < deadline:
        items = t01.github_get(url).get("workflow_runs", [])

        matches = [
            run
            for run in items
            if isinstance(run, dict)
            and run.get("event") == "push"
            and run.get("head_branch") == BRANCH
            and run.get("head_sha") == source_sha
            and isinstance(run.get("head_repository"), dict)
            and run["head_repository"].get("full_name") == REPO
        ]

        if matches:
            run = max(
                matches,
                key=lambda item: (
                    int(item.get("run_attempt", 0)),
                    int(item.get("run_number", 0)),
                ),
            )

            if run.get("status") == "completed":
                require(
                    run.get("conclusion") == "success",
                    "Exact-source Backend/ACRL workflow did not pass: "
                    + str(run.get("html_url", "")),
                )

                jobs = t01.github_get(
                    f"https://api.github.com/repos/{REPO}/actions/runs/"
                    f"{run['id']}/jobs?per_page=100"
                ).get("jobs", [])

                runtime_jobs = [
                    job
                    for job in jobs
                    if isinstance(job, dict)
                    and "Backend, T21, and ACRL runtime verification"
                    in job.get("name", "")
                ]

                require(
                    bool(runtime_jobs)
                    and all(
                        job.get("conclusion") == "success"
                        for job in runtime_jobs
                    ),
                    "Exact-source backend/ACRL runtime verification job did not pass.",
                )

                return run

        time.sleep(15)

    stop(
        "No successful push-triggered Backend/ACRL run for exact source "
        + source_sha
    )


def check_t02_state(
    state: dict[str, Any],
    *,
    completed: bool = False,
) -> None:
    execution = state.get("execution", {})
    gate = state.get("gate_plans", {}).get("ATLAS-001", {})

    subtasks = {
        item.get("id"): item
        for item in gate.get("subtasks", [])
        if isinstance(item, dict)
    }

    criteria = gate.get("criteria_state", [])

    require(
        gate.get("status") == "CURRENT"
        and len(criteria) == 16
        and all(
            item.get("status") == "PENDING"
            for item in criteria
        ),
        "ATLAS-001 gate or its sixteen gate-level criteria changed unexpectedly.",
    )

    require(
        subtasks.get("ATLAS-001-T01", {}).get("status") == "DONE",
        "T01 must remain DONE.",
    )

    if completed:
        require(
            subtasks.get("ATLAS-001-T02", {}).get("status") == "DONE"
            and subtasks.get("ATLAS-001-T03", {}).get("status") == "CURRENT"
            and gate.get("current_subtask") == "ATLAS-001-T03"
            and execution.get("current_gate") == "ATLAS-001"
            and execution.get("current_subtask") == "ATLAS-001-T03",
            "Canonical Control Center did not advance T02 to DONE and T03 to CURRENT.",
        )

        events = state.get("events", [])

        require(
            any(
                isinstance(event, dict)
                and event.get("type") == "SUBTASK_COMPLETED"
                and event.get("payload", {}).get("id")
                == "ATLAS-001-T02"
                for event in events
            ),
            "Canonical T02 completion event is missing.",
        )

    else:
        require(
            subtasks.get("ATLAS-001-T02", {}).get("status") == "CURRENT"
            and subtasks.get("ATLAS-001-T03", {}).get("status") == "PENDING"
            and gate.get("current_subtask") == "ATLAS-001-T02"
            and execution.get("current_gate") == "ATLAS-001"
            and execution.get("current_subtask") == "ATLAS-001-T02",
            "T02 is no longer the current authorized subtask.",
        )


def validate_t02_source_state(state: dict[str, Any]) -> None:
    """Validate source-state authority for T02 without invoking T01's task guard."""
    check_t02_state(state)


def main() -> None:
    source_sha = os.environ.get("GITHUB_SHA", "")
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    ref = os.environ.get("GITHUB_REF", "")
    actor = os.environ.get("GITHUB_ACTOR", "")

    require(
        event == "push"
        and ref == "refs/heads/reos-development"
        and actor == OWNER,
        "Only the repository-owner push to reos-development may authorize T02 completion.",
    )

    require(
        len(source_sha) == 40
        and all(c in "0123456789abcdef" for c in source_sha),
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
        "Owner commit lacks the exact T02 completion authorization prefix.",
    )

    source_state = t01.json_object(
        subprocess.check_output(
            ["git", "show", f"{source_sha}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "source state",
    )

    validate_t02_source_state(source_state)

    # Both workflows must pass for the exact owner source commit.
    atlas_run = t01.publisher_run(source_sha)
    runtime_run = backend_run(source_sha)

    t01.git(
        "fetch",
        "--no-tags",
        "origin",
        "refs/heads/reos-development",
    )

    publisher_head = t01.git("rev-parse", "FETCH_HEAD")

    t01.git(
        "merge-base",
        "--is-ancestor",
        source_sha,
        publisher_head,
    )

    changed = set(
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
        not changed - {ATLAS_PATH},
        "Non-Atlas source files changed after the exact tested source commit.",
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
        "Publisher checkout is not clean.",
    )

    atlas = t01.json_object(
        subprocess.check_output(
            ["git", "show", f"{publisher_head}:{ATLAS_PATH}"],
            cwd=ROOT,
        ),
        "published Atlas",
    )

    # Retain all guarded T01 invariants.
    t01.validate_atlas(atlas, source_sha)

    metrics = validate_t02_atlas(
        atlas,
        source_sha,
    )

    state_path = ROOT / STATE_PATH

    current_state = t01.json_object(
        state_path.read_bytes(),
        "canonical state",
    )

    validate_t02_source_state(current_state)

    atlas_blob = t01.blob_sha(
        publisher_head,
        ATLAS_PATH,
    )

    evidence = ROOT / EVIDENCE_PATH
    evidence.parent.mkdir(parents=True, exist_ok=True)

    evidence.write_text(
        "# ATLAS-001-T02 — Guarded Completion Evidence\n\n"
        f"- Repository/branch: `{REPO}` / `{BRANCH}`\n"
        f"- Exact owner source commit: `{source_sha}`\n"
        f"- Atlas publisher run: [{atlas_run['id']}]"
        f"({atlas_run.get('html_url', '')})\n"
        f"- Backend/ACRL run: [{runtime_run['id']}]"
        f"({runtime_run.get('html_url', '')})\n"
        f"- Atlas publication HEAD: `{publisher_head}`\n"
        f"- Atlas blob: `{atlas_blob}`\n"
        f"- T16 exact Git test inventory: "
        f"`{metrics['t16_git_blob_match_count']}/"
        f"{metrics['t16_test_file_count']}`\n"
        f"- T17 handoff: `{metrics['t17_ready_for_handoff']}`\n"
        f"- T19 selection: `{metrics['t19_selection']}`\n"
        f"- T23 resolution/readback: "
        f"`{metrics['t23_resolution']}` / "
        f"`{metrics['t23_store_readback']}`\n"
        f"- T07: `{metrics['t07_status']}`\n"
        f"- T14: `{metrics['t14_decision']}` / "
        f"`{metrics['t14_status']}`\n"
        f"- T24: `{metrics['t24_decision']}` / "
        f"`{metrics['t24_status']}`\n"
        f"- Internal continuity recovery: "
        f"`{metrics['internal_continuity_recovered']}`\n"
        "- Exact T07/T14/T24 owner source blobs verified against Git.\n"
        "- Exact T16/T17/T19/T23 owner source blobs verified against Git.\n"
        "- No new registry, scanner, evidence store or continuity engine created.\n"
        "- T14 non-fast-resume decisions remain PARTIAL; no false fast-resume claim.\n"
        "- T24 uses only the exact T23 resolution request evidence IDs.\n"
        "- Control Center remains the sole canonical state writer.\n"
        "- Gate-level criteria remain PENDING; no gate approval or freeze is implied.\n",
        encoding="utf-8",
        newline="\n",
    )

    subprocess.run(
        [sys.executable, CONTROLLER, "verify-state"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )

    note = (
        f"Evidence: {EVIDENCE_PATH}; "
        f"Atlas run {atlas_run['id']}; "
        f"Backend/ACRL run {runtime_run['id']}; "
        f"source {source_sha}; Atlas blob {atlas_blob}; "
        "T16/T17/T19/T23 and T07/T14/T24 exact owner provenance verified; "
        "T24 recovery validated."
    )

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))

    import REOS_CONTROL_CENTER.reos_control_center as control_center

    control_center.PACKETS = Path("REOS_CONTROL_CENTER/packets")

    sys.argv = [
        CONTROLLER,
        "complete-subtask",
        "ATLAS-001-T02",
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

    completed = t01.json_object(
        state_path.read_bytes(),
        "post-transition state",
    )

    check_t02_state(
        completed,
        completed=True,
    )

    if (
        completed.get("session", {}).get("last_handoff")
        != "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt"
    ):
        stop("Control Center handoff path is not repository-relative.")

    with evidence.open(
        "a",
        encoding="utf-8",
        newline="\n",
    ) as stream:
        stream.write(
            f"- Post-transition state integrity SHA-256: "
            f"`{completed.get('integrity', {}).get('sha256')}`\n"
        )
        stream.write(
            "- Canonical Control Center result: "
            "`ATLAS-001-T02=DONE; ATLAS-001-T03=CURRENT`.\n"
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
        if path.startswith(
            "REOS_CONTROL_CENTER/snapshots/state_"
        )
        and path.endswith(".json")
    }

    require(
        len(snapshots) == 1
        and untracked == snapshots | {EVIDENCE_PATH},
        "Unexpected untracked files or missing canonical state snapshot.",
    )

    expected_tracked = {
        STATE_PATH,
        *PACKETS,
    }

    changed_tracked = set(
        filter(
            None,
            t01.git(
                "diff",
                "--name-only",
            ).splitlines(),
        )
    )

    require(
        changed_tracked == expected_tracked,
        "Control Center modified files outside state and handoff outputs.",
    )

    staged = sorted(
        expected_tracked
        | snapshots
        | {EVIDENCE_PATH}
    )

    t01.git(
        "add",
        "--",
        *staged,
    )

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
            ).splitlines()
        )
    )

    require(
        staged_paths == set(staged),
        "T02 staged-file allowlist mismatch.",
    )

    remote = t01.git(
        "ls-remote",
        "origin",
        "refs/heads/reos-development",
    ).split()

    require(
        len(remote) == 2 and remote[0] == publisher_head,
        "Branch changed during transition; refusing non-fast-forward push.",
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
        "HEAD:refs/heads/reos-development",
        capture=False,
    )

    t01.git(
        "fetch",
        "--no-tags",
        "origin",
        "refs/heads/reos-development",
    )

    readback = t01.git("rev-parse", "FETCH_HEAD")

    require(
        readback == transition_sha,
        "GitHub branch HEAD does not match the T02 transition commit.",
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

    remote_state = t01.json_object(
        subprocess.check_output(
            ["git", "show", f"{readback}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "remote state",
    )

    check_t02_state(
        remote_state,
        completed=True,
    )

    require(
        remote_state.get("integrity", {}).get("sha256")
        == control_center.calculate_hash(remote_state)
        and control_center.is_phase_coherent(remote_state),
        "Remote canonical state integrity or phase coherence failed.",
    )

    print(f"ATLAS_T02_SOURCE_COMMIT={source_sha}")
    print(f"ATLAS_T02_ATLAS_RUN={atlas_run['id']}")
    print(f"ATLAS_T02_BACKEND_RUN={runtime_run['id']}")
    print(f"ATLAS_T02_TRANSITION_COMMIT={transition_sha}")
    print(f"ATLAS_T02_REMOTE_READBACK=PASS {readback}")
    print("ATLAS_T02_CONTROL_CENTER_TRANSITION=PASS T02=DONE T03=CURRENT")
    print("ATLAS_T02_GATE_CRITERIA=UNCHANGED_PENDING")


if __name__ == "__main__":
    main()
