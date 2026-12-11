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

_GIT_LEAF_MODE_OBJECT_TYPES = {
    "100644": "blob",
    "100755": "blob",
    "120000": "blob",
    "160000": "commit",
}

_OWNER_DIRECTORY_RE = re.compile(
    r"^T(?P<family>\d{2})_(?P<slug>[A-Za-z0-9_]+)$"
)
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
        extractor = getattr(
            main_module,
            "_extract_entrypoint_registries",
            None,
        )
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
        raise ValueError(
            "The canonical registry extractor returned a non-mapping result"
        )

    if result.get("source_path") != ENTRYPOINT_PATH:
        raise ValueError(
            "Registry extraction is not bound to the canonical EntryPoint path"
        )

    if result.get("source_blob_sha") != context.entrypoint_blob_sha:
        raise ValueError(
            "Registry extraction is not bound to the exact EntryPoint blob"
        )

    if result.get("dynamic_expressions_executed") is not False:
        raise ValueError(
            "Registry extraction must prove that dynamic expressions were not executed"
        )

    registries = result.get("registries")
    if not isinstance(registries, Mapping):
        raise ValueError("Canonical registry extraction omitted its registries map")

    registry = registries.get("ACRL_OWNER_ROUTING")
    if not isinstance(registry, Mapping):
        raise ValueError("Canonical extraction omitted ACRL_OWNER_ROUTING")

    entries = registry.get("entries")
    if not isinstance(entries, Mapping):
        raise ValueError(
            "Canonical ACRL_OWNER_ROUTING entries are not a mapping"
        )

    count = registry.get("assignment_count")
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError(
            "Canonical ACRL_OWNER_ROUTING assignment count is missing or invalid"
        )

    unresolved = registry.get("unresolved_entries")
    if not isinstance(unresolved, list):
        raise ValueError(
            "Canonical ACRL_OWNER_ROUTING unresolved entries are not a list"
        )

    for key, value in entries.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(
                "Canonical ACRL_OWNER_ROUTING contains an invalid route key"
            )
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "Canonical ACRL_OWNER_ROUTING contains an invalid owner identifier"
            )

    document_registry = registries.get("DOCUMENT_REGISTRY")
    if document_registry is not None:
        if not isinstance(document_registry, Mapping):
            raise ValueError(
                "Canonical DOCUMENT_REGISTRY is not a mapping"
            )
        if not isinstance(document_registry.get("entries"), Mapping):
            raise ValueError(
                "Canonical DOCUMENT_REGISTRY entries are not a mapping"
            )
        if not isinstance(
            document_registry.get("unresolved_entries"),
            list,
        ):
            raise ValueError(
                "Canonical DOCUMENT_REGISTRY unresolved entries are not a list"
            )
        if not isinstance(
            document_registry.get("entry_provenance"),
            list,
        ):
            raise ValueError(
                "Canonical DOCUMENT_REGISTRY provenance is not a list"
            )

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

        sha = (
            str(initializer.get("object_sha") or "")
            if isinstance(initializer, Mapping)
            else ""
        )
        mode = (
            str(initializer.get("mode") or "")
            if isinstance(initializer, Mapping)
            else ""
        )
        object_type = (
            str(initializer.get("object_type") or "")
            if isinstance(initializer, Mapping)
            else ""
        )

        if initializer is None:
            boundary_status = "MISSING_PACKAGE_INITIALIZER"
        elif (
            object_type != "blob"
            or mode not in {"100644", "100755"}
            or not _SHA1_RE.fullmatch(sha)
        ):
            boundary_status = "INVALID_PACKAGE_INITIALIZER_PROVENANCE"
        else:
            boundary_status = "EXPLICIT_PACKAGE_BOUNDARY"

        match = _OWNER_DIRECTORY_RE.fullmatch(folder)
        assert match is not None

        files = sorted(
            path for path in entries
            if path.startswith(directory + "/")
        )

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
            "eligible_for_ownership": (
                boundary_status == "EXPLICIT_PACKAGE_BOUNDARY"
            ),
            "tracked_file_count": len(files),
            "tracked_files": [
                {
                    "path": path,
                    "blob_sha": entries[path].get("object_sha"),
                    "mode": entries[path].get("mode"),
                }
                for path in files
            ],
        })

    return discovered


