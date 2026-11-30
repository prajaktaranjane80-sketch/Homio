"""Static workflow inventory and exact-run evidence adapter."""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

WORKFLOW_PREFIX = ".github/workflows/"
MAX_WORKFLOW_BYTES = 2_000_000
MAX_WORKFLOWS = 2_000
JOB_RE = re.compile(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$")
NAME_RE = re.compile(r"^\s*name:\s*(.*?)\s*(?:#.*)?$")
RUN_ID_RE = re.compile(r"^[1-9][0-9]*$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _read_blob(
    context: AtlasContext,
    path: str,
    expected_sha: str,
) -> bytes:
    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"Unable to read exact workflow blob: {path}")

    raw = result.stdout
    actual = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()
    if actual != expected_sha:
        raise ValueError(f"Workflow blob SHA mismatch: {path}")
    if len(raw) > MAX_WORKFLOW_BYTES:
        raise ValueError(f"Workflow exceeds byte limit: {path}")

    return raw


def _parse_workflow(path: str, raw: bytes, blob_sha: str) -> dict[str, Any]:
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(f"Workflow is not valid UTF-8: {path}") from exc

    name = None
    jobs: list[str] = []
    in_jobs = False
    in_triggers = False
    trigger_names: list[str] = []
    path_filters: list[str] = []
    source_writes = False
    state_writes = False

    for line in content.splitlines():
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            continue

        match = NAME_RE.match(line)
        if match and name is None:
            name = match.group(1).strip().strip("'\"")

        if re.match(r"^on:\s*(?:#.*)?$", line):
            in_triggers = True
            continue

        if in_triggers:
            indent = len(line) - len(line.lstrip())
            if indent == 0 and not line.startswith("on:"):
                in_triggers = False
            elif indent == 2 and stripped.endswith(":"):
                trigger_names.append(stripped[:-1])

        if re.match(r"^jobs:\s*(?:#.*)?$", line):
            in_jobs = True
            continue

        if in_jobs:
            if line and not line[0].isspace() and not line.startswith("#"):
                in_jobs = False
            else:
                job_match = JOB_RE.match(line)
                if job_match:
                    jobs.append(job_match.group(1))

        if stripped.startswith("- ") and any(
            token in stripped.casefold()
            for token in ("paths:", "paths-ignore:")
        ):
            path_filters.append(stripped[2:].strip())

        lowered = stripped.casefold()
        if "git push" in lowered or "git push " in lowered:
            source_writes = True
        if "state.json" in lowered and any(
            token in lowered for token in ("write", "update", "commit", "push")
        ):
            state_writes = True

    return {
        "path": path,
        "blob_sha": blob_sha,
        "workflow_name": name,
        "trigger_sections": sorted(set(trigger_names)),
        "job_names": sorted(set(jobs)),
        "source_branch_write_hint": source_writes,
        "state_write_hint": state_writes,
        "parser": "BOUNDED_STATIC_TEXT_HINTS_NOT_ACTIONS_RUNTIME_SEMANTICS",
        "runtime_execution_claim": False,
    }


