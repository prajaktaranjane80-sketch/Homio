
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

from ..contracts import AtlasContext
from .models import StateContext
from .owner_loader import load_owners


STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"


class StateContextError(RuntimeError):
    pass


def _git_text(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        timeout=60,
    )

    if result.returncode != 0:
        raise StateContextError(
            f"Read-only Git operation failed: {args[0]}"
        )

    return result.stdout.strip()


def _mapping(value: Any, owner: str) -> dict[str, Any]:
    to_dict = getattr(value, "to_dict", None)

    if not callable(to_dict):
        raise StateContextError(
            f"{owner} has no canonical to_dict() method."
        )

    result = to_dict()

    if not isinstance(result, Mapping):
        raise StateContextError(
            f"{owner}.to_dict() did not return an object."
        )

    return dict(result)


def _verify_state_bytes(
    root: Path,
    state_path: Path,
    expected_blob_sha: str,
    branch_tip_sha: str,
) -> tuple[dict[str, Any], str]:
    if not state_path.is_file():
        raise StateContextError(
            "Canonical data/state.json is unavailable."
        )

    raw = state_path.read_bytes()

    try:
        state = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StateContextError(
            "Canonical data/state.json is invalid."
        ) from exc

    if not isinstance(state, dict):
        raise StateContextError(
            "Canonical state.json root must be an object."
        )

    actual_blob_sha = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual_blob_sha != expected_blob_sha:
        raise StateContextError(
            "Working state.json bytes do not match the Atlas Git blob."
        )

    tree_blob_sha = _git_text(
        root,
        "rev-parse",
        f"{branch_tip_sha}:{STATE_PATH}",
    )

    if tree_blob_sha != expected_blob_sha:
        raise StateContextError(
            "Branch-tip state.json blob conflicts with Atlas source identity."
        )

    return state, hashlib.sha256(raw).hexdigest()


