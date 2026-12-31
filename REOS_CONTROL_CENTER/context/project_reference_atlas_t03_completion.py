
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

from REOS_CONTROL_CENTER.context import (
    project_reference_atlas_t01_completion as t01,
    project_reference_atlas_t02_completion as t02,
)


ROOT = t01.ROOT
REPO = t01.REPO
BRANCH = t01.BRANCH
OWNER = t01.OWNER
STATE_PATH = t01.STATE_PATH
ATLAS_PATH = t01.ATLAS_PATH
CONTROLLER = t01.CONTROLLER
PACKETS = t01.PACKETS

SCHEMA_PATH = (
    "REOS_CONTROL_CENTER/contracts/"
    "project_reference_atlas.schema.json"
)

PREFIX = "[CONTROL-CENTER-COMPLETE-ATLAS-001-T03]"

EXPECTED_TOP_LEVEL_PREFIX = [
    "atlas_schema_version",
    "status",
    "repository",
    "source_baseline",
    "authority_model",
    "session_pack",
]

# Empirical measurements from the connected ChatGPT GitHub reader.
# The values are checked against the exact historical Git object below.
# This is a test/guard contract, not a separate evidence store.
RETRIEVAL_BASELINE = {
    "reader": "Connected ChatGPT GitHub file retrieval",
    "measured_on": "2026-12-31",
    "source_commit_sha": (
        "d9600e37b0ec8917de862daece2da715b1100a43"
    ),
    "publication_head_sha": (
        "113c0164418e3fb4ecf80b0a6a86d9d8b7181a51"
    ),
    "atlas_blob_sha": (
        "f5378a6dc7a838d670a93ace2ecc592c4c9ffbcd"
    ),
    "full_read_bytes": 13724463,
    "full_read_elapsed_ms": 3139,
    "targeted_start_line": 33,
    "targeted_end_line": 281,
    "targeted_line_count": 249,
    "targeted_read_bytes": 18453,
    "targeted_read_elapsed_ms": 3042,
    "full_to_targeted_ratio": 743.8,
    "targeted_percent_of_full": 0.1345,
    "targeted_matches_full_read_slice": True,
    "targeted_json_object_valid": True,
    "session_pack_section_bytes": 16379,
    "fresh_chat_acceptance": "UNKNOWN",
    "hidden_platform_token_budget": (
        "UNKNOWN_NOT_EXPOSED_BY_RETRIEVAL_INTERFACE"
    ),
}