def _validate_run_observations(
    context: AtlasContext,
    observations: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    validated: list[dict[str, Any]] = []
    errors: list[str] = []

    for index, item in enumerate(observations):
        run_id = str(item.get("run_id", ""))
        attempt = item.get("run_attempt")
        head_sha = str(item.get("head_sha", ""))
        workflow_path = item.get("workflow_path")

        valid = (
            RUN_ID_RE.fullmatch(run_id) is not None
            and isinstance(attempt, int)
            and attempt >= 1
            and SHA_RE.fullmatch(head_sha) is not None
            and head_sha in {
                context.branch_tip_sha,
                context.source_commit_sha,
            }
        )

        if workflow_path is not None:
            try:
                workflow_path = normalize_repo_path(str(workflow_path))
            except ValueError:
                valid = False

        if not valid:
            errors.append(
                f"Run observation {index} lacks exact run/attempt/head identity."
            )
            continue

        validated.append({
            "run_id": int(run_id),
            "run_attempt": attempt,
            "head_sha": head_sha,
            "workflow_path": workflow_path,
            "workflow_name": item.get("workflow_name"),
            "event": item.get("event"),
            "conclusion": item.get("conclusion"),
            "completed_at": item.get("completed_at"),
            "evidence_status": (
                "IDENTITY_VALIDATED_CONCLUSION_REPORTED_NOT_REEXECUTED"
            ),
        })

    validated.sort(key=lambda item: (
        item["run_id"],
        item["run_attempt"],
    ))
    return validated, errors


def build_ci_intelligence(
    context: AtlasContext,
    *,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> ModuleResult:
    """Index tracked CI workflow files and validate supplied exact run identities."""
    entries: dict[str, Mapping[str, Any]] = {}
    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in entries:
            raise ValueError(f"Duplicate tracked path: {path}")
        entries[path] = item

    workflow_paths = [
        path for path, item in entries.items()
        if path.startswith(WORKFLOW_PREFIX)
        and PurePosixPath(path).suffix.casefold() in {".yml", ".yaml"}
        and str(item.get("mode", "")) in {"100644", "100755"}
    ]

    workflows: list[dict[str, Any]] = []
    sources: list[SourceReference] = []

    for path in sorted(workflow_paths, key=str.casefold)[:MAX_WORKFLOWS]:
        entry = entries[path]
        blob_sha = str(entry.get("object_sha", ""))
        raw = _read_blob(context, path, blob_sha)

        workflows.append(_parse_workflow(path, raw, blob_sha))
        sources.append(SourceReference(
            path=path,
            blob_sha=blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="GIT_TRACKED_GITHUB_ACTIONS_WORKFLOW_SOURCE",
        ))

    runs, run_errors = _validate_run_observations(
        context,
        run_observations,
    )

    writer_paths = [
        item["path"] for item in workflows
        if item["source_branch_write_hint"]
    ]
    state_writer_hints = [
        item["path"] for item in workflows
        if item["state_write_hint"]
    ]

    status = ModuleStatus.CURRENT
    findings = [
        "Workflow source inventory is exact Git-blob-bound.",
        "Job names and trigger sections are static hints, not proof of runtime execution.",
    ]

    if len(workflow_paths) > MAX_WORKFLOWS or run_errors:
        status = ModuleStatus.PARTIAL
        findings.append(
            "Workflow inventory is bounded or one or more supplied run identities were rejected."
        )

    if not run_observations:
        status = ModuleStatus.PARTIAL
        findings.append(
            "No exact Actions run/attempt observations were supplied; current run success is UNKNOWN."
        )

    records = ({
        "workflow_inventory": {
            "workflow_count": len(workflows),
            "truncated": len(workflow_paths) > MAX_WORKFLOWS,
            "workflows": workflows,
        },
        "publisher_and_state_writer_hints": {
            "source_branch_write_workflow_paths": writer_paths,
            "state_write_workflow_paths": state_writer_hints,
            "writer_completeness": (
                "UNKNOWN_STATIC_SCAN_DOES_NOT_PROVE_ALL_EXTERNAL_WRITERS"
            ),
        },
        "run_evidence": {
            "status": (
                "IDENTITY_VALIDATED"
                if runs and not run_errors
                else "PARTIAL_OR_UNKNOWN"
            ),
            "observations": runs,
            "validation_errors": run_errors,
            "run_identity_key": (
                "REPOSITORY + WORKFLOW_ID + RUN_ID + RUN_ATTEMPT + HEAD_SHA"
            ),
            "success_claims_verified_by_this_adapter": False,
        },
    },)

    return make_module_result(
        "ci_intelligence",
        status,
        records=records,
        findings=tuple(findings),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "workflow_count": len(workflows),
            "run_observation_count": len(run_observations),
        },
        errors=tuple(run_errors),
        metrics={
            "workflow_count": len(workflows),
            "publisher_workflow_hint_count": len(writer_paths),
            "state_writer_hint_count": len(state_writer_hints),
            "validated_run_observation_count": len(runs),
        },
    )


__all__ = ["build_ci_intelligence"]
