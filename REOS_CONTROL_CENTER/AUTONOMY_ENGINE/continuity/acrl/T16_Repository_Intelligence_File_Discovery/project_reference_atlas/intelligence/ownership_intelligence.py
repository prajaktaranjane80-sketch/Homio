"""Exact ACRL ownership reconciliation adapter; no owner registry is created.

The adapter consumes the canonical T16 Atlas registry extractor instead of
maintaining a second EntryPoint parser. It reconciles the existing ACRL owner
contracts against the immutable Git inventory and records every file as
resolved, unresolved, or conflicted with exact Git provenance.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from .contracts import (
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

ACRL_ROOT = "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")

# Git leaf-entry modes and their only valid object types.
# Directories are not emitted by the recursive tracked-file inventory.
_GIT_LEAF_MODE_OBJECT_TYPES = {
    "100644": "blob",
    "100755": "blob",
    "120000": "blob",
    "160000": "commit",
}

# Physical package boundaries are discovered from the immutable Git tree.
# The EntryPoint ACRL_OWNER_ROUTING registry remains the sole route authority.
# Directory identities are evidence-derived paths, not aliases in that registry.
_OWNER_DIRECTORY_RE = re.compile(r"^T(?P<family>\d{2})_(?P<slug>[A-Za-z0-9_]+)$")
_OWNER_ROUTE_ID_RE = re.compile(r"^acrl_t(?P<family>\d{2})$")

_SENSITIVE_PARTS = frozenset({
    ".env", ".env.local", ".env.production", "secrets", "secret",
    "credentials", "credential", "private", "token-store", "id_rsa",
    "id_ed25519",
})
_SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".secret")


def _canonical_registry_extractor():
    """Resolve the one existing generator function without loading a second copy."""
    main_module = sys.modules.get("__main__")
    main_file = Path(str(getattr(main_module, "__file__", "")))
    if (
        main_file.name == "project_reference_atlas.py"
        and main_file.parent.name == "project_reference_atlas"
    ):
        extractor = getattr(main_module, "_extract_entrypoint_registries", None)
        if callable(extractor):
            return extractor

    try:
        from project_reference_atlas import _extract_entrypoint_registries
    except ImportError:
        try:
            from .project_reference_atlas import _extract_entrypoint_registries
        except ImportError as exc:
            raise RuntimeError(
                "The canonical T16 Atlas registry extractor is unavailable"
            ) from exc
    return _extract_entrypoint_registries


def _load_registry_extraction(context: Any) -> Mapping[str, Any]:
    """Reuse the sole safe AST extractor and bind it to the exact EntryPoint blob."""
    result = _canonical_registry_extractor()(context)
    if not isinstance(result, Mapping):
        raise ValueError("The canonical registry extractor returned a non-mapping result")
    if result.get("source_path") != ENTRYPOINT_PATH:
        raise ValueError("Registry extraction is not bound to the canonical EntryPoint path")
    if result.get("source_blob_sha") != context.entrypoint_blob_sha:
        raise ValueError("Registry extraction is not bound to the exact EntryPoint blob")
    if result.get("dynamic_expressions_executed") is not False:
        raise ValueError("Registry extraction must prove that dynamic expressions were not executed")
    registries = result.get("registries")
    registry = registries.get("ACRL_OWNER_ROUTING") if isinstance(registries, Mapping) else None
    if not isinstance(registry, Mapping):
        raise ValueError("Canonical extraction omitted ACRL_OWNER_ROUTING")
    entries = registry.get("entries")
    if not isinstance(entries, Mapping):
        raise ValueError("Canonical ACRL_OWNER_ROUTING entries are not a mapping")
    count = registry.get("assignment_count")
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError("Canonical ACRL_OWNER_ROUTING assignment count is missing or invalid")
    unresolved = registry.get("unresolved_entries")
    if not isinstance(unresolved, list):
        raise ValueError("Canonical ACRL_OWNER_ROUTING unresolved entries are not a list")
    for key, value in entries.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Canonical ACRL_OWNER_ROUTING contains an invalid route key")
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Canonical ACRL_OWNER_ROUTING contains an invalid owner identifier")
    return result


def _discover_owner_directories(
    entries: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Discover numbered package boundaries from one exact Git inventory."""
    prefix = ACRL_ROOT + "/"
    candidates: set[str] = set()
    for path in entries:
        if isinstance(path, str) and path.startswith(prefix):
            folder = path[len(prefix):].split("/", 1)[0]
            if _OWNER_DIRECTORY_RE.fullmatch(folder):
                candidates.add(folder)

    discovered: list[dict[str, Any]] = []
    for folder in sorted(candidates):
        directory = prefix + folder
        initializer_path = directory + "/__init__.py"
        initializer = entries.get(initializer_path)
        sha = str(initializer.get("object_sha") or "") if isinstance(initializer, Mapping) else ""
        mode = str(initializer.get("mode") or "") if isinstance(initializer, Mapping) else ""
        object_type = str(initializer.get("object_type") or "") if isinstance(initializer, Mapping) else ""
        if initializer is None:
            boundary_status = "MISSING_PACKAGE_INITIALIZER"
        elif object_type != "blob" or mode not in {"100644", "100755"} or not _SHA1_RE.fullmatch(sha):
            boundary_status = "INVALID_PACKAGE_INITIALIZER_PROVENANCE"
        else:
            boundary_status = "EXPLICIT_PACKAGE_BOUNDARY"

        match = _OWNER_DIRECTORY_RE.fullmatch(folder)
        assert match is not None
        files = sorted(path for path in entries if path.startswith(directory + "/"))
        discovered.append({
            "family": "T" + match.group("family"),
            "directory_name": folder,
            "directory_identity": "ACRL_PACKAGE_DIR:" + directory,
            "owner_directory": directory,
            "directory_exists_in_git_tree": bool(files),
            "package_initializer_path": initializer_path,
            "package_initializer_blob_sha": sha or None,
            "package_initializer_mode": mode or None,
            "package_boundary_status": boundary_status,
            "eligible_for_ownership": boundary_status == "EXPLICIT_PACKAGE_BOUNDARY",
            "tracked_file_count": len(files),
            "tracked_files": [
                {"path": path, "blob_sha": entries[path].get("object_sha"), "mode": entries[path].get("mode")}
                for path in files
            ],
        })
    return discovered


