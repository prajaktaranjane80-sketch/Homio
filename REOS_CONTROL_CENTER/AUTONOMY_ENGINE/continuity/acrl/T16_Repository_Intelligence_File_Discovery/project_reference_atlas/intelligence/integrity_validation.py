"""Final Atlas schema, fingerprint, provenance and security validation."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any, Mapping

from .contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
    AtlasContext,
    AtlasValidationError,
    ModuleResult,
    ModuleStatus,
    canonical_json,
    make_module_result,
    normalize_repo_path,
)

_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_ATLAS_BYTES = 100_000_000
MAX_INVENTORY_ENTRIES = 250_000
MAX_MODULE_RESULTS = 64
FORBIDDEN_VERIFIED_STATES = {
    "UNKNOWN",
    "UNAVAILABLE",
    "PARTIAL",
    "STALE",
    "FAILED",
    "NOT_APPLICABLE",
}


def atlas_fingerprint(payload: Mapping[str, Any]) -> str:
    """Fingerprint an Atlas document excluding its own integrity section."""
    material = dict(payload)
    material.pop("integrity", None)
    return hashlib.sha256(
        canonical_json(material).encode("utf-8")
    ).hexdigest()


def _validate_source_baseline(
    baseline: Any,
    context: AtlasContext,
) -> list[str]:
    failures: list[str] = []

    if not isinstance(baseline, dict):
        return ["source_baseline must be an object"]

    expected = {
        "repository": REPOSITORY_FULL_NAME,
        "source_branch": "reos-development",
        "source_commit_sha": context.source_commit_sha,
        "source_tree_sha": context.source_tree_sha,
        "state_json_blob_sha": context.state_blob_sha,
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
    }

    for key, value in expected.items():
        if baseline.get(key) != value:
            failures.append(f"source_baseline.{key} does not match AtlasContext")

    for key in (
        "source_commit_sha",
        "source_tree_sha",
        "state_json_blob_sha",
        "entrypoint_blob_sha",
    ):
        value = baseline.get(key)
        if not isinstance(value, str) or not _SHA1_RE.fullmatch(value):
            failures.append(f"source_baseline.{key} is not a Git SHA")

    return failures


def _validate_inventory(
    inventory: Any,
    context: AtlasContext,
) -> tuple[list[str], int]:
    failures: list[str] = []

    if not isinstance(inventory, dict):
        return ["inventory must be an object"], 0

    entries = inventory.get("entries")
    if not isinstance(entries, list):
        return ["inventory.entries must be a list"], 0

    if len(entries) > MAX_INVENTORY_ENTRIES:
        failures.append("inventory entry count exceeds configured maximum")

    seen: set[str] = set()
    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            failures.append(f"inventory.entries[{index}] must be an object")
            continue

        path = item.get("path")
        try:
            normalized = normalize_repo_path(str(path or ""))
        except ValueError:
            failures.append(f"inventory.entries[{index}] has an unsafe path")
            continue

        if normalized in seen:
            failures.append(f"duplicate inventory path: {normalized}")
        seen.add(normalized)

        if item.get("is_symlink") and item.get("is_submodule"):
            failures.append(
                f"inventory path cannot be both symlink and submodule: {normalized}"
            )

        object_sha = item.get("object_sha")
        if (
            not isinstance(object_sha, str)
            or not _SHA1_RE.fullmatch(object_sha)
        ):
            failures.append(f"inventory path has invalid object SHA: {normalized}")

        required = (
            "mode",
            "object_type",
            "category",
            "source_kind",
            "authority_classification",
            "risk_classification",
            "classification_evidence",
            "owner",
            "domains",
        )
        for field in required:
            if field not in item:
                failures.append(
                    f"inventory path {normalized} is missing {field}"
                )

        if not isinstance(item.get("owner"), dict):
            failures.append(f"inventory path {normalized} owner must be an object")

        if not isinstance(item.get("domains"), list):
            failures.append(f"inventory path {normalized} domains must be a list")

    if len(entries) != len(context.tracked_entries):
        failures.append(
            "public inventory count does not equal the exact Git-tracked source count"
        )

    return failures, len(entries)


def _scan_verification_claims(value: Any, path: str = "$") -> list[str]:
    failures: list[str] = []

    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key).casefold()
            child_text = child.casefold() if isinstance(child, str) else None

            if (
                key_text in {"status", "verification_status", "traceability_status"}
                and child_text == "verified"
            ):
                parent_status = value.get("status")
                if isinstance(parent_status, str) and (
                    parent_status.upper() in FORBIDDEN_VERIFIED_STATES
                ):
                    failures.append(
                        f"{path}.{key} claims VERIFIED under non-current status"
                    )

                evidence_status = value.get("evidence_status")
                if isinstance(evidence_status, str) and (
                    evidence_status.upper() in FORBIDDEN_VERIFIED_STATES
                ):
                    failures.append(
                        f"{path}.{key} claims VERIFIED with unresolved evidence"
                    )

            failures.extend(
                _scan_verification_claims(child, f"{path}.{key}")
            )

    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            failures.extend(
                _scan_verification_claims(child, f"{path}[{index}]")
            )

    return failures


def validate_atlas_payload(
    payload: Mapping[str, Any],
    context: AtlasContext,
) -> dict[str, Any]:
    """Validate all required source identity, inventory and integrity boundaries."""
    failures: list[str] = []

    if payload.get("atlas_schema_version") != ATLAS_SCHEMA_VERSION:
        failures.append("atlas_schema_version does not match target schema")

    if payload.get("repository") != REPOSITORY_FULL_NAME:
        failures.append("repository identity is not canonical")

    if payload.get("authority_model", {}).get("execution_authority") is not False:
        failures.append("Atlas must not claim execution authority")

    if payload.get("authority_model", {}).get("task_state_authority") is not False:
        failures.append("Atlas must not claim task-state authority")

    failures.extend(
        _validate_source_baseline(
            payload.get("source_baseline"),
            context,
        )
    )

    inventory_failures, inventory_count = _validate_inventory(
        payload.get("inventory"),
        context,
    )
    failures.extend(inventory_failures)

    modules = payload.get("modules")
    if not isinstance(modules, list):
        failures.append("modules must be a list")
    elif len(modules) > MAX_MODULE_RESULTS:
        failures.append("module result count exceeds configured maximum")
    else:
        seen_modules: set[str] = set()
        for index, item in enumerate(modules):
            if not isinstance(item, dict):
                failures.append(f"modules[{index}] must be an object")
                continue
            name = item.get("module")
            if not isinstance(name, str) or not name:
                failures.append(f"modules[{index}] has no module name")
                continue
            if name in seen_modules:
                failures.append(f"duplicate module result: {name}")
            seen_modules.add(name)

            if item.get("status") not in {
                "CURRENT", "PARTIAL", "UNKNOWN", "UNAVAILABLE",
                "BLOCKED", "FAILED", "NOT_APPLICABLE",
            }:
                failures.append(
                    f"modules[{index}] contains an unsupported status"
                )

    failures.extend(_scan_verification_claims(payload))

    canonical = canonical_json(payload).encode("utf-8")
    if len(canonical) > MAX_ATLAS_BYTES:
        failures.append("Atlas output exceeds configured maximum byte size")

    return {
        "status": "INVALID" if failures else "VALID",
        "errors": failures,
        "inventory_entry_count": inventory_count,
        "atlas_bytes": len(canonical),
        "fingerprint_sha256": atlas_fingerprint(payload),
    }


def build_integrity_validation(
    context: AtlasContext,
    payload: Mapping[str, Any],
) -> ModuleResult:
    validation = validate_atlas_payload(payload, context)
    status = (
        ModuleStatus.FAILED
        if validation["status"] == "INVALID"
        else ModuleStatus.CURRENT
    )

    return make_module_result(
        "integrity_validation",
        status,
        records=(validation,),
        findings=(
            "The Atlas is source-SHA-bound and cannot authorize project execution.",
            "UNKNOWN, PARTIAL, STALE, FAILED and UNAVAILABLE evidence is not promoted to VERIFIED.",
        ),
        sources=(),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "payload_fingerprint": validation["fingerprint_sha256"],
        },
        errors=tuple(validation["errors"]),
        metrics={
            "inventory_entry_count": validation["inventory_entry_count"],
            "atlas_bytes": validation["atlas_bytes"],
            "validation_error_count": len(validation["errors"]),
        },
    )


__all__ = [
    "atlas_fingerprint",
    "build_integrity_validation",
    "validate_atlas_payload",
]
