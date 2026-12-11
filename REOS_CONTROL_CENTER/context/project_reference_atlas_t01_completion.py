#!/usr/bin/env python3
"""Exact-evidence guard for ATLAS-001-T01; Control Center remains the sole state writer."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
REPO = "prajaktaranjane80-sketch/Homio"
BRANCH = "reos-development"
ATLAS_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
CONTROLLER = "REOS_CONTROL_CENTER/reos_control_center.py"
EVIDENCE_PATH = "REOS_CONTROL_CENTER/evidence/PROJECT-REFERENCE-ATLAS/T01-guarded-completion-evidence.md"
PACKETS = {
    "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt",
    "REOS_CONTROL_CENTER/REOS_NEXT_CHAT.txt",
}
OWNER = "prajaktaranjane80-sketch"
ROUTE_COUNT = 18
STATUSES = {"RESOLVED", "UNRESOLVED", "CONFLICTED"}


def stop(message: str) -> None:
    raise SystemExit("ATLAS_T01_GUARD=FAIL: " + message)


def git(*args: str, capture: bool = True) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        timeout=180,
        check=False,
    )
    if result.returncode:
        stop(f"git {' '.join(args[:3])} failed: {(result.stderr or '')[:500]}")
    return (result.stdout or "").strip() if capture else ""


def json_object(raw: bytes, label: str) -> dict:
    try:
        value = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        stop(f"{label} is invalid JSON: {exc}")
    if not isinstance(value, dict):
        stop(f"{label} root is not an object")
    return value


def blob_sha(commit: str, path: str) -> str:
    value = git("rev-parse", f"{commit}:{path}")
    if len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        stop(f"invalid Git blob identity for {path}")
    return value


def github_get(url: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        stop("GitHub Actions read token is unavailable")

    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "HOMIO-ATLAS-T01-GUARD",
        },
    )

    try:
        with urlopen(request, timeout=30) as response:
            value = json.loads(response.read().decode("utf-8"))
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        UnicodeError,
        json.JSONDecodeError,
    ) as exc:
        stop(f"GitHub Actions evidence lookup failed: {type(exc).__name__}: {exc}")

    if not isinstance(value, dict):
        stop("GitHub Actions API returned a malformed response")
    return value


def publisher_run(source_sha: str) -> dict:
    url = (
        f"https://api.github.com/repos/{REPO}/actions/workflows/"
        f"homio-project-reference-atlas.yml/runs"
        f"?branch={BRANCH}&event=push&per_page=100"
    )
    deadline = time.monotonic() + 42 * 60

    while time.monotonic() < deadline:
        items = github_get(url).get("workflow_runs", [])
        matches = [
            run for run in items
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
                if run.get("conclusion") != "success":
                    stop(
                        "exact-source Atlas publisher failed: "
                        f"{run.get('html_url')}"
                    )

                attempt = int(run.get("run_attempt", 1))
                jobs = github_get(
                    f"https://api.github.com/repos/{REPO}/actions/runs/"
                    f"{run['id']}/attempts/{attempt}/jobs?per_page=100"
                ).get("jobs", [])

                publisher = next(
                    (
                        job for job in jobs
                        if isinstance(job, dict)
                        and job.get("name")
                        == "Generate, publish and independently read back canonical Atlas"
                    ),
                    None,
                )

                if not publisher or publisher.get("conclusion") != "success":
                    stop("canonical Atlas publisher job did not pass")

                steps = {
                    step.get("name"): step.get("conclusion")
                    for step in publisher.get("steps", [])
                    if isinstance(step, dict)
                }

                required = (
                    "Run complete modular Atlas tests",
                    "Confirm publication and independently read back exact Atlas and EntryPoint source",
                )

                if any(steps.get(name) != "success" for name in required):
                    stop(
                        "complete modular Atlas tests or exact remote readback "
                        "did not pass"
                    )

                print(f"ATLAS_PUBLISHER_RUN=PASS id={run['id']} attempt={attempt}")
                print(f"ATLAS_PUBLISHER_URL={run.get('html_url', '')}")
                return run

        time.sleep(15)

    stop(f"no successful push-triggered Atlas run for exact source {source_sha}")


def validate_atlas(atlas: dict, source_sha: str) -> dict:
    if atlas.get("status") not in {"CURRENT", "PARTIAL"}:
        stop(f"Atlas status is {atlas.get('status')!r}")

    base = atlas.get("source_baseline", {})
    if (
        not isinstance(base, dict)
        or base.get("repository") != REPO
        or base.get("source_branch") != BRANCH
        or base.get("publication_branch") != BRANCH
    ):
        stop("Atlas repository/branch source identity is not canonical")

    expected_entrypoint = blob_sha(source_sha, ENTRYPOINT_PATH)
    expected_state = blob_sha(source_sha, STATE_PATH)

    if (
        base.get("source_commit_sha") != source_sha
        or base.get("entrypoint_blob_sha") != expected_entrypoint
        or base.get("state_json_blob_sha") != expected_state
    ):
        stop("Atlas source commit, EntryPoint blob or state blob is stale/mismatched")

    integrity = atlas.get("integrity", {})
    material = dict(atlas)
    material.pop("integrity", None)
    material.pop("integrity_validation", None)

    digest = hashlib.sha256(
        json.dumps(
            material,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()

    if not isinstance(integrity, dict) or integrity.get("sha256") != digest:
        stop("published Atlas integrity SHA-256 failed")

    modules = atlas.get("modules")
    if not isinstance(modules, list):
        stop("Atlas modules collection is missing")

    by_module = {
        item.get("module"): item
        for item in modules
        if isinstance(item, dict)
    }

    owner_module = by_module.get("ownership_intelligence")
    repo_module = by_module.get("repository_intelligence")

    if (
        not isinstance(owner_module, dict)
        or not isinstance(repo_module, dict)
        or owner_module.get("errors")
        or repo_module.get("errors")
    ):
        stop("Atlas ownership/repository intelligence modules are missing or contain errors")

    records = owner_module.get("records")
    if not isinstance(records, list) or len(records) != 1 or not isinstance(records[0], dict):
        stop("Atlas ownership module must have one reconciliation record")

    data = records[0]
    registry = data.get("registry_extraction", {})

    if (
        not isinstance(registry, dict)
        or registry.get("status") != "STATIC_ENTRIES_RESOLVED"
        or registry.get("assignment_count") != 1
        or registry.get("dynamic_expressions_executed") is not False
        or registry.get("unresolved_entries")
        or registry.get("canonical_parser_reused") is not True
    ):
        stop("safe canonical ACRL_OWNER_ROUTING extraction is not proven")

    route_data = data.get("entrypoint_route_directory_reconciliation", {})
    routes = route_data.get("routes") if isinstance(route_data, dict) else None

    if not isinstance(routes, list) or len(routes) != ROUTE_COUNT:
        stop(f"expected exactly {ROUTE_COUNT} ACRL routes")

    route_map = {
        item.get("route_key"): item
        for item in routes
        if isinstance(item, dict)
    }

    if len(route_map) != ROUTE_COUNT or any(
        item.get("binding_status") != "EXACT"
        for item in routes
        if isinstance(item, dict)
    ):
        stop("registered ACRL routes are missing, duplicate or not exactly bound")

    expected_metrics = {
        "route_count": ROUTE_COUNT,
        "exact_registration_count": ROUTE_COUNT,
        "ambiguous_registration_count": 0,
        "missing_directory_count": 0,
        "duplicate_owner_id_route_count": 0,
        "invalid_route_count": 0,
        "document_registry_path_not_tracked_count": 0,
        "document_registry_reference_error_count": 0,
        "document_registry_path_binding_count": ROUTE_COUNT,
    }

    for key, expected in expected_metrics.items():
        if route_data.get(key) != expected:
            stop(f"route reconciliation metric {key} must be {expected}")

    if (
        route_data.get("document_registry_status") != "STATIC_ENTRIES_RESOLVED"
        or route_data.get("document_registry_assignment_count") != 1
        or route_data.get("document_registry_entries_are_authoritative") is not True
        or route_data.get("document_registry_path_bindings_complete") is not True
        or route_data.get("document_registry_paths_are_source_bound") is not True
        or route_data.get("status") != "CURRENT"
    ):
        stop("exact source-bound DOCUMENT_REGISTRY path reconciliation did not pass")

    t14 = route_map.get("resume_and_repository_context")
    t14_path = (
        "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        "T14_Repository_Intelligence_Context"
    )

    if (
        not isinstance(t14, dict)
        or t14.get("registered_owner_id") != "acrl_t14"
        or t14.get("document_registry_path") != t14_path
        or t14.get("candidate_owner_directories") != [t14_path]
        or t14.get("matched_owner_directory") != t14_path
        or data.get("t14_context_and_full_regression_distinct") is not True
    ):
        stop("T14 route does not resolve exclusively to its existing Repository Context owner")

    physical_owners = data.get("owners", [])
    regression = next(
        (
            owner for owner in physical_owners
            if isinstance(owner, dict)
            and owner.get("directory_name") == "T14_Full_Regression"
        ),
        None,
    )

    if (
        not regression
        or regression.get("entrypoint_registration_status")
        != "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"
    ):
        stop("T14 Full Regression is not preserved as its separate physical owner")

    inventory = data.get("inventory_reconciliation", {})
    repo_metrics = repo_module.get("metrics", {})
    total = (
        repo_metrics.get("tracked_entry_count")
        if isinstance(repo_metrics, dict)
        else None
    )
    outcomes = inventory.get("records") if isinstance(inventory, dict) else None

    if (
        isinstance(total, bool)
        or not isinstance(total, int)
        or total <= 0
        or not isinstance(outcomes, list)
        or len(outcomes) != total
    ):
        stop("ownership outcomes do not cover the Git-authoritative tracked inventory")

    if (
        inventory.get("inventory_count") != total
        or inventory.get("record_count") != total
        or inventory.get("inventory_coverage_complete") is not True
        or inventory.get("all_tracked_paths_have_one_explicit_outcome") is not True
        or inventory.get("no_default_or_guessed_owner_assigned") is not True
    ):
        stop("tracked-path ownership coverage is incomplete or guessed")

    counts = {status: 0 for status in STATUSES}
    paths = set()

    for item in outcomes:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("path"), str)
            or not item["path"]
            or item["path"] in paths
        ):
            stop("ownership inventory has malformed or duplicate path identities")

        paths.add(item["path"])
        object_sha = item.get("object_sha")
        mode = item.get("mode")
        object_type = item.get("object_type")
        expected_object_type = {
            "100644": "blob",
            "100755": "blob",
            "120000": "blob",
            "160000": "commit",
        }.get(mode)
        source_provenance = item.get("authority_provenance")

        if (
            not isinstance(object_sha, str)
            or len(object_sha) != 40
            or any(char not in "0123456789abcdef" for char in object_sha)
            or expected_object_type != object_type
            or item.get("source_commit_sha") != source_sha
            or not isinstance(source_provenance, dict)
            or source_provenance.get("entrypoint_path") != ENTRYPOINT_PATH
            or source_provenance.get("entrypoint_blob_sha") != expected_entrypoint
        ):
            stop("tracked path has invalid exact Git SHA/mode or EntryPoint provenance")

        status = item.get("ownership_status")
        if status not in STATUSES:
            stop("a tracked path has no single RESOLVED/UNRESOLVED/CONFLICTED outcome")

        counts[status] += 1

        if status in {"UNRESOLVED", "CONFLICTED"} and not item.get("reason_codes"):
            stop("unresolved/conflicted path is missing its explicit reason")

        if status == "CONFLICTED" and len(
            set(item.get("owner_candidates", []))
        ) < 2:
            stop("conflicted path lacks multiple owner candidates")

    metric_keys = {
        "RESOLVED": "resolved_count",
        "UNRESOLVED": "unresolved_count",
        "CONFLICTED": "conflicted_count",
    }

    if sum(counts.values()) != total or any(
        inventory.get(metric_keys[key]) != value
        for key, value in counts.items()
    ):
        stop("ownership outcome counts do not reconcile to the tracked inventory")

    if (
        counts["CONFLICTED"]
        or inventory.get("stale_owner_reference_count") != 0
        or inventory.get("invalid_provenance_count") != 0
    ):
        stop("conflicted, stale or invalid Git provenance remains")

    print(f"ATLAS_T01_ROUTE_BINDINGS=PASS {ROUTE_COUNT}/{ROUTE_COUNT}")
    print(
        f"ATLAS_T01_TRACKED_PATH_OUTCOMES=PASS {total}/{total} "
        f"resolved={counts['RESOLVED']} "
        f"unresolved={counts['UNRESOLVED']} conflicted=0"
    )

    return {
        "inventory_count": total,
        "resolved": counts["RESOLVED"],
        "unresolved": counts["UNRESOLVED"],
        "conflicted": counts["CONFLICTED"],
        "entrypoint_sha": expected_entrypoint,
        "state_blob_sha": expected_state,
        "atlas_integrity": digest,
        "route_count": ROUTE_COUNT,
    }


def check_state(state: dict, completed: bool = False) -> None:
    execution = state.get("execution", {})
    gate = state.get("gate_plans", {}).get("ATLAS-001", {})
    subtasks = {
        item.get("id"): item
        for item in gate.get("subtasks", [])
        if isinstance(item, dict)
    }
    criteria = gate.get("criteria_state", [])

    if (
        gate.get("status") != "CURRENT"
        or len(criteria) != 16
        or any(item.get("status") != "PENDING" for item in criteria)
    ):
        stop("ATLAS-001 gate or its sixteen gate-level criteria changed unexpectedly")

    if completed:
        if (
            subtasks.get("ATLAS-001-T01", {}).get("status") != "DONE"
            or subtasks.get("ATLAS-001-T02", {}).get("status") != "CURRENT"
            or gate.get("current_subtask") != "ATLAS-001-T02"
            or execution.get("current_gate") != "ATLAS-001"
            or execution.get("current_subtask") != "ATLAS-001-T02"
        ):
            stop("canonical Control Center did not advance T01 to DONE and T02 to CURRENT")

        events = state.get("events", [])
        if not any(
            isinstance(event, dict)
            and event.get("type") == "SUBTASK_COMPLETED"
            and event.get("payload", {}).get("id") == "ATLAS-001-T01"
            for event in events
        ):
            stop("canonical T01 completion event is missing")

    else:
        if (
            gate.get("current_subtask") != "ATLAS-001-T01"
            or execution.get("current_gate") != "ATLAS-001"
            or execution.get("current_subtask") != "ATLAS-001-T01"
            or subtasks.get("ATLAS-001-T01", {}).get("status") != "CURRENT"
            or subtasks.get("ATLAS-001-T02", {}).get("status") != "PENDING"
        ):
            stop("ATLAS-001-T01 is no longer the current authorized subtask")


def main() -> None:
    source_sha, event, ref, actor = (
        os.environ.get(key, "")
        for key in ("GITHUB_SHA", "GITHUB_EVENT_NAME", "GITHUB_REF", "GITHUB_ACTOR")
    )

    if (
        event != "push"
        or ref != "refs/heads/reos-development"
        or actor != OWNER
    ):
        stop("only the repository-owner push to reos-development may authorize T01 completion")

    if len(source_sha) != 40 or any(
        char not in "0123456789abcdef" for char in source_sha
    ):
        stop("GITHUB_SHA is invalid")

    message = git("show", "-s", "--format=%s", source_sha)
    if not message.startswith("[CONTROL-CENTER-COMPLETE-ATLAS-001-T01]"):
        stop("owner commit lacks the exact T01 completion authorization prefix")

    source_state = json_object(
        subprocess.check_output(
            ["git", "show", f"{source_sha}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "source state",
    )
    check_state(source_state)

    run = publisher_run(source_sha)

    git("fetch", "--no-tags", "origin", "refs/heads/reos-development")
    publisher_head = git("rev-parse", "FETCH_HEAD")
    git("merge-base", "--is-ancestor", source_sha, publisher_head)

    changed = set(
        filter(
            None,
            git("diff", "--name-only", source_sha, publisher_head).splitlines(),
        )
    )
    if changed - {ATLAS_PATH}:
        stop("non-Atlas source files changed after the exact source commit")

    git("checkout", "--detach", publisher_head)
    if git("status", "--porcelain=v1", "--untracked-files=all"):
        stop("publisher checkout is not clean")

    atlas = json_object(
        subprocess.check_output(
            ["git", "show", f"{publisher_head}:{ATLAS_PATH}"],
            cwd=ROOT,
        ),
        "published Atlas",
    )
    metrics = validate_atlas(atlas, source_sha)
    atlas_blob = blob_sha(publisher_head, ATLAS_PATH)

    state_file = ROOT / STATE_PATH
    check_state(json_object(state_file.read_bytes(), "canonical state"))

    evidence = ROOT / EVIDENCE_PATH
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(
        "# ATLAS-001-T01 — Guarded Completion Evidence\n\n"
        f"- Repository/branch: `{REPO}` / `{BRANCH}`\n"
        f"- Owner source commit: `{source_sha}`\n"
        f"- Atlas publisher run: [{run['id']}]({run.get('html_url', '')})\n"
        f"- Atlas publication branch HEAD: `{publisher_head}`\n"
        f"- Atlas blob/integrity: `{atlas_blob}` / `{metrics['atlas_integrity']}`\n"
        f"- EntryPoint/state source blobs: `{metrics['entrypoint_sha']}` / `{metrics['state_blob_sha']}`\n"
        f"- Exact ACRL route bindings: `{metrics['route_count']}/{metrics['route_count']}`\n"
        f"- Tracked path outcomes: `{metrics['inventory_count']}/{metrics['inventory_count']}`\n"
        f"- Resolved/unresolved/conflicted: `{metrics['resolved']}` / `{metrics['unresolved']}` / `0`\n"
        "- Stale owner references and invalid SHA/mode provenance: `0`\n"
        "- T14 route: exact existing Repository Context path; Full Regression remains a separate physical owner.\n"
        "- State writer: existing `reos_control_center.py complete-subtask` only.\n"
        "- Gate-level criteria remain PENDING; no gate approval/freeze or B4 change is implied.\n",
        encoding="utf-8",
        newline="\n",
    )

    controller = str(ROOT / CONTROLLER)
    subprocess.run(
        [sys.executable, controller, "verify-state"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )

    note = (
        f"Evidence: {EVIDENCE_PATH}; Atlas workflow run {run['id']}; "
        f"source {source_sha}; Atlas blob {atlas_blob}; "
        f"18 exact routes; {metrics['inventory_count']} explicit tracked-path outcomes"
    )

    # Match the canonical guarded-transition convention so state.json stores
    # the repository-relative packet path, never an ephemeral runner path.
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    import REOS_CONTROL_CENTER.reos_control_center as control_center

    control_center.PACKETS = Path("REOS_CONTROL_CENTER/packets")
    sys.argv = [
        CONTROLLER,
        "complete-subtask",
        "ATLAS-001-T01",
        "--note",
        note,
    ]
    control_center.main()

    subprocess.run(
        [sys.executable, controller, "verify-state"],
        cwd=ROOT,
        check=True,
        timeout=60,
    )

    completed = json_object(
        (ROOT / STATE_PATH).read_bytes(),
        "post-transition state",
    )
    check_state(completed, completed=True)

    if completed.get("session", {}).get("last_handoff") != "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt":
        stop("Control Center handoff path is not repository-relative")

    with evidence.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(
            f"- Post-transition state integrity SHA-256: "
            f"`{completed.get('integrity', {}).get('sha256')}`\n"
        )
        stream.write(
            "- Canonical Control Center result: "
            "`ATLAS-001-T01=DONE; ATLAS-001-T02=CURRENT`.\n"
        )

    untracked = set(
        filter(
            None,
            git("ls-files", "--others", "--exclude-standard").splitlines(),
        )
    )
    snapshots = {
        path
        for path in untracked
        if path.startswith("REOS_CONTROL_CENTER/snapshots/state_")
        and path.endswith(".json")
    }

    if len(snapshots) != 1 or untracked != snapshots | {EVIDENCE_PATH}:
        stop("unexpected untracked files or missing canonical state snapshot")

    expected_tracked = {STATE_PATH, *PACKETS}
    changed_tracked = set(
        filter(None, git("diff", "--name-only").splitlines())
    )

    if changed_tracked != expected_tracked:
        stop("Control Center modified files outside state and handoff outputs")

    staged = sorted(expected_tracked | snapshots | {EVIDENCE_PATH})
    git("add", "--", *staged)
    git("-c", "core.whitespace=cr-at-eol", "diff", "--cached", "--check")

    if set(
        filter(None, git("diff", "--cached", "--name-only").splitlines())
    ) != set(staged):
        stop("staged file allowlist mismatch")

    remote = git("ls-remote", "origin", "refs/heads/reos-development").split()
    if len(remote) != 2 or remote[0] != publisher_head:
        stop("branch changed during transition; refusing non-fast-forward push")

    git(
        "-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "-m",
        "[CONTROL-CENTER-COMPLETE-ATLAS-001-T01] guarded evidence-backed completion",
        capture=False,
    )

    transition_sha = git("rev-parse", "HEAD")
    git("push", "origin", "HEAD:refs/heads/reos-development", capture=False)
    git("fetch", "--no-tags", "origin", "refs/heads/reos-development")

    readback = git("rev-parse", "FETCH_HEAD")
    if readback != transition_sha:
        stop("GitHub branch HEAD does not match transition commit")

    for path in staged:
        remote_bytes = subprocess.check_output(
            ["git", "show", f"{readback}:{path}"],
            cwd=ROOT,
        )
        if remote_bytes != (ROOT / path).read_bytes():
            stop(f"GitHub byte-for-byte readback failed: {path}")

    remote_state = json_object(
        subprocess.check_output(
            ["git", "show", f"{readback}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "remote state",
    )
    check_state(remote_state, completed=True)

    if (
        remote_state.get("integrity", {}).get("sha256")
        != control_center.calculate_hash(remote_state)
        or not control_center.is_phase_coherent(remote_state)
    ):
        stop("remote canonical state integrity/phase coherence did not verify")

    print(f"ATLAS_T01_TRANSITION_COMMIT={transition_sha}")
    print(f"ATLAS_T01_REMOTE_READBACK=PASS {readback}")
    print("ATLAS_T01_CONTROL_CENTER_TRANSITION=PASS T01=DONE T02=CURRENT")
    print("ATLAS_T01_GATE_CRITERIA=UNCHANGED_PENDING")


if __name__ == "__main__":
    main()
