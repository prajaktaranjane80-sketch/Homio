
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping

from ..contracts import (
    AtlasContext,
    SourceReference,
    normalize_repo_path,
)


ACRL_PACKAGE = (
    "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
)

ACRL_ROOT = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
)


OWNER_MODULES = {
    "t01": "T01_Project_DNA.project_dna",
    "t02": "T02_Architecture_Lock.architecture_lock",
    "t03": "T03_State_Reconstruction.state_reconstruction",
    "t03_identity": "T03_State_Reconstruction.state_identity",
    "t04": "T04_Gate_Subtask_Continuity.gate_subtask_continuity",
    "t05": "T05_Dependency_Authority_Map.dependency_authority_map",
    "t06": "T06_Checkpoint_Engine.checkpoint_engine",
    "t07": "T07_New_Chat_Bootstrap.new_chat_bootstrap",
    "t09": "T09_State_Fingerprint.state_integrity",
    "t12": "T12_Resume_Safety_Validation.resume_safety_validation",
    "t14": "T14_Repository_Intelligence_Context.audit_resume_manifest",
    "t17": "T17_Change_Impact_Dependency_Analysis.change_impact_analysis",
    "t19": "T19_Intelligent_Test_Selection_Failure_Diagnosis.selection_engine",
    "t19_validation": "T19_Intelligent_Test_Selection_Failure_Diagnosis.t19_validation",
    "t21": "T21_Git_Repository_Read_Write_Coordination.git_read",
    "t23_models": "T23_Reference_Evidence_Resolution_Engine.evidence_models",
    "t23_registry": "T23_Reference_Evidence_Resolution_Engine.evidence_registry",
    "t23_store": "T23_Reference_Evidence_Resolution_Engine.resolution_store",
    "t23_coordinator": "T23_Reference_Evidence_Resolution_Engine.resolution_coordinator",
    "t24_models": "T24_Cross_Chat_Continuity_Recovery_Engine.continuity_models",
    "t24_coordinator": "T24_Cross_Chat_Continuity_Recovery_Engine.continuity_coordinator",
    "t24_store": "T24_Cross_Chat_Continuity_Recovery_Engine.continuity_store",
}


OWNER_SOURCE_PATHS = {
    "t01": "T01_Project_DNA/project_dna.py",
    "t02": "T02_Architecture_Lock/architecture_lock.py",
    "t03": "T03_State_Reconstruction/state_reconstruction.py",
    "t04": "T04_Gate_Subtask_Continuity/gate_subtask_continuity.py",
    "t05": "T05_Dependency_Authority_Map/dependency_authority_map.py",
    "t06": "T06_Checkpoint_Engine/checkpoint_engine.py",
    "t07": "T07_New_Chat_Bootstrap/new_chat_bootstrap.py",
    "t09": "T09_State_Fingerprint/state_integrity.py",
    "t12": "T12_Resume_Safety_Validation/resume_safety_validation.py",
    "t14": "T14_Repository_Intelligence_Context/audit_resume_manifest.py",
    "t17": "T17_Change_Impact_Dependency_Analysis/change_impact_analysis.py",
    "t19": "T19_Intelligent_Test_Selection_Failure_Diagnosis/selection_engine.py",
    "t21": "T21_Git_Repository_Read_Write_Coordination/git_read.py",
    "t23_models": "T23_Reference_Evidence_Resolution_Engine/evidence_models.py",
    "t23_registry": "T23_Reference_Evidence_Resolution_Engine/evidence_registry.py",
    "t23_store": "T23_Reference_Evidence_Resolution_Engine/resolution_store.py",
    "t23_coordinator": "T23_Reference_Evidence_Resolution_Engine/resolution_coordinator.py",
    "t24_models": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_models.py",
    "t24_coordinator": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_coordinator.py",
    "t24_store": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_store.py",
}


def prepare_import_paths(repository_root: Path | str) -> Path:
    root = Path(repository_root).resolve()
    control_center = root / "REOS_CONTROL_CENTER"

    if not root.is_dir() or not control_center.is_dir():
        raise FileNotFoundError(
            "Canonical HOMIO repository or Control Center is unavailable."
        )

    # Both package roots are necessary:
    # REOS_CONTROL_CENTER.* and AUTONOMY_ENGINE.* imports coexist.
    for value in (str(control_center), str(root)):
        if value not in sys.path:
            sys.path.insert(0, value)

    return root


def load_owners(repository_root: Path | str) -> SimpleNamespace:
    prepare_import_paths(repository_root)

    loaded = {}

    for name, relative_module in OWNER_MODULES.items():
        loaded[name] = importlib.import_module(
            ACRL_PACKAGE + relative_module
        )

    return SimpleNamespace(**loaded)


def tracked_entry_map(
    context: AtlasContext,
) -> dict[str, Mapping[str, Any]]:
    entries: dict[str, Mapping[str, Any]] = {}

    for item in context.tracked_entries:
        path = normalize_repo_path(
            str(item.get("path", ""))
        )

        if path in entries:
            raise ValueError(
                f"Duplicate Git inventory path: {path}"
            )

        entries[path] = item

    return entries


def source_references(
    context: AtlasContext,
    owner_keys: tuple[str, ...],
) -> tuple[SourceReference, ...]:
    entries = tracked_entry_map(context)
    references: list[SourceReference] = []

    for key in owner_keys:
        relative = OWNER_SOURCE_PATHS.get(key)

        if relative is None:
            continue

        path = normalize_repo_path(
            ACRL_ROOT + relative
        )
        entry = entries.get(path)

        if entry is None:
            continue

        if (
            entry.get("mode") not in {"100644", "100755"}
            or entry.get("object_type") != "blob"
        ):
            continue

        blob_sha = str(entry.get("object_sha", ""))

        if len(blob_sha) != 40:
            continue

        reference = SourceReference(
            path=path,
            blob_sha=blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority=f"EXISTING_ACRL_{key.upper()}_OWNER",
        )
        reference.validate()
        references.append(reference)

    return tuple(references)
