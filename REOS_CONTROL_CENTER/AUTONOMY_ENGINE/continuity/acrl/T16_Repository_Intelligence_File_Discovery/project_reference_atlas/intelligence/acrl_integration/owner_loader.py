from __future__ import annotations

import importlib
import sys
from pathlib import Path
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
    "t19_validation": (
        "T19_Intelligent_Test_Selection_Failure_Diagnosis.t19_validation"
    ),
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
    "t03_identity": "T03_State_Reconstruction/state_identity.py",
    "t04": "T04_Gate_Subtask_Continuity/gate_subtask_continuity.py",
    "t05": "T05_Dependency_Authority_Map/dependency_authority_map.py",
    "t06": "T06_Checkpoint_Engine/checkpoint_engine.py",
    "t07": "T07_New_Chat_Bootstrap/new_chat_bootstrap.py",
    "t09": "T09_State_Fingerprint/state_integrity.py",
    "t12": "T12_Resume_Safety_Validation/resume_safety_validation.py",
    "t14": "T14_Repository_Intelligence_Context/audit_resume_manifest.py",
    "t17": "T17_Change_Impact_Dependency_Analysis/change_impact_analysis.py",
    "t19": "T19_Intelligent_Test_Selection_Failure_Diagnosis/selection_engine.py",
    "t19_validation": (
        "T19_Intelligent_Test_Selection_Failure_Diagnosis/t19_validation.py"
    ),
    "t21": "T21_Git_Repository_Read_Write_Coordination/git_read.py",
    "t23_models": "T23_Reference_Evidence_Resolution_Engine/evidence_models.py",
    "t23_registry": "T23_Reference_Evidence_Resolution_Engine/evidence_registry.py",
    "t23_store": "T23_Reference_Evidence_Resolution_Engine/resolution_store.py",
    "t23_coordinator": "T23_Reference_Evidence_Resolution_Engine/resolution_coordinator.py",
    "t24_models": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_models.py",
    "t24_coordinator": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_coordinator.py",
    "t24_store": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_store.py",
}


# These are provenance dependencies between existing owners, not new owners.
# When a module reports a T17/T19 or T24 result, its source list also records
# the exact contract/helper files used by that same existing owner flow.
OWNER_SOURCE_DEPENDENCIES = {
    "t17": ("t19", "t19_validation"),
    "t19": ("t19_validation",),
    "t24_models": ("t24_store",),
    "t24_coordinator": ("t24_store",),
}


class LazyOwnerModules:
    """Load and memoize existing ACRL owner modules on first attribute use."""

    __slots__ = ("_loaded", "_errors")

    def __init__(self) -> None:
        object.__setattr__(self, "_loaded", {})
        object.__setattr__(self, "_errors", {})

    def __getattr__(self, name: str) -> Any:
        if name not in OWNER_MODULES:
            raise AttributeError(
                f"Unknown canonical ACRL owner module: {name}"
            )

        loaded = object.__getattribute__(self, "_loaded")
        errors = object.__getattribute__(self, "_errors")

        if name in loaded:
            return loaded[name]

        if name in errors:
            raise errors[name]

        try:
            module = importlib.import_module(
                ACRL_PACKAGE + OWNER_MODULES[name]
            )
        except Exception as exc:
            errors[name] = exc
            raise

        loaded[name] = module
        return module

    def __dir__(self) -> list[str]:
        return sorted(
            set(OWNER_MODULES)
            | set(object.__dir__(self))
        )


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


def load_owners(repository_root: Path | str) -> LazyOwnerModules:
    """Prepare the canonical import roots without eager-importing every owner."""

    prepare_import_paths(repository_root)
    return LazyOwnerModules()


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


def _expanded_owner_keys(
    owner_keys: tuple[str, ...],
) -> tuple[str, ...]:
    ordered: list[str] = []
    pending = list(owner_keys)
    seen: set[str] = set()

    while pending:
        key = pending.pop(0)

        if key in seen:
            continue

        seen.add(key)

        if key in OWNER_SOURCE_PATHS:
            ordered.append(key)

        pending.extend(
            OWNER_SOURCE_DEPENDENCIES.get(key, ())
        )

    return tuple(ordered)


def source_references(
    context: AtlasContext,
    owner_keys: tuple[str, ...],
) -> tuple[SourceReference, ...]:
    entries = tracked_entry_map(context)
    references: list[SourceReference] = []

    for key in _expanded_owner_keys(owner_keys):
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

        if (
            len(blob_sha) != 40
            or any(
                character not in "0123456789abcdef"
                for character in blob_sha
            )
        ):
            continue

        reference = SourceReference(
            path=path,
            blob_sha=blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority=f"EXISTING_ACRL_{key.upper()}_OWNER",
        )
        reference.validate()
        references.append(reference)

    # A dependency can be requested by two owners. Keep one exact
    # path/commit identity and preserve deterministic order.
    unique: dict[tuple[str, str, str], SourceReference] = {}

    for reference in references:
        identity = (
            reference.path,
            reference.blob_sha,
            reference.source_commit_sha,
        )
        unique.setdefault(identity, reference)

    return tuple(unique.values())


__all__ = [
    "ACRL_PACKAGE",
    "ACRL_ROOT",
    "LazyOwnerModules",
    "OWNER_MODULES",
    "OWNER_SOURCE_DEPENDENCIES",
    "OWNER_SOURCE_PATHS",
    "load_owners",
    "prepare_import_paths",
    "source_references",
    "tracked_entry_map",
]from __future__ import annotations