def build_state_context(
    context: AtlasContext,
) -> StateContext:
    context.validate()

    root = Path(context.repository_root).resolve()
    control_center = root / "REOS_CONTROL_CENTER"
    state_path = control_center / "data" / "state.json"

    owners = load_owners(root)

    state, raw_state_sha256 = _verify_state_bytes(
        root,
        state_path,
        context.state_blob_sha,
        context.branch_tip_sha,
    )

    dna = owners.t01.read_project_dna(control_center)

    if dna.canonical_source != "data/state.json":
        raise StateContextError(
            "T01 did not confirm canonical state authority."
        )

    architecture = owners.t02.read_architecture_lock(
        control_center
    )

    if not architecture.is_locked():
        raise StateContextError(
            "T02 architecture is not explicitly frozen."
        )

    execution = owners.t03.ExecutionStateReconstructor(
        control_center
    ).reconstruct()

    if execution.source_state_sha256 != raw_state_sha256:
        raise StateContextError(
            "T03 state fingerprint differs from the independently read state."
        )

    gate = owners.t04.GateSubtaskContinuityReader(
        control_center
    ).reconstruct()

    if gate.source_state_sha256 != raw_state_sha256:
        raise StateContextError(
            "T04 gate projection is not bound to current state bytes."
        )

    if not gate.can_resume():
        raise StateContextError(
            "T04 has blocked authoritative gate/subtask continuation."
        )

    dependency_map = owners.t05.build_dependency_authority_map()

    checkpoint_state = {
        "phase": execution.phase,
        "current_gate": execution.gate_id,
        "current_subtask": execution.current_subtask,
        "status": execution.current_subtask_status,
    }

    meta = state.get("meta")
    created_at = (
        meta.get("updated_at")
        if isinstance(meta, Mapping)
        else None
    )

    if not isinstance(created_at, str) or not created_at.strip():
        raise StateContextError(
            "Canonical state meta.updated_at is unavailable."
        )

    checkpoint_id = (
        "ATLAS-T02-"
        + context.source_snapshot_fingerprint[:24]
    )

    checkpoint = owners.t06.CheckpointEngine.build_checkpoint(
        checkpoint_state,
        checkpoint_id=checkpoint_id,
        created_at=created_at,
    )

    if not checkpoint.verify_integrity():
        raise StateContextError(
            "T06 checkpoint integrity verification failed."
        )

    state_identity = owners.t03_identity.build_state_identity(
        state,
        source_sha256=dna.source_state_sha256,
    )

    # T09's actual immutable contract requires these exact six keys.
    integrity_components = {
        "project_identity": _mapping(dna, "T01 ProjectDNA"),
        "architecture": _mapping(architecture, "T02 ArchitectureLock"),
        "execution": _mapping(execution, "T03 ExecutionStateSnapshot"),
        "gate_continuity": _mapping(gate, "T04 GateSubtaskContinuity"),
        "dependency_authority": _mapping(
            dependency_map,
            "T05 DependencyAuthorityMap",
        ),
        "checkpoint": _mapping(checkpoint, "T06 ExecutionCheckpoint"),
    }

    integrity_snapshot = owners.t09.StateIntegrityEngine.build(
        integrity_components
    )

    integrity_report = owners.t09.StateIntegrityEngine.verify_or_raise(
        integrity_snapshot,
        integrity_components,
    )

    if not integrity_report.verified:
        raise StateContextError(
            "T09 did not verify all authoritative state components."
        )

    git_snapshot = owners.t21.GitReader(root).snapshot()

    if git_snapshot.branch != context.branch:
        raise StateContextError(
            "T21 branch differs from the Atlas branch."
        )

    if git_snapshot.head_sha != context.branch_tip_sha:
        raise StateContextError(
            "T21 HEAD differs from the Atlas branch-tip SHA."
        )

    if not git_snapshot.working_tree_clean:
        raise StateContextError(
            "T21 reports a dirty or unverified working tree."
        )

    architecture_payload = _mapping(
        architecture,
        "T02 ArchitectureLock",
    )
    architecture_payload["status"] = (
        architecture.architecture_status
    )

    execution_payload = {
        "current_gate": execution.gate_id,
        "current_task": gate.current_task,
        "current_subtask": execution.current_subtask,
        "current_subtask_status": execution.current_subtask_status,
        "t03_projection": _mapping(
            execution,
            "T03 ExecutionStateSnapshot",
        ),
    }

    gate_payload = {
        "current_gate": gate.gate_id,
        "current_task": gate.current_task,
        "current_subtask": gate.current_subtask,
        "current_subtask_status": gate.current_subtask_status,
        "first_valid_work_unit": (
            gate.first_incomplete_authoritative_unit
        ),
        "t04_projection": _mapping(
            gate,
            "T04 GateSubtaskContinuity",
        ),
    }

    bootstrap_engine = owners.t07.NewChatBootstrapEngine(
        project_dna=dna,
        architecture_lock=architecture_payload,
        execution_state=execution_payload,
        gate_continuity=gate_payload,
        dependency_map=dependency_map,
        checkpoint_engine=owners.t06.CheckpointEngine(),
    )

    bootstrap = bootstrap_engine.build(
        bootstrap_id=(
            "ATLAS-BOOTSTRAP-"
            + context.source_snapshot_fingerprint[:24]
        ),
        checkpoint=checkpoint,
    )

    if not bootstrap.verify_integrity():
        raise StateContextError(
            "T07 bootstrap integrity verification failed."
        )

    owners.t07.NewChatBootstrapEngine.validate_for_resume(
        bootstrap
    )

    # Confirm that no state bytes changed while independent readers ran.
    _, final_state_sha256 = _verify_state_bytes(
        root,
        state_path,
        context.state_blob_sha,
        context.branch_tip_sha,
    )

    if final_state_sha256 != raw_state_sha256:
        raise StateContextError(
            "Canonical state changed during owner reconstruction."
        )

    return StateContext(
        owners=owners,
        state=state,
        state_blob_sha=context.state_blob_sha,
        dna=dna,
        architecture=architecture,
        execution=execution,
        gate=gate,
        dependency_map=dependency_map,
        checkpoint=checkpoint,
        state_identity=state_identity,
        integrity_snapshot=integrity_snapshot,
        integrity_report=integrity_report,
        git_snapshot=git_snapshot,
        bootstrap=bootstrap,
    )
