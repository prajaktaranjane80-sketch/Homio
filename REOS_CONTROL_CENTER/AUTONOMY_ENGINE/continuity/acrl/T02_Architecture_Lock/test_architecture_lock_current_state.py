
"""Regression tests for current schema-v3 T02 architecture projection."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from .architecture_authority import ArchitectureAuthorityReader
from .architecture_lock import (
    ArchitectureLockIntegrityError,
    ArchitectureLockReader,
    ArchitectureNotLockedError,
)


def _write_state(
    root: Path,
    *,
    locked: bool = True,
    pending: list[dict] | None = None,
    approved: list[dict] | None = None,
    architecture_before_code: bool = True,
    no_silent_changes: bool = True,
    no_duplicate_logic: bool = True,
) -> Path:
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    state = {
        "meta": {
            "product": "HOMIO / REOS",
            "schema_version": 3,
            "control_center_version": "7.0",
        },
        "constitution": {
            "canonical_source": "data/state.json",
            "architecture_before_code": architecture_before_code,
            "no_silent_architecture_changes": no_silent_changes,
            "no_duplicate_logic": no_duplicate_logic,
        },
        "architecture": {
            "approved": approved
            if approved is not None
            else [
                {
                    "id": "ARCH-001",
                    "name": "Lead Generation Layer",
                    "status": "APPROVED",
                },
                {
                    "id": "ARCH-039",
                    "name": "Master Blueprint v1.0",
                    "status": "APPROVED",
                },
            ],
            "pending": pending if pending is not None else [],
            "locked": locked,
        },
    }
    path = data / "state.json"
    path.write_text(
        json.dumps(state, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    return path


def test_current_v3_state_projects_to_existing_architecture_lock(tmp_path: Path):
    state_path = _write_state(tmp_path)

    lock = ArchitectureLockReader(tmp_path).read()
    authority = ArchitectureAuthorityReader(tmp_path).read()

    assert lock.architecture_id == "ARCH-039"
    assert lock.architecture_version == "1.0"
    assert lock.architecture_status == "FROZEN"
    assert lock.architecture_phase == "MASTER BLUEPRINT"
    assert lock.is_locked() is True
    assert lock.architecture_fingerprint == authority.architecture_fingerprint
    assert lock.source_state_sha256 == hashlib.sha256(
        state_path.read_bytes()
    ).hexdigest()
    assert lock.to_dict()["authority"]["execution_authorized"] is False
    assert lock.to_dict()["authority"]["write_authorized"] is False


def test_unlocked_v3_architecture_remains_blocked(tmp_path: Path):
    _write_state(tmp_path, locked=False)

    with pytest.raises(ArchitectureNotLockedError):
        ArchitectureLockReader(tmp_path).read()


def test_pending_architecture_cannot_be_projected_as_frozen(tmp_path: Path):
    _write_state(
        tmp_path,
        pending=[
            {
                "id": "ARCH-040",
                "name": "Future Architecture",
                "status": "PENDING",
            }
        ],
    )

    with pytest.raises(ArchitectureNotLockedError):
        ArchitectureLockReader(tmp_path).read()


def test_duplicate_architecture_ids_fail_closed(tmp_path: Path):
    _write_state(
        tmp_path,
        approved=[
            {
                "id": "ARCH-039",
                "name": "Master Blueprint v1.0",
                "status": "APPROVED",
            },
            {
                "id": "ARCH-039",
                "name": "Duplicate Identity",
                "status": "APPROVED",
            },
        ],
    )

    with pytest.raises(ArchitectureLockIntegrityError):
        ArchitectureLockReader(tmp_path).read()


def test_missing_or_ambiguous_master_blueprint_fails_closed(tmp_path: Path):
    _write_state(
        tmp_path,
        approved=[
            {
                "id": "ARCH-001",
                "name": "Lead Generation Layer",
                "status": "APPROVED",
            }
        ],
    )

    with pytest.raises(ArchitectureLockIntegrityError):
        ArchitectureLockReader(tmp_path).read()


def test_ambiguous_master_blueprints_fail_closed(tmp_path: Path):
    _write_state(
        tmp_path,
        approved=[
            {
                "id": "ARCH-039",
                "name": "Master Blueprint v1.0",
                "status": "APPROVED",
            },
            {
                "id": "ARCH-040",
                "name": "Master Blueprint v2.0",
                "status": "APPROVED",
            },
        ],
    )

    with pytest.raises(ArchitectureLockIntegrityError):
        ArchitectureLockReader(tmp_path).read()


def test_architecture_protection_policy_is_required(tmp_path: Path):
    _write_state(tmp_path, no_duplicate_logic=False)

    with pytest.raises(ArchitectureNotLockedError):
        ArchitectureLockReader(tmp_path).read()
