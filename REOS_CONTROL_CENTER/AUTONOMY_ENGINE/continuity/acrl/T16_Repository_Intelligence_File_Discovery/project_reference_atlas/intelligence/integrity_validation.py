"""Final Atlas schema, fingerprint, provenance and security validation."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import PurePosixPath
from typing import Any, Mapping

from .contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    canonical_json,
    make_module_result,
    normalize_repo_path,
)

SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"

_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_ATLAS_BYTES = 100_000_000
MAX_SCHEMA_BYTES = 5_000_000
MAX_INVENTORY_ENTRIES = 250_000
MAX_MODULE_RESULTS = 64
NON_VERIFIED_STATES = {
    "UNKNOWN",
    "UNAVAILABLE",
    "PARTIAL",
    "STALE",
    "FAILED",
    "NOT_APPLICABLE",
    "BLOCKED",
    "INVALID",
}


def atlas_fingerprint(payload: Mapping[str, Any]) -> str:
    """Return a stable fingerprint excluding self-referential fields."""
    material = dict(payload)
    material.pop("integrity", None)
    material.pop("integrity_validation", None)

    return hashlib.sha256(
        canonical_json(material).encode("utf-8")
    ).hexdigest()


def _read_schema_blob(
    context: AtlasContext,
) -> tuple[dict[str, Any], str]:
    entries = {
        str(item.get("path")): item
        for item in context.tracked_entries
    }
    entry = entries.get(SCHEMA_PATH)

    if entry is None:
        raise ValueError("Canonical Atlas schema is not tracked in the source tree.")

    blob_sha = str(entry.get("object_sha", ""))
    if not _SHA1_RE.fullmatch(blob_sha):
        raise ValueError("Canonical Atlas schema has an invalid Git blob SHA.")

    result = subprocess.run(
        ["git", "cat-file", "blob", blob_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=30,
    )

    if result.returncode != 0:
        raise ValueError("Unable to read the exact Atlas schema Git blob.")

    raw = result.stdout
    if len(raw) > MAX_SCHEMA_BYTES:
        raise ValueError("Atlas schema exceeds the configured byte limit.")

    actual_sha = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual_sha != blob_sha:
        raise ValueError("Atlas schema content does not match its Git blob SHA.")

    try:
        schema = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Atlas schema is not valid UTF-8 JSON.") from exc

    if not isinstance(schema, dict):
        raise ValueError("Atlas schema root must be a JSON object.")

    if schema.get("$schema") != (
        "https://json-schema.org/draft/2020-12/schema"
    ):
        raise ValueError("Atlas schema must declare JSON Schema Draft 2020-12.")

    version = (
        schema.get("properties", {})
        .get("atlas_schema_version", {})
        .get("const")
    )
    if version != ATLAS_SCHEMA_VERSION:
        raise ValueError(
            "Checked-in schema version does not match the Atlas contract version."
        )

    return schema, blob_sha


def _validate_schema(
    payload: Mapping[str, Any],
    schema: Mapping[str, Any],
) -> list[str]:
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError(
            "jsonschema dependency is required; validation cannot be skipped."
        ) from exc

    validator_class = jsonschema.validators.validator_for(schema)
    validator_class.check_schema(schema)
    validator = validator_class(schema)

    errors = sorted(
        validator.iter_errors(dict(payload)),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )

    return [
        (
            "$"
            + "".join(
                f"[{part}]" if isinstance(part, int) else f".{part}"
                for part in error.absolute_path
            )
            + ": "
            + error.message
        )
        for error in errors
    ]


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
        "state_json_path": "REOS_CONTROL_CENTER/data/state.json",
        "state_json_blob_sha": context.state_blob_sha,
        "entrypoint_path": "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py",
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
        "publication_branch": "reos-development",
        "reference_path": "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json",
    }

    for key, expected_value in expected.items():
        if baseline.get(key) != expected_value:
            failures.append(
                f"source_baseline.{key} does not match the validated AtlasContext."
            )

    for key in (
        "source_commit_sha",
        "source_tree_sha",
        "state_json_blob_sha",
        "entrypoint_blob_sha",
        "atlas_schema_blob_sha",
        "implementation_plan_blob_sha",
        "generation_plan_blob_sha",
    ):
        value = baseline.get(key)
        if not isinstance(value, str) or not _SHA1_RE.fullmatch(value):
            failures.append(
                f"source_baseline.{key} must be a 40-character Git SHA."
            )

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
        failures.append("Inventory exceeds the configured entry-count limit.")

    seen: set[str] = set()

    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            failures.append(f"inventory.entries[{index}] must be an object.")
            continue

        path = item.get("path")
        try:
            normalized = normalize_repo_path(str(path or ""))
        except ValueError:
            failures.append(
                f"inventory.entries[{index}] contains an unsafe path."
            )
            continue

        if normalized in seen:
            failures.append(f"Duplicate public inventory path: {normalized}")
        seen.add(normalized)

        object_sha = item.get("object_sha")
        if not isinstance(object_sha, str) or not _SHA1_RE.fullmatch(object_sha):
            failures.append(
                f"Inventory path {normalized} has an invalid Git object SHA."
            )

        if item.get("is_symlink") and item.get("is_submodule"):
            failures.append(
                f"Inventory path {normalized} cannot be both symlink and submodule."
            )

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
            "sensitive_path_redacted",
        )
        for field in required:
            if field not in item:
                failures.append(
                    f"Inventory path {normalized} is missing {field}."
                )

        if not isinstance(item.get("owner"), dict):
            failures.append(
                f"Inventory path {normalized} owner must be an object."
            )

        if not isinstance(item.get("domains"), list):
            failures.append(
                f"Inventory path {normalized} domains must be a list."
            )

        if item.get("sensitive_path_redacted") is True:
            if item.get("risk_classification") != "SENSITIVE":
                failures.append(
                    f"Redacted inventory record {normalized} must retain SENSITIVE risk."
                )

    if len(entries) != len(context.tracked_entries):
        failures.append(
            "Public inventory count does not match the exact Git-tracked source count."
        )

    return failures, len(entries)


def _validate_module_results(value: Any) -> list[str]:
    failures: list[str] = []

    if not isinstance(value, list):
        return ["modules must be a list"]

    if len(value) > MAX_MODULE_RESULTS:
        failures.append("Module result count exceeds the configured maximum.")

    seen: set[str] = set()
    allowed_statuses = {
        "CURRENT",
        "PARTIAL",
        "UNKNOWN",
        "UNAVAILABLE",
        "BLOCKED",
        "FAILED",
        "NOT_APPLICABLE",
    }

    for index, item in enumerate(value):
        if not isinstance(item, dict):
            failures.append(f"modules[{index}] must be an object.")
            continue

        name = item.get("module")
        if not isinstance(name, str) or not name.strip():
            failures.append(f"modules[{index}] has no valid module name.")
            continue

        if name in seen:
            failures.append(f"Duplicate module result: {name}")
        seen.add(name)

        if item.get("status") not in allowed_statuses:
            failures.append(
                f"Module {name} has an unsupported status."
            )

        for field in ("input_fingerprint", "output_fingerprint"):
            digest = item.get(field)
            if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
                failures.append(
                    f"Module {name} has invalid {field}."
                )

        if item.get("status") == "FAILED" and not item.get("errors"):
            failures.append(
                f"Module {name} is FAILED but provides no error explanation."
            )

    return failures


def _scan_verification_claims(
    value: Any,
    path: str = "$",
) -> list[str]:
    failures: list[str] = []

    if isinstance(value, Mapping):
        status = value.get("status")
        evidence_status = value.get("evidence_status")
        resolution_status = value.get("resolution_status")

        claims_verified = (
            isinstance(status, str)
            and status.upper() == "VERIFIED"
        )

        unresolved = any(
            isinstance(item, str)
            and item.upper() in NON_VERIFIED_STATES
            for item in (evidence_status, resolution_status)
        )

        if claims_verified and unresolved:
            failures.append(
                f"{path} claims VERIFIED while associated evidence is unresolved."
            )

        for key, child in value.items():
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
    """Validate the complete source-bound Atlas and exact checked-in schema."""
    failures: list[str] = []

    if payload.get("atlas_schema_version") != ATLAS_SCHEMA_VERSION:
        failures.append("Atlas schema version does not match the code contract.")

    if payload.get("repository") != REPOSITORY_FULL_NAME:
        failures.append("Atlas repository identity is not canonical.")

    authority = payload.get("authority_model")
    if not isinstance(authority, Mapping):
        failures.append("authority_model must be an object.")
    else:
        for key in (
            "execution_authority",
            "task_state_authority",
            "approval_authority",
            "evidence_authority",
        ):
            if authority.get(key) is not False:
                failures.append(
                    f"authority_model.{key} must remain false."
                )

    failures.extend(
        _validate_source_baseline(
            payload.get("source_baseline"),
            context,
        )
    )

    inventory_errors, inventory_count = _validate_inventory(
        payload.get("inventory"),
        context,
    )
    failures.extend(inventory_errors)
    failures.extend(_validate_module_results(payload.get("modules")))
    failures.extend(_scan_verification_claims(payload))

    schema_blob_sha: str | None = None
    try:
        schema, schema_blob_sha = _read_schema_blob(context)
        failures.extend(_validate_schema(payload, schema))
    except Exception as exc:
        failures.append(
            f"Canonical JSON Schema validation failed: {type(exc).__name__}: {exc}"
        )

    encoded = canonical_json(payload).encode("utf-8")
    if len(encoded) > MAX_ATLAS_BYTES:
        failures.append("Atlas payload exceeds the configured byte limit.")

    return {
        "status": "INVALID" if failures else "VALID",
        "errors": failures,
        "schema_path": SCHEMA_PATH,
        "schema_blob_sha": schema_blob_sha,
        "inventory_entry_count": inventory_count,
        "atlas_bytes": len(encoded),
        "fingerprint_sha256": atlas_fingerprint(payload),
        "json_schema_validation": (
            "FAILED" if failures else "DRAFT_2020_12_VALID"
        ),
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
            "Validation uses the exact schema Git blob from the source commit.",
            "UNKNOWN, PARTIAL, STALE, FAILED, UNAVAILABLE and NOT_APPLICABLE are not promoted to VERIFIED.",
            "Atlas execution, task-state, approval and evidence authority remain false.",
        ),
        sources=(),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "payload_fingerprint": validation["fingerprint_sha256"],
            "schema_blob_sha": validation["schema_blob_sha"],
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