def _reconcile_route_directories(
    routing: Mapping[str, Any],
    owner_directories: Sequence[Mapping[str, Any]],
    *,
    document_registry: Mapping[str, Any] | None = None,
    entrypoint_blob_sha: str | None = None,
) -> dict[str, Any]:
    """Bind each route to an exact Document Registry location.

    Production generation supplies DOCUMENT_REGISTRY and its EntryPoint blob
    identity. A directory or an exact tracked file inside that directory may
    establish the physical owner location.

    The no-registry form is retained only for direct adapter regression tests.
    It preserves conservative family matching: duplicate families remain
    ambiguous and are never selected. Production Atlas generation receives a
    DOCUMENT_REGISTRY result from the canonical extractor, including an
    explicit UNKNOWN result when the source registry is missing.
    """
    by_family: dict[str, list[Mapping[str, Any]]] = {}

    for directory in owner_directories:
        by_family.setdefault(
            str(directory.get("family") or ""),
            [],
        ).append(directory)

    strict_document_registry = document_registry is not None

    document_entries: Mapping[str, Any] = {}
    document_provenance: list[Mapping[str, Any]] = []
    document_unresolved: list[Any] = []
    document_registry_status = "NOT_SUPPLIED_LEGACY_FAMILY_MODE"
    document_assignment_count: int | None = None
    document_registry_authoritative = False

    if strict_document_registry:
        raw_entries = document_registry.get("entries")
        raw_provenance = document_registry.get("entry_provenance")
        raw_unresolved = document_registry.get("unresolved_entries")

        document_registry_status = str(
            document_registry.get("status") or "UNKNOWN"
        )
        raw_assignment_count = document_registry.get("assignment_count")

        if (
            isinstance(raw_assignment_count, int)
            and not isinstance(raw_assignment_count, bool)
        ):
            document_assignment_count = raw_assignment_count

        if isinstance(raw_entries, Mapping):
            document_entries = raw_entries

        if isinstance(raw_provenance, list):
            document_provenance = [
                item for item in raw_provenance
                if isinstance(item, Mapping)
            ]

        if isinstance(raw_unresolved, list):
            document_unresolved = raw_unresolved

        document_registry_authoritative = (
            document_registry_status == "STATIC_ENTRIES_RESOLVED"
            and document_assignment_count == 1
            and document_registry.get("entries_are_authoritative") is True
            and isinstance(raw_entries, Mapping)
            and isinstance(raw_provenance, list)
            and isinstance(raw_unresolved, list)
            and not raw_unresolved
            and isinstance(entrypoint_blob_sha, str)
            and bool(_SHA1_RE.fullmatch(entrypoint_blob_sha))
        )

    routes_by_owner: dict[str, list[str]] = {}
    normalized: list[tuple[str, str, str | None]] = []
    invalid: list[dict[str, Any]] = []

    for key, raw_owner in sorted(
        routing.items(),
        key=lambda item: str(item[0]),
    ):
        if not isinstance(key, str) or not key.strip():
            invalid.append({
                "route_key": None,
                "owner_id": (
                    raw_owner if isinstance(raw_owner, str) else None
                ),
                "binding_status": "INVALID_ROUTE_KEY",
            })
            continue

        if not isinstance(raw_owner, str) or not raw_owner.strip():
            invalid.append({
                "route_key": key,
                "owner_id": None,
                "binding_status": "INVALID_OWNER_ID",
            })
            continue

        owner_id = raw_owner.strip()
        match = _OWNER_ROUTE_ID_RE.fullmatch(owner_id)

        if match is None:
            invalid.append({
                "route_key": key,
                "owner_id": owner_id,
                "binding_status": "UNRECOGNIZED_OWNER_ID_FORMAT",
            })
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

        family_candidates = sorted(
            by_family.get(family, []),
            key=lambda item: str(item.get("directory_name") or ""),
        )

        document_path: str | None = None
        document_path_line: int | None = None
        candidate_directories: list[Mapping[str, Any]] = []

        if len(routes_by_owner.get(owner_id, [])) > 1:
            status = "DUPLICATE_OWNER_ID_ROUTE_BINDING"

        elif strict_document_registry:
            if not document_registry_authoritative:
                status = "DOCUMENT_REGISTRY_NOT_AUTHORITATIVE"

            else:
                document_entry = document_entries.get(owner_id)

                if not isinstance(document_entry, Mapping):
                    status = "DOCUMENT_REGISTRY_OWNER_REFERENCE_MISSING"

                else:
                    raw_path = document_entry.get("path")

                    if not isinstance(raw_path, str) or not raw_path.strip():
                        status = "DOCUMENT_REGISTRY_PATH_INVALID"

                    else:
                        try:
                            normalized_path = normalize_repo_path(raw_path)
                        except Exception:
                            normalized_path = None

                        if normalized_path is None:
                            status = "DOCUMENT_REGISTRY_PATH_INVALID"

                        elif not normalized_path.startswith(ACRL_ROOT + "/"):
                            status = "DOCUMENT_REGISTRY_PATH_OUTSIDE_ACRL"

                        else:
                            document_path = normalized_path

                            provenance_matches = [
                                item
                                for item in document_provenance
                                if (
                                    item.get("entry_key") == owner_id + ".path"
                                    and item.get("root_key") == owner_id
                                    and item.get("source_path") == ENTRYPOINT_PATH
                                    and item.get("source_blob_sha") == entrypoint_blob_sha
                                    and isinstance(item.get("line"), int)
                                    and not isinstance(item.get("line"), bool)
                                    and item.get("line", 0) > 0
                                )
                            ]

                            if len(provenance_matches) != 1:
                                status = (
                                    "DOCUMENT_REGISTRY_PATH_PROVENANCE_INVALID"
                                )

                            else:
                                document_path_line = int(
                                    provenance_matches[0]["line"]
                                )

                                for candidate in owner_directories:
                                    directory_path = str(
                                        candidate.get("owner_directory") or ""
                                    )

                                    tracked_files = candidate.get(
                                        "tracked_files",
                                        [],
                                    )

                                    exact_directory_match = (
                                        document_path == directory_path
                                    )

                                    exact_tracked_file_match = (
                                        isinstance(tracked_files, list)
                                        and any(
                                            isinstance(tracked_file, Mapping)
                                            and tracked_file.get("path") == document_path
                                            for tracked_file in tracked_files
                                        )
                                    )

                                    if (
                                        exact_directory_match
                                        or exact_tracked_file_match
                                    ):
                                        candidate_directories.append(candidate)

                                candidate_directories.sort(
                                    key=lambda item: str(
                                        item.get("owner_directory") or ""
                                    )
                                )

                                if not candidate_directories:
                                    if family_candidates:
                                        status = (
                                            "DOCUMENT_REGISTRY_PATH_NOT_TRACKED"
                                        )
                                    else:
                                        status = (
                                            "REGISTERED_OWNER_DIRECTORY_MISSING"
                                        )

                                elif len(candidate_directories) > 1:
                                    status = (
                                        "AMBIGUOUS_DOCUMENT_REGISTRY_PATH_MATCH"
                                    )
                                    for candidate in candidate_directories:
                                        ambiguous_by_folder.setdefault(
                                            str(candidate.get("directory_name")),
                                            [],
                                        ).append(key)

                                elif candidate_directories[0].get("family") != family:
                                    status = (
                                        "DOCUMENT_REGISTRY_FAMILY_MISMATCH"
                                    )

                                elif (
                                    candidate_directories[0].get(
                                        "package_boundary_status"
                                    )
                                    != "EXPLICIT_PACKAGE_BOUNDARY"
                                ):
                                    status = (
                                        "OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID"
                                    )

                                else:
                                    status = "EXACT"
                                    exact_by_folder.setdefault(
                                        str(
                                            candidate_directories[0].get(
                                                "directory_name"
                                            )
                                        ),
                                        [],
                                    ).append(key)

        else:
            # Backward-compatible direct-helper mode for legacy unit tests.
            # It is never considered sufficient for production T01 completion.
            candidate_directories = list(family_candidates)

            if len(candidate_directories) > 1:
                status = "AMBIGUOUS_OWNER_DIRECTORY_MATCH"
                for candidate in candidate_directories:
                    ambiguous_by_folder.setdefault(
                        str(candidate.get("directory_name")),
                        [],
                    ).append(key)

            elif not candidate_directories:
                status = "REGISTERED_OWNER_DIRECTORY_MISSING"

            elif (
                candidate_directories[0].get("package_boundary_status")
                != "EXPLICIT_PACKAGE_BOUNDARY"
            ):
                status = "OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID"

            else:
                status = "EXACT"
                exact_by_folder.setdefault(
                    str(candidate_directories[0].get("directory_name")),
                    [],
                ).append(key)

        candidate_paths = [
            str(item.get("owner_directory"))
            for item in candidate_directories
        ]

        matched_directory = (
            candidate_paths[0]
            if status == "EXACT" and len(candidate_paths) == 1
            else None
        )

        records.append({
            "route_key": key,
            "registered_owner_id": owner_id,
            "family": family,
            "document_registry_path": document_path,
            "document_registry_source_path": (
                ENTRYPOINT_PATH if strict_document_registry else None
            ),
            "document_registry_source_blob_sha": (
                entrypoint_blob_sha if strict_document_registry else None
            ),
            "document_registry_source_line": document_path_line,
            "candidate_owner_directories": candidate_paths,
            "matched_owner_directory": matched_directory,
            "binding_status": status,
        })

    records.extend(dict(item) for item in invalid)

    directory_records: list[dict[str, Any]] = []

    for source in owner_directories:
        record = dict(source)
        name = str(record.get("directory_name") or "")

        family_routes = [
            item for item in records
            if item.get("family") == record.get("family")
        ]

        if name in exact_by_folder:
            record["entrypoint_registration_status"] = "EXACT"
            record["entrypoint_route_names"] = sorted(
                exact_by_folder[name]
            )

        elif name in ambiguous_by_folder:
            record["entrypoint_registration_status"] = (
                "AMBIGUOUS_DOCUMENT_REGISTRY_PATH_MATCH"
                if strict_document_registry
                else "AMBIGUOUS_OWNER_DIRECTORY_MATCH"
            )
            record["entrypoint_route_names"] = sorted(
                ambiguous_by_folder[name]
            )

        else:
            family_has_another_exact_owner = any(
                item.get("binding_status") == "EXACT"
                for item in family_routes
            )

            if family_routes and not family_has_another_exact_owner:
                record["entrypoint_registration_status"] = (
                    "ROUTE_DIRECTORY_NOT_RESOLVED"
                )
                record["entrypoint_route_names"] = sorted(
                    str(item.get("route_key"))
                    for item in family_routes
                    if isinstance(item.get("route_key"), str)
                )
            else:
                record["entrypoint_registration_status"] = (
                    "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"
                )
                record["entrypoint_route_names"] = []

        record["entrypoint_routing_values"] = {
            route: next(
                (
                    str(item.get("registered_owner_id"))
                    for item in records
                    if item.get("route_key") == route
                ),
                None,
            )
            for route in record["entrypoint_route_names"]
        }

        directory_records.append(record)

    counts: Counter[str] = Counter(
        str(item.get("binding_status") or "UNKNOWN")
        for item in records
    )

    ambiguous_count = (
        counts.get("AMBIGUOUS_OWNER_DIRECTORY_MATCH", 0)
        + counts.get("AMBIGUOUS_DOCUMENT_REGISTRY_PATH_MATCH", 0)
    )

    document_reference_error_statuses = {
        "DOCUMENT_REGISTRY_NOT_AUTHORITATIVE",
        "DOCUMENT_REGISTRY_OWNER_REFERENCE_MISSING",
        "DOCUMENT_REGISTRY_PATH_INVALID",
        "DOCUMENT_REGISTRY_PATH_OUTSIDE_ACRL",
        "DOCUMENT_REGISTRY_PATH_PROVENANCE_INVALID",
        "DOCUMENT_REGISTRY_PATH_NOT_TRACKED",
        "DOCUMENT_REGISTRY_FAMILY_MISMATCH",
        "AMBIGUOUS_DOCUMENT_REGISTRY_PATH_MATCH",
    }

    document_registry_reference_error_count = sum(
        1
        for item in records
        if item.get("binding_status") in document_reference_error_statuses
    )

    exact_count = counts.get("EXACT", 0)

    document_registry_path_bindings_complete = (
        strict_document_registry
        and len(records) == len(routing)
        and exact_count == len(records)
        and document_registry_reference_error_count == 0
    )

    routes_are_unambiguous = (
        exact_count == len(records)
        and ambiguous_count == 0
        and counts.get("DUPLICATE_OWNER_ID_ROUTE_BINDING", 0) == 0
        and counts.get("REGISTERED_OWNER_DIRECTORY_MISSING", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_PATH_NOT_TRACKED", 0) == 0
        and counts.get("OWNER_DIRECTORY_PACKAGE_BOUNDARY_INVALID", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_NOT_AUTHORITATIVE", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_OWNER_REFERENCE_MISSING", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_PATH_INVALID", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_PATH_OUTSIDE_ACRL", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_PATH_PROVENANCE_INVALID", 0) == 0
        and counts.get("DOCUMENT_REGISTRY_FAMILY_MISMATCH", 0) == 0
        and len(invalid) == 0
    )

    return {
        "route_count": len(records),
        "exact_registration_count": exact_count,
        "ambiguous_registration_count": ambiguous_count,
        "missing_directory_count": counts.get(
            "REGISTERED_OWNER_DIRECTORY_MISSING",
            0,
        ),
        "document_registry_path_not_tracked_count": counts.get(
            "DOCUMENT_REGISTRY_PATH_NOT_TRACKED",
            0,
        ),
        "document_registry_reference_error_count": (
            document_registry_reference_error_count
        ),
        "document_registry_path_binding_count": (
            exact_count if strict_document_registry else 0
        ),
        "document_registry_path_bindings_complete": (
            document_registry_path_bindings_complete
        ),
        "document_registry_paths_are_source_bound": (
            document_registry_path_bindings_complete
        ),
        "document_registry_status": document_registry_status,
        "document_registry_assignment_count": document_assignment_count,
        "document_registry_entries_are_authoritative": (
            document_registry_authoritative
        ),
        "duplicate_owner_id_route_count": counts.get(
            "DUPLICATE_OWNER_ID_ROUTE_BINDING",
            0,
        ),
        "invalid_route_count": len(invalid),
        "routes": sorted(
            records,
            key=lambda item: (
                str(item.get("route_key") or ""),
                str(item.get("registered_owner_id") or ""),
            ),
        ),
        "owner_directories": directory_records,
        "unregistered_owner_directories": sorted(
            str(item.get("owner_directory"))
            for item in directory_records
            if item.get("entrypoint_registration_status")
            == "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"
        ),
        "invalid_owner_directories": sorted(
            str(item.get("owner_directory"))
            for item in directory_records
            if not item.get("eligible_for_ownership")
        ),
        "route_bindings_are_unambiguous": routes_are_unambiguous,
    }


def _is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.casefold()
    environment_file = any(
        part == ".env" or part.startswith(".env.")
        for part in parts
    )
    credential_file = name in {
        ".npmrc", ".pypirc", ".netrc", ".dockerconfigjson"
    }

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
        route_status = str(
            owner.get("entrypoint_registration_status") or "UNKNOWN"
        )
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
                path = normalize_repo_path(
                    str(tracked.get("path", ""))
                )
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
                    "reason": (
                        "OWNER_REFERENCE_PATH_NOT_IN_CURRENT_GIT_INVENTORY"
                    ),
                })
                continue

            observed_sha = str(current.get("object_sha") or "")
            observed_mode = str(current.get("mode") or "")
            claimed_sha = str(tracked.get("blob_sha") or "")
            claimed_mode = str(tracked.get("mode") or "")

            if (
                claimed_sha != observed_sha
                or claimed_mode != observed_mode
            ):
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

    for path, entry in sorted(
        entries.items(),
        key=lambda pair: pair[0].casefold(),
    ):
        display_path, redacted, path_hash = _display_path(path)
        claims = claims_by_path.get(path, [])
        sha = str(entry.get("object_sha") or "")
        mode = str(entry.get("mode") or "")
        object_type = str(entry.get("object_type") or "UNKNOWN")

        sha_valid = bool(_SHA1_RE.fullmatch(sha))
        mode_valid = _GIT_LEAF_MODE_OBJECT_TYPES.get(mode) == object_type
        source_commit_valid = bool(_SHA1_RE.fullmatch(source_commit_sha))
        provenance_valid = (
            sha_valid
            and mode_valid
            and source_commit_valid
        )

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
            reason_codes.append(
                "MULTIPLE_OWNER_CLAIMS_FOR_ONE_TRACKED_PATH"
            )
            owner_candidates = sorted({
                str(item.get("owner_id"))
                for item in claims
            })

        elif len(claims) == 1:
            claim = claims[0]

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
                    "ownership_basis": (
                        "EXISTING_ACRL_OWNER_DIRECTORY_AND_CURRENT_GIT_ENTRY"
                    ),
                    "entrypoint_registration_status": claim.get(
                        "entrypoint_registration_status",
                        "UNKNOWN",
                    ),
                    "owner_source_path": owner_source_path,
                    "owner_source_blob_sha": claim.get(
                        "owner_source_blob_sha"
                    ),
                    "owner_source_mode": claim.get("owner_source_mode"),
                }

        else:
            status = "UNRESOLVED"
            owner_candidates = []

            if bool(entry.get("is_symlink")) or mode == "120000":
                reason_codes.append(
                    "SYMLINK_TARGET_NOT_FOLLOWED_OWNER_UNRESOLVED"
                )
            elif (
                bool(entry.get("is_submodule"))
                or mode == "160000"
                or object_type == "commit"
            ):
                reason_codes.append("SUBMODULE_REQUIRES_EXPLICIT_OWNER")
            elif redacted:
                reason_codes.append("SENSITIVE_PATH_OWNER_NOT_DISCLOSED")
            else:
                category = str(
                    entry.get("category") or "UNCLASSIFIED"
                ).upper()
                reason_codes.append({
                    "CODE": "NO_DECLARED_CODE_OWNER",
                    "TEST": "NO_DECLARED_TEST_OWNER",
                    "DOCUMENT": "NO_DECLARED_DOCUMENT_OWNER",
                    "CONFIG": "NO_DECLARED_CONFIGURATION_OWNER",
                    "DATA": "NO_DECLARED_DATA_OWNER",
                }.get(
                    category,
                    "NO_EXISTING_ACRL_OWNER_BOUNDARY",
                ))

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
        if (
            coverage_complete
            and resolved_count == inventory_count
            and not stale_claims
            and not provenance_errors
            and not conflicted_count
            and not unresolved_reasons
        )
        else "PARTIAL"
    )

    return {
        "status": overall_status,
        "inventory_count": inventory_count,
        "record_count": len(records),
        "inventory_coverage_complete": coverage_complete,
        "resolved_count": resolved_count,
        "unresolved_count": sum(
            1
            for item in records
            if item["ownership_status"] == "UNRESOLVED"
        ),
        "conflicted_count": conflicted_count,
        "stale_owner_reference_count": len(stale_claims),
        "invalid_provenance_count": invalid_provenance_count,
        "unresolved_reason_counts": dict(
            sorted(unresolved_reasons.items())
        ),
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
    registries = extraction["registries"]

    registry = registries["ACRL_OWNER_ROUTING"]
    document_registry = registries.get("DOCUMENT_REGISTRY")

    routing = dict(registry["entries"])
    assignment_count = int(registry["assignment_count"])
    registry_unresolved = list(registry["unresolved_entries"])
    registry_status = str(registry.get("status") or "UNKNOWN")

    discovered = _discover_owner_directories(entries)

    reconciliation = _reconcile_route_directories(
        routing,
        discovered,
        document_registry=document_registry,
        entrypoint_blob_sha=context.entrypoint_blob_sha,
    )

    owners_internal: list[dict[str, Any]] = []
    owners: list[dict[str, Any]] = []

    sources = [
        SourceReference(
            path=ENTRYPOINT_PATH,
            blob_sha=context.entrypoint_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority=(
                "EXISTING_ENTRYPOINT_ACRL_OWNER_ROUTING_AND_DOCUMENT_REGISTRY"
            ),
        )
    ]

    for directory in reconciliation["owner_directories"]:
        if not directory["eligible_for_ownership"]:
            continue

        initializer_path = str(directory["package_initializer_path"])
        initializer = entries[initializer_path]
        tracked = list(directory["tracked_files"])

        route_values = set(
            directory["entrypoint_routing_values"].values()
        )
        route_values.discard(None)

        if (
            directory["entrypoint_registration_status"] == "EXACT"
            and len(route_values) == 1
        ):
            owner_key = next(iter(route_values))
        else:
            owner_key = str(directory["directory_identity"])

        internal = {
            "family": directory["family"],
            "directory_name": directory["directory_name"],
            "directory_identity": directory["directory_identity"],
            "owner_key": owner_key,
            "owner_directory": directory["owner_directory"],
            "directory_exists_in_git_tree": (
                directory["directory_exists_in_git_tree"]
            ),
            "package_initializer_path": initializer_path,
            "package_initializer_blob_sha": (
                directory["package_initializer_blob_sha"]
            ),
            "package_initializer_mode": (
                directory["package_initializer_mode"]
            ),
            "package_boundary_status": (
                directory["package_boundary_status"]
            ),
            "entrypoint_registration_status": (
                directory["entrypoint_registration_status"]
            ),
            "entrypoint_route_names": list(
                directory["entrypoint_route_names"]
            ),
            "entrypoint_routing_values": dict(
                directory["entrypoint_routing_values"]
            ),
            "tracked_file_count": len(tracked),
            "tracked_files": tracked,
            "owner_source_path": initializer_path,
            "owner_source_blob_sha": initializer.get("object_sha"),
            "owner_source_mode": initializer.get("mode"),
            "ownership_basis": (
                "EXACT_GIT_TRACKED_ACRL_PACKAGE_DIRECTORY_AND_INITIALIZER"
            ),
        }

        owners_internal.append(internal)

        public = dict(internal)
        public["tracked_files"] = []

        for item in tracked:
            shown, redacted, digest = _display_path(
                str(item["path"])
            )
            public_item = {
                **item,
                "path": shown,
                "path_redacted": redacted,
            }
            if digest:
                public_item["path_sha256"] = digest
            public["tracked_files"].append(public_item)

        public["owner_source_path"] = _display_path(
            initializer_path
        )[0]
        owners.append(public)

        sources.append(SourceReference(
            path=_display_path(initializer_path)[0],
            blob_sha=str(initializer.get("object_sha")),
            source_commit_sha=context.source_commit_sha,
            authority=(
                "EXISTING_ACRL_PACKAGE_DIRECTORY:"
                + str(directory["directory_name"])
            ),
        ))

    inventory = _inventory_owner_reconciliation(
        entries,
        owners_internal,
        source_commit_sha=context.source_commit_sha,
        entrypoint_blob_sha=context.entrypoint_blob_sha,
    )

    route_records = reconciliation["routes"]
    route_failures = [
        item
        for item in route_records
        if item.get("binding_status") != "EXACT"
    ]

    t14 = [
        item for item in owners
        if item.get("family") == "T14"
    ]
    t14_distinct = (
        len(t14) >= 2
        and len({
            item.get("owner_directory")
            for item in t14
        }) == len(t14)
    )

    document_registry_complete = bool(
        reconciliation["document_registry_path_bindings_complete"]
    )

    structural_issues = (
        assignment_count != 1
        or registry_status != "STATIC_ENTRIES_RESOLVED"
        or bool(registry_unresolved)
        or bool(route_failures)
        or not document_registry_complete
        or bool(reconciliation["invalid_owner_directories"])
    )

    status = (
        ModuleStatus.CURRENT
        if (
            not structural_issues
            and inventory["status"] == "CURRENT"
        )
        else ModuleStatus.PARTIAL
    )

    findings = [
        (
            "The canonical EntryPoint ACRL_OWNER_ROUTING registry is "
            "the sole route source; no second route registry is maintained."
        ),
        (
            "Numbered ACRL package directories are discovered from the "
            "exact Git tree and require a valid tracked __init__.py blob."
        ),
        (
            "Production route registration is resolved only by an exact "
            "DOCUMENT_REGISTRY directory or tracked-file path with exact "
            "EntryPoint blob provenance."
        ),
        (
            "Physical package ownership and EntryPoint route registration "
            "are reported as separate relationships."
        ),
        (
            "Every tracked repository path has one explicit resolved, "
            "unresolved, or conflicted outcome; no owner is guessed."
            if inventory["inventory_coverage_complete"]
            else (
                "Inventory ownership reconciliation did not cover every "
                "tracked repository path."
            )
        ),
    ]

    if not reconciliation["document_registry_path_bindings_complete"]:
        findings.append(
            "DOCUMENT_REGISTRY path binding is incomplete or lacks exact "
            "EntryPoint provenance; production family-only guessing is "
            "not accepted."
        )

    if reconciliation["ambiguous_registration_count"]:
        findings.append(
            f"{reconciliation['ambiguous_registration_count']} registered "
            "route(s) have ambiguous physical directory matches; no "
            "candidate was selected."
        )

    if reconciliation["missing_directory_count"]:
        findings.append(
            f"{reconciliation['missing_directory_count']} registered "
            "route(s) have no matching tracked ACRL package directory."
        )

    if reconciliation["document_registry_path_not_tracked_count"]:
        findings.append(
            f"{reconciliation['document_registry_path_not_tracked_count']} "
            "Document Registry path(s) do not identify an exact tracked "
            "directory or file."
        )

    if reconciliation["unregistered_owner_directories"]:
        findings.append(
            f"{len(reconciliation['unregistered_owner_directories'])} "
            "explicit ACRL package director(ies) have no EntryPoint route; "
            "physical ownership is preserved without inventing a route."
        )

    if inventory["unresolved_count"]:
        findings.append(
            f"{inventory['unresolved_count']} tracked paths have "
            "categorized unresolved ownership; overall ownership "
            "remains PARTIAL."
        )

    if inventory["conflicted_count"]:
        findings.append(
            "Conflicting physical directory claims were detected and "
            "were not silently selected."
        )

    if inventory["stale_owner_reference_count"]:
        findings.append(
            "Stale or SHA/mode-mismatched owner references were detected."
        )

    if inventory["invalid_provenance_count"]:
        findings.append(
            "One or more tracked Git entries have invalid SHA, mode, "
            "object-type, or source-commit provenance."
        )

    if registry_unresolved:
        findings.append(
            "The canonical EntryPoint extractor preserved unresolved "
            "dynamic registry entries."
        )

    if reconciliation["invalid_route_count"]:
        findings.append(
            "One or more canonical route records have invalid identities "
            "or structure."
        )

    route_data = {
        "status": (
            "CURRENT"
            if (
                reconciliation["route_bindings_are_unambiguous"]
                and document_registry_complete
            )
            else "PARTIAL"
        ),
        "route_count": reconciliation["route_count"],
        "exact_registration_count": (
            reconciliation["exact_registration_count"]
        ),
        "ambiguous_registration_count": (
            reconciliation["ambiguous_registration_count"]
        ),
        "missing_directory_count": (
            reconciliation["missing_directory_count"]
        ),
        "document_registry_path_not_tracked_count": (
            reconciliation["document_registry_path_not_tracked_count"]
        ),
        "document_registry_reference_error_count": (
            reconciliation["document_registry_reference_error_count"]
        ),
        "document_registry_path_binding_count": (
            reconciliation["document_registry_path_binding_count"]
        ),
        "document_registry_path_bindings_complete": (
            document_registry_complete
        ),
        "document_registry_paths_are_source_bound": (
            reconciliation["document_registry_paths_are_source_bound"]
        ),
        "document_registry_status": (
            reconciliation["document_registry_status"]
        ),
        "document_registry_assignment_count": (
            reconciliation["document_registry_assignment_count"]
        ),
        "document_registry_entries_are_authoritative": (
            reconciliation["document_registry_entries_are_authoritative"]
        ),
        "duplicate_owner_id_route_count": (
            reconciliation["duplicate_owner_id_route_count"]
        ),
        "invalid_route_count": reconciliation["invalid_route_count"],
        "routes": route_records,
        "unregistered_owner_directories": (
            reconciliation["unregistered_owner_directories"]
        ),
        "invalid_owner_directories": (
            reconciliation["invalid_owner_directories"]
        ),
        "no_ambiguous_directory_was_selected": True,
        "no_family_only_production_binding": strict_document_registry if (
            strict_document_registry := document_registry is not None
        ) else False,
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
            "dynamic_expressions_executed": (
                extraction.get("dynamic_expressions_executed") is True
            ),
            "canonical_parser_reused": True,
            "document_registry_status": (
                reconciliation["document_registry_status"]
            ),
            "document_registry_assignment_count": (
                reconciliation["document_registry_assignment_count"]
            ),
            "document_registry_entries_are_authoritative": (
                reconciliation["document_registry_entries_are_authoritative"]
            ),
            "document_registry_path_bindings_complete": (
                document_registry_complete
            ),
            "document_registry_reference_error_count": (
                reconciliation["document_registry_reference_error_count"]
            ),
        },
        "routing_assignment_count": assignment_count,
        "routing_registry_static": (
            registry_status == "STATIC_ENTRIES_RESOLVED"
        ),
        "required_owner_count": len(route_records),
        "registered_route_count": len(route_records),
        "discovered_owner_directory_count": len(discovered),
        "valid_physical_owner_directory_count": len(owners),
        "exact_entrypoint_registrations": (
            reconciliation["exact_registration_count"]
        ),
        "ambiguous_entrypoint_registrations": (
            reconciliation["ambiguous_registration_count"]
        ),
        "missing_entrypoint_owner_directories": (
            reconciliation["missing_directory_count"]
        ),
        "document_registry_path_not_tracked_count": (
            reconciliation["document_registry_path_not_tracked_count"]
        ),
        "document_registry_reference_error_count": (
            reconciliation["document_registry_reference_error_count"]
        ),
        "document_registry_path_bindings_complete": (
            document_registry_complete
        ),
        "unregistered_owner_directory_count": len(
            reconciliation["unregistered_owner_directories"]
        ),
        "entrypoint_route_directory_reconciliation": route_data,
        "owners": owners,
        "inventory_reconciliation": inventory,
        "missing_owner_directories": [
            item.get("registered_owner_id")
            for item in route_records
            if item.get("binding_status")
            == "REGISTERED_OWNER_DIRECTORY_MISSING"
        ],
        "missing_or_mismatched_routing_keys": [
            item.get("route_key")
            for item in route_failures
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
            "source_snapshot_fingerprint": (
                context.source_snapshot_fingerprint
            ),
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "route_registry_fingerprint": {
                "assignment_count": assignment_count,
                "static_route_count": len(routing),
                "registry_status": registry_status,
                "unresolved_count": len(registry_unresolved),
            },
            "document_registry_fingerprint": {
                "status": reconciliation["document_registry_status"],
                "assignment_count": (
                    reconciliation["document_registry_assignment_count"]
                ),
                "path_bindings_complete": document_registry_complete,
                "reference_error_count": (
                    reconciliation["document_registry_reference_error_count"]
                ),
            },
            "tracked_entry_count": len(context.tracked_entries),
            "discovered_owner_directory_count": len(discovered),
            "route_directory_status": route_data["status"],
        },
        metrics={
            "registered_route_count": len(route_records),
            "exact_entrypoint_registrations": (
                reconciliation["exact_registration_count"]
            ),
            "ambiguous_entrypoint_registrations": (
                reconciliation["ambiguous_registration_count"]
            ),
            "missing_entrypoint_owner_directories": (
                reconciliation["missing_directory_count"]
            ),
            "document_registry_path_not_tracked_count": (
                reconciliation["document_registry_path_not_tracked_count"]
            ),
            "document_registry_reference_error_count": (
                reconciliation["document_registry_reference_error_count"]
            ),
            "document_registry_path_binding_count": (
                reconciliation["document_registry_path_binding_count"]
            ),
            "document_registry_path_bindings_complete": (
                document_registry_complete
            ),
            "required_owner_count": len(route_records),
            "discovered_owner_directory_count": len(discovered),
            "existing_owner_directories": len(owners),
            "unregistered_owner_directory_count": len(
                reconciliation["unregistered_owner_directories"]
            ),
            "tracked_path_count": inventory["inventory_count"],
            "tracked_paths_with_explicit_outcome": inventory["record_count"],
            "resolved_path_count": inventory["resolved_count"],
            "unresolved_path_count": inventory["unresolved_count"],
            "conflicted_path_count": inventory["conflicted_count"],
            "stale_owner_reference_count": (
                inventory["stale_owner_reference_count"]
            ),
            "invalid_git_provenance_count": (
                inventory["invalid_provenance_count"]
            ),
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