class AtlasT03CompletionError(ValueError):
    """Raised when T03 evidence or guarded transition is invalid."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AtlasT03CompletionError(message)


def git(*args: str, capture: bool = True) -> str:
    return t01.git(*args, capture=capture)


def json_object(raw: bytes, label: str) -> dict[str, Any]:
    return t01.json_object(raw, label)


def extract_session_pack_object(
    targeted_text: str,
) -> dict[str, Any]:
    key_position = targeted_text.find('"session_pack"')

    require(
        key_position >= 0,
        "Targeted retrieval does not contain the Session Pack key.",
    )

    object_position = targeted_text.find("{", key_position)

    require(
        object_position >= 0,
        "Targeted retrieval does not contain a Session Pack object.",
    )

    depth = 0
    in_string = False
    escaped = False
    end_position = -1

    for index in range(object_position, len(targeted_text)):
        character = targeted_text[index]

        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue

        if character == '"':
            in_string = True
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1

            if depth == 0:
                end_position = index + 1
                break

    require(
        end_position > object_position,
        "Targeted Session Pack JSON object is incomplete.",
    )

    try:
        parsed = json.loads(
            targeted_text[object_position:end_position]
        )
    except json.JSONDecodeError as exc:
        raise AtlasT03CompletionError(
            f"Targeted Session Pack JSON is invalid: {exc}"
        ) from exc

    require(
        isinstance(parsed, dict),
        "Targeted Session Pack JSON root is not an object.",
    )

    return parsed


def validate_retrieval_baseline() -> dict[str, Any]:
    """Verify the measured ChatGPT retrieval baseline against its Git blob."""

    baseline = RETRIEVAL_BASELINE
    publication_head = baseline["publication_head_sha"]

    actual_blob_sha = git(
        "rev-parse",
        f"{publication_head}:{ATLAS_PATH}",
    )

    require(
        actual_blob_sha == baseline["atlas_blob_sha"],
        "Measured retrieval baseline no longer matches its exact Git blob.",
    )

    raw = subprocess.check_output(
        [
            "git",
            "show",
            f"{publication_head}:{ATLAS_PATH}",
        ],
        cwd=ROOT,
    )

    require(
        len(raw) == baseline["full_read_bytes"],
        "Full retrieval byte count differs from the measured Git blob.",
    )

    atlas = json_object(raw, "measured retrieval baseline Atlas")

    require(
        atlas.get("repository") == REPO
        and atlas.get("source_baseline", {}).get("source_commit_sha")
        == baseline["source_commit_sha"],
        "Measured retrieval source identity does not match its baseline.",
    )

    require(
        atlas.get("integrity", {}).get("sha256")
        == t01.validate_atlas(atlas, baseline["source_commit_sha"])[
            "atlas_integrity"
        ],
        "Measured retrieval baseline integrity did not validate.",
    )

    lines = raw.decode("utf-8-sig").splitlines()
    start_line = baseline["targeted_start_line"]
    end_line = baseline["targeted_end_line"]

    require(
        len(lines) >= end_line,
        "Measured Session Pack line range is no longer available.",
    )

    targeted_text = "\n".join(
        lines[start_line - 1:end_line]
    )

    targeted_bytes = targeted_text.encode("utf-8")

    require(
        len(targeted_bytes) == baseline["targeted_read_bytes"],
        "Targeted Session Pack byte count differs from the measured slice.",
    )

    require(
        end_line - start_line + 1
        == baseline["targeted_line_count"],
        "Measured Session Pack line count is inconsistent.",
    )

    targeted_pack = extract_session_pack_object(targeted_text)

    require(
        targeted_pack == atlas.get("session_pack"),
        "Targeted Session Pack differs from the full Atlas object.",
    )

    metrics = atlas.get("serialization_metrics", {})

    require(
        metrics.get("session_pack_top_level_index") == 5
        and metrics.get("session_pack_is_immediately_after_identity_header")
        is True
        and metrics.get("section_bytes", {}).get("session_pack")
        == baseline["session_pack_section_bytes"],
        "Measured Atlas Session Pack structure differs from its baseline.",
    )

    actual_ratio = round(
        baseline["full_read_bytes"]
        / baseline["targeted_read_bytes"],
        1,
    )

    actual_percent = round(
        baseline["targeted_read_bytes"]
        * 100
        / baseline["full_read_bytes"],
        4,
    )

    require(
        math.isclose(
            actual_ratio,
            baseline["full_to_targeted_ratio"],
            rel_tol=0,
            abs_tol=0.05,
        ),
        "Full-to-targeted retrieval ratio is inconsistent.",
    )

    require(
        math.isclose(
            actual_percent,
            baseline["targeted_percent_of_full"],
            rel_tol=0,
            abs_tol=0.0001,
        ),
        "Targeted retrieval percentage is inconsistent.",
    )

    require(
        baseline["targeted_matches_full_read_slice"] is True
        and baseline["targeted_json_object_valid"] is True
        and baseline["fresh_chat_acceptance"] == "UNKNOWN"
        and baseline["hidden_platform_token_budget"]
        == "UNKNOWN_NOT_EXPOSED_BY_RETRIEVAL_INTERFACE",
        "Retrieval acceptance or context-budget status is overstated.",
    )

    return {
        "atlas": atlas,
        "session_pack": targeted_pack,
        "atlas_blob_sha": actual_blob_sha,
        "full_read_bytes": len(raw),
        "targeted_read_bytes": len(targeted_bytes),
    }


def check_t03_state(
    state: Mapping[str, Any],
    *,
    completed: bool = False,
) -> None:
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

    require(
        subtasks.get("ATLAS-001-T01", {}).get("status") == "DONE"
        and subtasks.get("ATLAS-001-T02", {}).get("status") == "DONE",
        "T01 and T02 must remain DONE before T03 completion.",
    )

    if completed:
        require(
            subtasks.get("ATLAS-001-T03", {}).get("status") == "DONE"
            and subtasks.get("ATLAS-001-T04", {}).get("status") == "CURRENT"
            and gate.get("current_subtask") == "ATLAS-001-T04"
            and execution.get("current_gate") == "ATLAS-001"
            and execution.get("current_subtask") == "ATLAS-001-T04",
            "Control Center did not advance T03 to DONE and T04 to CURRENT.",
        )

        events = state.get("events", [])

        require(
            any(
                isinstance(event, Mapping)
                and event.get("type") == "SUBTASK_COMPLETED"
                and isinstance(event.get("payload"), Mapping)
                and event["payload"].get("id") == "ATLAS-001-T03"
                for event in events
            ),
            "Canonical T03 completion event is missing.",
        )

    else:
        require(
            subtasks.get("ATLAS-001-T03", {}).get("status") == "CURRENT"
            and subtasks.get("ATLAS-001-T04", {}).get("status") == "PENDING"
            and gate.get("current_subtask") == "ATLAS-001-T03"
            and execution.get("current_gate") == "ATLAS-001"
            and execution.get("current_subtask") == "ATLAS-001-T03",
            "ATLAS-001-T03 is no longer the current authorized subtask.",
        )


def walk_mappings(value: Any):
    if isinstance(value, Mapping):
        yield value

        for child in value.values():
            yield from walk_mappings(child)

    elif isinstance(value, list):
        for child in value:
            yield from walk_mappings(child)


def validate_t03_atlas(
    atlas: dict[str, Any],
    source_sha: str,
    publisher_head: str,
) -> dict[str, Any]:
    # Preserve the full existing T01 source, ownership and integrity gate.
    t01_metrics = t01.validate_atlas(atlas, source_sha)

    schema = json_object(
        (ROOT / SCHEMA_PATH).read_bytes(),
        "Atlas schema",
    )

    try:
        import jsonschema
    except ImportError as exc:
        raise AtlasT03CompletionError(
            f"jsonschema dependency is unavailable: {exc}"
        ) from exc

    validator_class = jsonschema.validators.validator_for(schema)
    validator_class.check_schema(schema)

    errors = sorted(
        validator_class(schema).iter_errors(atlas),
        key=lambda error: (
            tuple(str(item) for item in error.absolute_path),
            error.message,
        ),
    )

    require(
        not errors,
        "Published Atlas failed schema validation: "
        + json.dumps(
            [
                {
                    "path": list(error.absolute_path),
                    "message": error.message,
                }
                for error in errors[:20]
            ],
            ensure_ascii=False,
        ),
    )

    schema_version = (
        schema.get("properties", {})
        .get("atlas_schema_version", {})
        .get("const")
    )

    require(
        isinstance(schema_version, str)
        and atlas.get("atlas_schema_version") == schema_version,
        "Published Atlas version does not match the canonical schema.",
    )

    expected_schema_sha = t01.blob_sha(
        publisher_head,
        SCHEMA_PATH,
    )

    require(
        atlas.get("source_baseline", {}).get("atlas_schema_blob_sha")
        == expected_schema_sha,
        "Atlas schema provenance does not match the exact publisher source.",
    )

    require(
        list(atlas)[:6] == EXPECTED_TOP_LEVEL_PREFIX,
        "Session Pack is not serialized immediately after the identity header.",
    )

    metrics = atlas.get("serialization_metrics", {})

    require(
        isinstance(metrics, Mapping)
        and metrics.get("deterministic_key_order") is True
        and metrics.get("session_pack_top_level_index") == 5
        and metrics.get("session_pack_is_immediately_after_identity_header")
        is True
        and metrics.get("top_level_key_count") == len(atlas),
        "Atlas deterministic serialization or Session Pack metrics are invalid.",
    )

    require(
        isinstance(atlas.get("session_pack"), Mapping),
        "Published Session Pack is missing or malformed.",
    )

    modules = atlas.get("modules")

    require(
        isinstance(modules, list),
        "Canonical Atlas modules collection is missing.",
    )

    module_map: dict[str, dict[str, Any]] = {}

    for item in modules:
        require(
            isinstance(item, dict)
            and isinstance(item.get("module"), str)
            and item["module"].strip(),
            "Atlas contains a malformed module identity.",
        )

        name = item["module"]

        require(
            name not in module_map,
            f"Atlas contains duplicate module identity: {name}",
        )

        module_map[name] = item

    references = [
        node["canonical_module_record_ref"]
        for node in walk_mappings(atlas)
        if isinstance(node.get("canonical_module_record_ref"), str)
    ]

    require(
        bool(references)
        and all(reference in module_map for reference in references),
        "A canonical module record reference is missing or unresolved.",
    )

    require(
        isinstance(atlas.get("inventory"), Mapping)
        and isinstance(
            atlas["inventory"].get("entries"),
            list,
        ),
        "Canonical repository inventory projection is missing.",
    )

    repository_module = module_map.get("repository_intelligence")

    require(
        isinstance(repository_module, Mapping)
        and repository_module.get("records") == []
        and repository_module.get("canonical_records_ref")
        == "inventory.entries",
        "Repository inventory is not stored in one canonical location.",
    )

    record_count = 0
    record_signatures: set[str] = set()

    for item in modules:
        records = item.get("records", [])

        require(
            isinstance(records, list),
            f"Module records are malformed: {item['module']}",
        )

        record_count += len(records)

        for record in records:
            require(
                isinstance(record, Mapping),
                f"Module contains a non-object record: {item['module']}",
            )

            signature = json.dumps(
                record,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

            require(
                signature not in record_signatures,
                "Duplicate canonical module record payload detected.",
            )

            record_signatures.add(signature)

    for key, section in atlas.items():
        if key == "modules":
            continue

        for candidate in walk_mappings(section):
            signature = json.dumps(
                candidate,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

            require(
                signature not in record_signatures,
                f"Full module record was duplicated outside modules: {key}",
            )

    require(
        metrics.get("canonical_module_record_count") == record_count
        and metrics.get("canonical_module_reference_count")
        == len(references),
        "Canonical module record/reference metrics do not reconcile.",
    )

    module_statuses = atlas.get("provenance", {}).get(
        "module_statuses",
        {},
    )

    require(
        isinstance(module_statuses, Mapping),
        "Module status provenance is missing.",
    )

    has_unverified_module = any(
        status != "CURRENT"
        for status in module_statuses.values()
    )

    external = atlas.get("external_dependencies", {})

    require(
        isinstance(external, Mapping),
        "External dependency status is malformed.",
    )

    has_unverified_external = external.get("status") != "CURRENT"

    if has_unverified_module or has_unverified_external:
        require(
            atlas.get("status") == "PARTIAL",
            "Atlas must remain PARTIAL while required evidence is incomplete.",
        )

    require(
        atlas.get("status") in {"CURRENT", "PARTIAL"},
        "Published Atlas has an unsupported overall status.",
    )

    retrieval = metrics.get("retrieval", {})

    require(
        isinstance(retrieval, Mapping)
        and retrieval.get("fresh_chat_acceptance") == "UNKNOWN",
        "Atlas falsely claims fresh-chat acceptance.",
    )

    return {
        "schema_version": schema_version,
        "schema_blob_sha": expected_schema_sha,
        "atlas_blob_sha": None,
        "atlas_integrity_sha256": t01_metrics["atlas_integrity"],
        "module_count": len(modules),
        "module_record_count": record_count,
        "module_reference_count": len(references),
        "atlas_status": atlas["status"],
        "session_pack_bytes": metrics.get("section_bytes", {}).get(
            "session_pack"
        ),
    }


def main() -> None:
    source_sha = os.environ.get("GITHUB_SHA", "")
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    ref = os.environ.get("GITHUB_REF", "")
    actor = os.environ.get("GITHUB_ACTOR", "")

    require(
        event == "push"
        and ref == "refs/heads/reos-development"
        and actor == OWNER,
        "Only the repository-owner push to reos-development may authorize T03.",
    )

    require(
        len(source_sha) == 40
        and all(
            character in "0123456789abcdef"
            for character in source_sha
        ),
        "GITHUB_SHA is invalid.",
    )

    message = git(
        "show",
        "-s",
        "--format=%s",
        source_sha,
    )

    require(
        message.startswith(PREFIX),
        "Owner commit lacks the exact T03 completion authorization prefix.",
    )

    source_state = json_object(
        subprocess.check_output(
            ["git", "show", f"{source_sha}:{STATE_PATH}"],
            cwd=ROOT,
        ),
        "source state",
    )

    check_t03_state(source_state)

    # This validates the real connected-reader measurements against their
    # exact historical Git object, not an independently invented JSON report.
    retrieval = validate_retrieval_baseline()

    # Both existing required CI owners must pass for the exact source SHA.
    atlas_run = t01.publisher_run(source_sha)
    runtime_run = t02.backend_run(source_sha)

    git(
        "fetch",
        "--no-tags",
        "origin",
        "refs/heads/reos-development",
    )

    publisher_head = git("rev-parse", "FETCH_HEAD")

    git(
        "merge-base",
        "--is-ancestor",
        source_sha,
        publisher_head,
    )

    changed = set(
        filter(
            None,
            git(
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

    git(
        "checkout",
        "--detach",
        publisher_head,
    )

    require(
        not git(
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
        ),
        "Publisher checkout is not clean.",
    )

    atlas = json_object(
        subprocess.check_output(
            ["git", "show", f"{publisher_head}:{ATLAS_PATH}"],
            cwd=ROOT,
        ),
        "published Atlas",
    )

    atlas_metrics = validate_t03_atlas(
        atlas,
        source_sha,
        publisher_head,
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

    check_t03_state(canonical_state)

    # The Control Center state transition is the durable record.
    # No separate evidence JSON or Markdown file is created.
    note = (
        "T03 acceptance verified; "
        f"Atlas publisher run={atlas_run['id']} "
        f"({atlas_run.get('html_url', '')}); "
        f"Backend/ACRL run={runtime_run['id']} "
        f"({runtime_run.get('html_url', '')}); "
        f"owner source={source_sha}; "
        f"publisher HEAD={publisher_head}; "
        f"published Atlas blob={atlas_blob_sha}; "
        f"schema={atlas_metrics['schema_version']}; "
        f"schema blob={atlas_metrics['schema_blob_sha']}; "
        f"integrity={atlas_metrics['atlas_integrity_sha256']}; "
        f"Session Pack position=5; "
        f"canonical module records={atlas_metrics['module_record_count']}; "
        f"canonical module references={atlas_metrics['module_reference_count']}; "
        f"Atlas status={atlas_metrics['atlas_status']}; "
        f"measured connected GitHub full read="
        f"{RETRIEVAL_BASELINE['full_read_bytes']} bytes/"
        f"{RETRIEVAL_BASELINE['full_read_elapsed_ms']}ms; "
        f"targeted Session Pack read="
        f"{RETRIEVAL_BASELINE['targeted_read_bytes']} bytes/"
        f"{RETRIEVAL_BASELINE['targeted_read_elapsed_ms']}ms; "
        f"targeted lines="
        f"{RETRIEVAL_BASELINE['targeted_start_line']}-"
        f"{RETRIEVAL_BASELINE['targeted_end_line']}; "
        f"size ratio={RETRIEVAL_BASELINE['full_to_targeted_ratio']}x; "
        "targeted object equals full-read Session Pack; "
        "old schema versions are invalidated and rebuilt from canonical source; "
        "hidden platform token budget and fresh-chat acceptance remain UNKNOWN."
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
        "ATLAS-001-T03",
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

    check_t03_state(
        completed,
        completed=True,
    )

    require(
        completed.get("session", {}).get("last_handoff")
        == "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt",
        "Control Center handoff path is not repository-relative.",
    )

    # The Control Center owns state and handoff outputs. No evidence file is
    # added to the staging allowlist.
    untracked = set(
        filter(
            None,
            git(
                "ls-files",
                "--others",
                "--exclude-standard",
            ).splitlines()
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
            git("diff", "--name-only").splitlines(),
        )
    )

    require(
        changed_tracked == expected_tracked,
        "Control Center modified files outside state and handoff outputs.",
    )

    staged = sorted(expected_tracked | snapshots)

    git("add", "--", *staged)

    git(
        "-c",
        "core.whitespace=cr-at-eol",
        "diff",
        "--cached",
        "--check",
    )

    staged_paths = set(
        filter(
            None,
            git(
                "diff",
                "--cached",
                "--name-only",
            ).splitlines()
        )
    )

    require(
        staged_paths == set(staged),
        "T03 staged-file allowlist mismatch.",
    )

    remote = git(
        "ls-remote",
        "origin",
        "refs/heads/reos-development",
    ).split()

    require(
        len(remote) == 2 and remote[0] == publisher_head,
        "Branch changed during T03 transition; refusing non-fast-forward push.",
    )

    git(
        "-c",
        "user.name=github-actions[bot]",
        "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit",
        "-m",
        PREFIX + " guarded evidence-backed completion",
        capture=False,
    )

    transition_sha = git("rev-parse", "HEAD")

    git(
        "push",
        "origin",
        "HEAD:refs/heads/reos-development",
        capture=False,
    )

    git(
        "fetch",
        "--no-tags",
        "origin",
        "refs/heads/reos-development",
    )

    readback = git("rev-parse", "FETCH_HEAD")

    require(
        readback == transition_sha,
        "GitHub branch HEAD does not match the T03 transition commit.",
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

    check_t03_state(
        remote_state,
        completed=True,
    )

    require(
        remote_state.get("integrity", {}).get("sha256")
        == control_center.calculate_hash(remote_state)
        and control_center.is_phase_coherent(remote_state),
        "Remote canonical state integrity or phase coherence failed.",
    )

    print(f"ATLAS_T03_SOURCE_COMMIT={source_sha}")
    print(f"ATLAS_T03_ATLAS_RUN={atlas_run['id']}")
    print(f"ATLAS_T03_BACKEND_RUN={runtime_run['id']}")
    print(f"ATLAS_T03_PUBLISHED_ATLAS_BLOB={atlas_blob_sha}")
    print(f"ATLAS_T03_TRANSITION_COMMIT={transition_sha}")
    print(f"ATLAS_T03_REMOTE_READBACK=PASS {readback}")
    print("ATLAS_T03_CONTROL_CENTER_TRANSITION=PASS T03=DONE T04=CURRENT")
    print("ATLAS_T03_GATE_CRITERIA=UNCHANGED_PENDING")


if __name__ == "__main__":
    main()