def _reconcile_route_directories(
    routing: Mapping[str, Any],
    owner_directories: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Bind canonical route IDs to physical directories; duplicate families stay ambiguous."""
    by_family: dict[str, list[Mapping[str, Any]]] = {}
    for directory in owner_directories:
        by_family.setdefault(str(directory.get("family") or ""), []).append(directory)

    routes_by_owner: dict[str, list[str]] = {}
    normalized: list[tuple[str, str, str | None]] = []
    invalid: list[dict[str, Any]] = []
    for key, raw_owner in sorted(routing.items(), key=lambda item: str(item[0])):
        if not isinstance(key, str) or not key.strip():
            invalid.append({"route_key": None, "owner_id": raw_owner if isinstance(raw_owner, str) else None, "binding_status": "INVALID_ROUTE_KEY"})
            continue
        if not isinstance(raw_owner, str) or not raw_owner.strip():
            invalid.append({"route_key": key, "owner_id": None, "binding_status": "INVALID_OWNER_ID"})
            continue
        owner_id = raw_owner.strip()
        match = _OWNER_ROUTE_ID_RE.fullmatch(owner_id)
        if match is None:
            invalid.append({"route_key": key, "owner_id": owner_id, "binding_status": "UNRECOGNIZED_OWNER_ID_FORMAT"})
            normalized.append((key, owner_id, None))
            continue
        family = "T" + match.group("family")
        routes_by_owner.setdefault(owner_id, []).append(key)
        normalized.append((key, owner_id, family))

    records: list[dict[str, Any]] = []
    exact_by_folder: dict[str, list[str]] = {}
    ambiguous_by_folder: dict[str, list[str]] = {}
    for key, owner_id, family in normalized:
        if family is None:
            continue
        candidates = sorted(by_family.get(family, []), key=lambda item: str(item.get("directory_name") or ""))
        if len(routes_by_owner.get(owner_id, [])) > 1:
            status = "DUPLICATE_OWNER_ID_ROUTE_BINDING"
        elif not candidates:
            status = "REGISTERED_OWNER_DIRECTORY_MISSING"
        elif len(candidates) > 1:
            status = "AMBIGUOUS_OWNER_DIRECTORY_MATCH"
            for candidate in candidates:
                ambiguous_by_folder.setdefault(str(candidate.get("directory_name")), []).append(key)
        elif candidates[0].get("package_boundary_status") != "EXPLICIT_PACKAGE_BOUNDARY":
            status = "OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID"
        else:
            status = "EXACT"
            exact_by_folder.setdefault(str(candidates[0].get("directory_name")), []).append(key)
        records.append({
            "route_key": key,
            "registered_owner_id": owner_id,
            "family": family,
            "candidate_owner_directories": [str(item.get("owner_directory")) for item in candidates],
            "matched_owner_directory": str(candidates[0].get("owner_directory")) if status == "EXACT" and candidates else None,
            "binding_status": status,
        })
    records.extend(dict(item) for item in invalid)

    directory_records: list[dict[str, Any]] = []
    for source in owner_directories:
        record = dict(source)
        name = str(record.get("directory_name") or "")
        family_routes = [item for item in records if item.get("family") == record.get("family")]
        if name in exact_by_folder:
            record["entrypoint_registration_status"] = "EXACT"
            record["entrypoint_route_names"] = sorted(exact_by_folder[name])
        elif name in ambiguous_by_folder:
            record["entrypoint_registration_status"] = "AMBIGUOUS_OWNER_DIRECTORY_MATCH"
            record["entrypoint_route_names"] = sorted(ambiguous_by_folder[name])
        elif family_routes:
            record["entrypoint_registration_status"] = "ROUTE_DIRECTORY_NOT_RESOLVED"
            record["entrypoint_route_names"] = sorted(str(item.get("route_key")) for item in family_routes if isinstance(item.get("route_key"), str))
        else:
            record["entrypoint_registration_status"] = "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"
            record["entrypoint_route_names"] = []
        record["entrypoint_routing_values"] = {
            route: next((str(item.get("registered_owner_id")) for item in records if item.get("route_key") == route), None)
            for route in record["entrypoint_route_names"]
        }
        directory_records.append(record)

    counts: Counter[str] = Counter(str(item.get("binding_status") or "UNKNOWN") for item in records)
    return {
        "route_count": len(records),
        "exact_registration_count": counts.get("EXACT", 0),
        "ambiguous_registration_count": counts.get("AMBIGUOUS_OWNER_DIRECTORY_MATCH", 0),
        "missing_directory_count": counts.get("REGISTERED_OWNER_DIRECTORY_MISSING", 0),
        "duplicate_owner_id_route_count": counts.get("DUPLICATE_OWNER_ID_ROUTE_BINDING", 0),
        "invalid_route_count": len(invalid),
        "routes": sorted(records, key=lambda item: (str(item.get("route_key") or ""), str(item.get("registered_owner_id") or ""))),
        "owner_directories": directory_records,
        "unregistered_owner_directories": sorted(str(item.get("owner_directory")) for item in directory_records if item.get("entrypoint_registration_status") == "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"),
        "invalid_owner_directories": sorted(str(item.get("owner_directory")) for item in directory_records if not item.get("eligible_for_ownership")),
        "route_bindings_are_unambiguous": (
            counts.get("AMBIGUOUS_OWNER_DIRECTORY_MATCH", 0) == 0
            and counts.get("DUPLICATE_OWNER_ID_ROUTE_BINDING", 0) == 0
            and counts.get("REGISTERED_OWNER_DIRECTORY_MISSING", 0) == 0
            and counts.get("OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID", 0) == 0
            and len(invalid) == 0
        ),
    }


def _is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.casefold()
    environment_file = any(part == ".env" or part.startswith(".env.") for part in parts)
    credential_file = name in {".npmrc", ".pypirc", ".netrc", ".dockerconfigjson"}
    return (
        environment_file
        or credential_file
        or bool(parts & _SENSITIVE_PARTS)
        or name in _SENSITIVE_PARTS
        or any(name.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES)
    )


def _display_path(path: str) -> tuple[str, bool, str | None]:
    if not _is_sensitive_path(path):
        return path, False, None
    digest = hashlib.sha256(path.encode("utf-8")).hexdigest()
    return f"REDACTED/SENSITIVE/{digest[:20]}", True, digest


def _inventory_owner_reconciliation(
    entries: Mapping[str, Mapping[str, Any]],
    owners: Sequence[Mapping[str, Any]],
    *,
    source_commit_sha: str,
    entrypoint_blob_sha: str,
) -> dict[str, Any]:
    """Reconcile every tracked path with current owner claims and provenance.

    A path without a declared owner is not silently assigned one. It receives
    a deterministic category-specific unresolved reason. Stale references,
    SHA/mode mismatches and overlapping owner claims are reported separately.
    """
    claims_by_path: dict[str, list[dict[str, Any]]] = {}
    stale_claims: list[dict[str, Any]] = []
    provenance_errors: list[dict[str, Any]] = []

    for owner in owners:
        owner_key = str(owner.get("owner_key") or "").strip()
        owner_directory = str(owner.get("owner_directory") or "").strip()
        route_status = str(owner.get("entrypoint_registration_status") or "UNKNOWN")
        tracked_files = owner.get("tracked_files", [])
        if not isinstance(tracked_files, list):
            provenance_errors.append({
                "owner_id": owner_key or None,
                "reason": "OWNER_TRACKED_FILES_NOT_A_LIST",
            })
            continue
        for tracked in tracked_files:
            if not isinstance(tracked, Mapping):
                provenance_errors.append({
                    "owner_id": owner_key or None,
                    "reason": "OWNER_FILE_REFERENCE_NOT_A_MAPPING",
                })
                continue
            try:
                path = normalize_repo_path(str(tracked.get("path", "")))
            except Exception:
                stale_claims.append({
                    "owner_id": owner_key or None,
                    "path": "REDACTED/INVALID_PATH",
                    "reason": "INVALID_OWNER_REFERENCE_PATH",
                })
                continue

            display_path, redacted, path_hash = _display_path(path)
            current = entries.get(path)
            if current is None:
                stale_claims.append({
                    "owner_id": owner_key or None,
                    "path": display_path,
                    "path_redacted": redacted,
                    "path_sha256": path_hash,
                    "reason": "OWNER_REFERENCE_PATH_NOT_IN_CURRENT_GIT_INVENTORY",
                })
                continue

            observed_sha = str(current.get("object_sha") or "")
            observed_mode = str(current.get("mode") or "")
            claimed_sha = str(tracked.get("blob_sha") or "")
            claimed_mode = str(tracked.get("mode") or "")
            if claimed_sha != observed_sha or claimed_mode != observed_mode:
                stale_claims.append({
                    "owner_id": owner_key or None,
                    "path": display_path,
                    "path_redacted": redacted,
                    "path_sha256": path_hash,
                    "claimed_blob_sha": claimed_sha or None,
                    "current_blob_sha": observed_sha or None,
                    "claimed_mode": claimed_mode or None,
                    "current_mode": observed_mode or None,
                    "reason": "OWNER_REFERENCE_GIT_PROVENANCE_MISMATCH",
                })
                continue

            claims_by_path.setdefault(path, []).append({
                "owner_id": owner_key,
                "owner_directory": owner_directory,
                "entrypoint_registration_status": route_status,
                "owner_source_path": owner.get("owner_source_path"),
                "owner_source_blob_sha": owner.get("owner_source_blob_sha"),
                "owner_source_mode": owner.get("owner_source_mode"),
            })

    records: list[dict[str, Any]] = []
    unresolved_reasons: Counter[str] = Counter()
    resolved_count = 0
    conflicted_count = 0
    invalid_provenance_count = 0

    for path, entry in sorted(entries.items(), key=lambda pair: pair[0].casefold()):
        display_path, redacted, path_hash = _display_path(path)
        claims = claims_by_path.get(path, [])
        sha = str(entry.get("object_sha") or "")
        mode = str(entry.get("mode") or "")
        object_type = str(entry.get("object_type") or "UNKNOWN")
        sha_valid = bool(_SHA1_RE.fullmatch(sha))
        mode_valid = _GIT_LEAF_MODE_OBJECT_TYPES.get(mode) == object_type
        source_commit_valid = bool(_SHA1_RE.fullmatch(source_commit_sha))
        provenance_valid = sha_valid and mode_valid and source_commit_valid
        reason_codes: list[str] = []
        owner_record: dict[str, Any] | None = None

        if not provenance_valid:
            invalid_provenance_count += 1
            reason_codes.append("MISSING_OR_INVALID_EXACT_GIT_PROVENANCE")
            if not mode_valid:
                reason_codes.append("INVALID_GIT_MODE_OR_OBJECT_TYPE")

        if len(claims) > 1:
            status = "CONFLICTED"
            conflicted_count += 1
            reason_codes.append("MULTIPLE_OWNER_CLAIMS_FOR_ONE_TRACKED_PATH")
            owner_candidates = sorted({str(item.get("owner_id")) for item in claims})
        elif len(claims) == 1:
            claim = claims[0]
            # Physical package ownership and route registration are independent.
            if not provenance_valid:
                status = "UNRESOLVED"
                owner_candidates = [str(claim.get("owner_id"))]
            else:
                status = "RESOLVED"
                resolved_count += 1
                owner_candidates = [str(claim.get("owner_id"))]
                owner_source_path = claim.get("owner_source_path")
                if isinstance(owner_source_path, str):
                    owner_source_path = _display_path(owner_source_path)[0]
                owner_record = {
                    "owner_id": claim.get("owner_id"),
                    "owner_directory": claim.get("owner_directory"),
                    "ownership_basis": "EXISTING_ACRL_OWNER_DIRECTORY_AND_CURRENT_GIT_ENTRY",
                    "entrypoint_registration_status": claim.get("entrypoint_registration_status", "UNKNOWN"),
                    "owner_source_path": owner_source_path,
                    "owner_source_blob_sha": claim.get("owner_source_blob_sha"),
                    "owner_source_mode": claim.get("owner_source_mode"),
                }
        else:
            status = "UNRESOLVED"
            owner_candidates = []
            if bool(entry.get("is_symlink")) or mode == "120000":
                reason_codes.append("SYMLINK_TARGET_NOT_FOLLOWED_OWNER_UNRESOLVED")
            elif bool(entry.get("is_submodule")) or mode == "160000" or object_type == "commit":
                reason_codes.append("SUBMODULE_REQUIRES_EXPLICIT_OWNER")
            elif redacted:
                reason_codes.append("SENSITIVE_PATH_OWNER_NOT_DISCLOSED")
            else:
                category = str(entry.get("category") or "UNCLASSIFIED").upper()
                reason_codes.append({
                    "CODE": "NO_DECLARED_CODE_OWNER",
                    "TEST": "NO_DECLARED_TEST_OWNER",
                    "DOCUMENT": "NO_DECLARED_DOCUMENT_OWNER",
                    "CONFIG": "NO_DECLARED_CONFIGURATION_OWNER",
                    "DATA": "NO_DECLARED_DATA_OWNER",
                }.get(category, "NO_EXISTING_ACRL_OWNER_BOUNDARY"))

        if not reason_codes and status == "UNRESOLVED":
            reason_codes.append("OWNER_NOT_RESOLVED")
        for reason in reason_codes:
            unresolved_reasons[reason] += 1

        record: dict[str, Any] = {
            "path": display_path,
            "path_redacted": redacted,
            "mode": mode or None,
            "object_type": object_type,
            "object_sha": sha or None,
            "source_commit_sha": source_commit_sha,
            "classification": {
                "category": entry.get("category", "UNCLASSIFIED"),
                "source_kind": entry.get("source_kind", "UNKNOWN"),
            },
            "ownership_status": status,
            "owner": owner_record,
            "owner_candidates": owner_candidates,
            "reason_codes": sorted(set(reason_codes)),
            "authority_provenance": {
                "entrypoint_path": ENTRYPOINT_PATH,
                "entrypoint_blob_sha": entrypoint_blob_sha,
            },
        }
        if path_hash:
            record["path_sha256"] = path_hash
        records.append(record)

    inventory_count = len(entries)
    coverage_complete = len(records) == inventory_count
    overall_status = (
        "CURRENT"
        if coverage_complete
        and resolved_count == inventory_count
        and not stale_claims
        and not provenance_errors
        and not conflicted_count
        and not unresolved_reasons
        else "PARTIAL"
    )
    return {
        "status": overall_status,
        "inventory_count": inventory_count,
        "record_count": len(records),
        "inventory_coverage_complete": coverage_complete,
        "resolved_count": resolved_count,
        "unresolved_count": sum(1 for item in records if item["ownership_status"] == "UNRESOLVED"),
        "conflicted_count": conflicted_count,
        "stale_owner_reference_count": len(stale_claims),
        "invalid_provenance_count": invalid_provenance_count,
        "unresolved_reason_counts": dict(sorted(unresolved_reasons.items())),
        "records": records,
        "stale_owner_references": stale_claims,
        "owner_provenance_errors": provenance_errors,
        "source_identity": {
            "source_commit_sha": source_commit_sha,
            "entrypoint_path": ENTRYPOINT_PATH,
            "entrypoint_blob_sha": entrypoint_blob_sha,
        },
        "all_tracked_paths_have_one_explicit_outcome": coverage_complete,
        "no_default_or_guessed_owner_assigned": True,
    }


def build_ownership_intelligence(context: Any) -> ModuleResult:
    """Reconcile canonical EntryPoint routes and discovered ACRL directories separately."""
    entries: dict[str, Mapping[str, Any]] = {}
    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in entries:
            raise ValueError(f"Duplicate tracked repository path: {path}")
        entries[path] = item

    extraction = _load_registry_extraction(context)
    registry = extraction["registries"]["ACRL_OWNER_ROUTING"]
    routing = dict(registry["entries"])
    assignment_count = int(registry["assignment_count"])
    registry_unresolved = list(registry["unresolved_entries"])
    registry_status = str(registry.get("status") or "UNKNOWN")

    discovered = _discover_owner_directories(entries)
    reconciliation = _reconcile_route_directories(routing, discovered)
    owners_internal: list[dict[str, Any]] = []
    owners: list[dict[str, Any]] = []
    sources = [
        SourceReference(
            path=ENTRYPOINT_PATH,
            blob_sha=context.entrypoint_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_ENTRYPOINT_ACRL_OWNER_ROUTING_REGISTRY",
        )
    ]

    for directory in reconciliation["owner_directories"]:
        if not directory["eligible_for_ownership"]:
            continue
        initializer_path = str(directory["package_initializer_path"])
        initializer = entries[initializer_path]
        tracked = list(directory["tracked_files"])
        route_values = set(directory["entrypoint_routing_values"].values())
        route_values.discard(None)
        if directory["entrypoint_registration_status"] == "EXACT" and len(route_values) == 1:
            owner_key = next(iter(route_values))
        else:
            owner_key = str(directory["directory_identity"])

        internal = {
            "family": directory["family"],
            "directory_name": directory["directory_name"],
            "directory_identity": directory["directory_identity"],
            "owner_key": owner_key,
            "owner_directory": directory["owner_directory"],
            "directory_exists_in_git_tree": directory["directory_exists_in_git_tree"],
            "package_initializer_path": initializer_path,
            "package_initializer_blob_sha": directory["package_initializer_blob_sha"],
            "package_initializer_mode": directory["package_initializer_mode"],
            "package_boundary_status": directory["package_boundary_status"],
            "entrypoint_registration_status": directory["entrypoint_registration_status"],
            "entrypoint_route_names": list(directory["entrypoint_route_names"]),
            "entrypoint_routing_values": dict(directory["entrypoint_routing_values"]),
            "tracked_file_count": len(tracked),
            "tracked_files": tracked,
            "owner_source_path": initializer_path,
            "owner_source_blob_sha": initializer.get("object_sha"),
            "owner_source_mode": initializer.get("mode"),
            "ownership_basis": "EXACT_GIT_TRACKED_ACRL_PACKAGE_DIRECTORY_AND_INITIALIZER",
        }
        owners_internal.append(internal)
        public = dict(internal)
        public["tracked_files"] = []
        for item in tracked:
            shown, redacted, digest = _display_path(str(item["path"]))
            public_item = {**item, "path": shown, "path_redacted": redacted}
            if digest:
                public_item["path_sha256"] = digest
            public["tracked_files"].append(public_item)
        public["owner_source_path"] = _display_path(initializer_path)[0]
        owners.append(public)
        sources.append(SourceReference(
            path=_display_path(initializer_path)[0],
            blob_sha=str(initializer.get("object_sha")),
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_ACRL_PACKAGE_DIRECTORY:" + str(directory["directory_name"]),
        ))

    inventory = _inventory_owner_reconciliation(
        entries,
        owners_internal,
        source_commit_sha=context.source_commit_sha,
        entrypoint_blob_sha=context.entrypoint_blob_sha,
    )
    route_records = reconciliation["routes"]
    route_failures = [item for item in route_records if item.get("binding_status") != "EXACT"]
    t14 = [item for item in owners if item.get("family") == "T14"]
    t14_distinct = len(t14) >= 2 and len({item.get("owner_directory") for item in t14}) == len(t14)

    structural_issues = (
        assignment_count != 1
        or registry_status != "STATIC_ENTRIES_RESOLVED"
        or bool(registry_unresolved)
        or bool(route_failures)
        or bool(reconciliation["invalid_owner_directories"])
    )
    status = (
        ModuleStatus.CURRENT
        if not structural_issues and inventory["status"] == "CURRENT"
        else ModuleStatus.PARTIAL
    )
    findings = [
        "The canonical EntryPoint ACRL_OWNER_ROUTING registry is the sole route source; no second route registry is maintained.",
        "Numbered ACRL package directories are discovered from the exact Git tree and require a valid tracked __init__.py blob.",
        "Physical package ownership and EntryPoint route registration are reported as separate relationships.",
        (
            "Every tracked repository path has one explicit resolved, unresolved, or conflicted outcome; no owner is guessed."
            if inventory["inventory_coverage_complete"]
            else "Inventory ownership reconciliation did not cover every tracked repository path."
        ),
    ]
    if reconciliation["ambiguous_registration_count"]:
        findings.append(f"{reconciliation['ambiguous_registration_count']} registered route(s) have ambiguous physical directory matches; no candidate was selected.")
    if reconciliation["missing_directory_count"]:
        findings.append(f"{reconciliation['missing_directory_count']} registered route(s) have no matching tracked ACRL package directory.")
    if reconciliation["unregistered_owner_directories"]:
        findings.append(f"{len(reconciliation['unregistered_owner_directories'])} explicit ACRL package director(ies) have no EntryPoint route; physical ownership is preserved without inventing a route.")
    if inventory["unresolved_count"]:
        findings.append(f"{inventory['unresolved_count']} tracked paths have categorized unresolved ownership; overall ownership remains PARTIAL.")
    if inventory["conflicted_count"]:
        findings.append("Conflicting physical directory claims were detected and were not silently selected.")
    if inventory["stale_owner_reference_count"]:
        findings.append("Stale or SHA/mode-mismatched owner references were detected.")
    if inventory["invalid_provenance_count"]:
        findings.append("One or more tracked Git entries have invalid SHA, mode, object-type, or source-commit provenance.")
    if registry_unresolved:
        findings.append("The canonical EntryPoint extractor preserved unresolved dynamic registry entries.")
    if reconciliation["invalid_route_count"]:
        findings.append("One or more canonical route records have invalid identities or structure.")

    route_data = {
        "status": "CURRENT" if reconciliation["route_bindings_are_unambiguous"] else "PARTIAL",
        "route_count": reconciliation["route_count"],
        "exact_registration_count": reconciliation["exact_registration_count"],
        "ambiguous_registration_count": reconciliation["ambiguous_registration_count"],
        "missing_directory_count": reconciliation["missing_directory_count"],
        "duplicate_owner_id_route_count": reconciliation["duplicate_owner_id_route_count"],
        "invalid_route_count": reconciliation["invalid_route_count"],
        "routes": route_records,
        "unregistered_owner_directories": reconciliation["unregistered_owner_directories"],
        "invalid_owner_directories": reconciliation["invalid_owner_directories"],
        "no_ambiguous_directory_was_selected": True,
    }
    data = {
        "owner_registry_owner": ENTRYPOINT_PATH,
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
        "registry_extraction": {
            "source_path": extraction.get("source_path"),
            "source_blob_sha": extraction.get("source_blob_sha"),
            "extraction_method": extraction.get("extraction_method"),
            "status": registry_status,
            "assignment_count": assignment_count,
            "static_route_count": len(routing),
            "unresolved_entries": registry_unresolved,
            "dynamic_expressions_executed": extraction.get("dynamic_expressions_executed") is True,
            "canonical_parser_reused": True,
        },
        "routing_assignment_count": assignment_count,
        "routing_registry_static": registry_status == "STATIC_ENTRIES_RESOLVED",
        "required_owner_count": len(route_records),
        "registered_route_count": len(route_records),
        "discovered_owner_directory_count": len(discovered),
        "valid_physical_owner_directory_count": len(owners),
        "exact_entrypoint_registrations": reconciliation["exact_registration_count"],
        "ambiguous_entrypoint_registrations": reconciliation["ambiguous_registration_count"],
        "missing_entrypoint_owner_directories": reconciliation["missing_directory_count"],
        "unregistered_owner_directory_count": len(reconciliation["unregistered_owner_directories"]),
        "entrypoint_route_directory_reconciliation": route_data,
        "owners": owners,
        "inventory_reconciliation": inventory,
        "missing_owner_directories": [
            item.get("registered_owner_id")
            for item in route_records
            if item.get("binding_status") == "REGISTERED_OWNER_DIRECTORY_MISSING"
        ],
        "missing_or_mismatched_routing_keys": [
            item.get("route_key") for item in route_failures
            if isinstance(item.get("route_key"), str)
        ],
        "t14_context_and_full_regression_distinct": t14_distinct,
        "no_owner_registry_created": True,
        "no_route_registry_duplicated": True,
        "physical_directory_ownership_independent_of_route_registration": True,
    }
    return make_module_result(
        "ownership_intelligence",
        status,
        records=(data,),
        findings=findings,
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "route_registry_fingerprint": {
                "assignment_count": assignment_count,
                "static_route_count": len(routing),
                "registry_status": registry_status,
                "unresolved_count": len(registry_unresolved),
            },
            "tracked_entry_count": len(context.tracked_entries),
            "discovered_owner_directory_count": len(discovered),
            "route_directory_status": route_data["status"],
        },
        metrics={
            "registered_route_count": len(route_records),
            "exact_entrypoint_registrations": reconciliation["exact_registration_count"],
            "ambiguous_entrypoint_registrations": reconciliation["ambiguous_registration_count"],
            "missing_entrypoint_owner_directories": reconciliation["missing_directory_count"],
            "required_owner_count": len(route_records),
            "discovered_owner_directory_count": len(discovered),
            "existing_owner_directories": len(owners),
            "unregistered_owner_directory_count": len(reconciliation["unregistered_owner_directories"]),
            "tracked_path_count": inventory["inventory_count"],
            "tracked_paths_with_explicit_outcome": inventory["record_count"],
            "resolved_path_count": inventory["resolved_count"],
            "unresolved_path_count": inventory["unresolved_count"],
            "conflicted_path_count": inventory["conflicted_count"],
            "stale_owner_reference_count": inventory["stale_owner_reference_count"],
            "invalid_git_provenance_count": inventory["invalid_provenance_count"],
        },
    )


__all__ = [
    "_canonical_registry_extractor",
    "_discover_owner_directories",
    "_inventory_owner_reconciliation",
    "_load_registry_extraction",
    "_reconcile_route_directories",
    "build_ownership_intelligence",
]