import importlib
import sys
from pathlib import Path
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
    "t19_validation": (
        "T19_Intelligent_Test_Selection_Failure_Diagnosis.t19_validation"
    ),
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
    "t03_identity": "T03_State_Reconstruction/state_identity.py",
    "t04": "T04_Gate_Subtask_Continuity/gate_subtask_continuity.py",
    "t05": "T05_Dependency_Authority_Map/dependency_authority_map.py",
    "t06": "T06_Checkpoint_Engine/checkpoint_engine.py",
    "t07": "T07_New_Chat_Bootstrap/new_chat_bootstrap.py",
    "t09": "T09_State_Fingerprint/state_integrity.py",
    "t12": "T12_Resume_Safety_Validation/resume_safety_validation.py",
    "t14": "T14_Repository_Intelligence_Context/audit_resume_manifest.py",
    "t17": "T17_Change_Impact_Dependency_Analysis/change_impact_analysis.py",
    "t19": "T19_Intelligent_Test_Selection_Failure_Diagnosis/selection_engine.py",
    "t19_validation": (
        "T19_Intelligent_Test_Selection_Failure_Diagnosis/t19_validation.py"
    ),
    "t21": "T21_Git_Repository_Read_Write_Coordination/git_read.py",
    "t23_models": "T23_Reference_Evidence_Resolution_Engine/evidence_models.py",
    "t23_registry": "T23_Reference_Evidence_Resolution_Engine/evidence_registry.py",
    "t23_store": "T23_Reference_Evidence_Resolution_Engine/resolution_store.py",
    "t23_coordinator": "T23_Reference_Evidence_Resolution_Engine/resolution_coordinator.py",
    "t24_models": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_models.py",
    "t24_coordinator": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_coordinator.py",
    "t24_store": "T24_Cross_Chat_Continuity_Recovery_Engine/continuity_store.py",
}


# These are provenance dependencies between existing owners, not new owners.
# When a module reports a T17/T19 or T24 result, its source list also records
# the exact contract/helper files used by that same existing owner flow.
OWNER_SOURCE_DEPENDENCIES = {
    "t17": ("t19", "t19_validation"),
    "t19": ("t19_validation",),
    "t24_models": ("t24_store",),
    "t24_coordinator": ("t24_store",),
}


class LazyOwnerModules:
    """Load and memoize existing ACRL owner modules on first attribute use."""

    __slots__ = ("_loaded", "_errors")

    def __init__(self) -> None:
        object.__setattr__(self, "_loaded", {})
        object.__setattr__(self, "_errors", {})

    def __getattr__(self, name: str) -> Any:
        if name not in OWNER_MODULES:
            raise AttributeError(
                f"Unknown canonical ACRL owner module: {name}"
            )

        loaded = object.__getattribute__(self, "_loaded")
        errors = object.__getattribute__(self, "_errors")

        if name in loaded:
            return loaded[name]

        if name in errors:
            raise errors[name]

        try:
            module = importlib.import_module(
                ACRL_PACKAGE + OWNER_MODULES[name]
            )
        except Exception as exc:
            errors[name] = exc
            raise

        loaded[name] = module
        return module

    def __dir__(self) -> list[str]:
        return sorted(
            set(OWNER_MODULES)
            | set(object.__dir__(self))
        )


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


def load_owners(repository_root: Path | str) -> LazyOwnerModules:
    """Prepare the canonical import roots without eager-importing every owner."""

    prepare_import_paths(repository_root)
    return LazyOwnerModules()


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


def _expanded_owner_keys(
    owner_keys: tuple[str, ...],
) -> tuple[str, ...]:
    ordered: list[str] = []
    pending = list(owner_keys)
    seen: set[str] = set()

    while pending:
        key = pending.pop(0)

        if key in seen:
            continue

        seen.add(key)

        if key in OWNER_SOURCE_PATHS:
            ordered.append(key)

        pending.extend(
            OWNER_SOURCE_DEPENDENCIES.get(key, ())
        )

    return tuple(ordered)


def source_references(
    context: AtlasContext,
    owner_keys: tuple[str, ...],
) -> tuple[SourceReference, ...]:
    entries = tracked_entry_map(context)
    references: list[SourceReference] = []

    for key in _expanded_owner_keys(owner_keys):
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

        if (
            len(blob_sha) != 40
            or any(
                character not in "0123456789abcdef"
                for character in blob_sha
            )
        ):
            continue

        reference = SourceReference(
            path=path,
            blob_sha=blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority=f"EXISTING_ACRL_{key.upper()}_OWNER",
        )
        reference.validate()
        references.append(reference)

    # A dependency can be requested by two owners. Keep one exact
    # path/commit identity and preserve deterministic order.
    unique: dict[tuple[str, str, str], SourceReference] = {}

    for reference in references:
        identity = (
            reference.path,
            reference.blob_sha,
            reference.source_commit_sha,
        )
        unique.setdefault(identity, reference)

    return tuple(unique.values())


__all__ = [
    "ACRL_PACKAGE",
    "ACRL_ROOT",
    "LazyOwnerModules",
    "OWNER_MODULES",
    "OWNER_SOURCE_DEPENDENCIES",
    "OWNER_SOURCE_PATHS",
    "load_owners",
    "prepare_import_paths",
    "source_references",
    "tracked_entry_map",
]
