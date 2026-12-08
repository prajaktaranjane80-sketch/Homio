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

# These route keys are declared in the canonical EntryPoint routing owner.
# Owners without route keys remain discoverable through their existing,
# explicit ACRL owner directory and are not assigned invented route keys.
EXPECTED_ROUTE_KEYS = {
    "acrl_t07": ("bootstrap",),
    "acrl_t14": ("resume_and_repository_context",),
    "acrl_t16": ("repository_discovery_and_snapshot",),
    "acrl_t17": ("change_impact_and_dependencies",),
    "acrl_t19": ("test_selection_and_failure_diagnosis",),
    "acrl_t20": ("repair_and_patch_verification",),
    "acrl_t21": ("git_repository_coordination",),
    "acrl_t23": ("evidence_identity_and_resolution",),
    "acrl_t24": ("cross_chat_continuity_and_recovery",),
    "acrl_t25": ("context_token_and_work_budget",),
    "acrl_t28": ("conflict_reconciliation",),
    "acrl_t29": ("human_decision_boundary",),
    "acrl_t30": ("completion_proof_and_handoff",),
}

OWNER_SPECS = (
    ("T02", "T02_Architecture_Lock", "acrl_t02"),
    ("T05", "T05_Dependency_Authority_Map", "acrl_t05"),
    ("T07", "T07_New_Chat_Bootstrap", "acrl_t07"),
    ("T09", "T09_State_Fingerprint", "acrl_t09"),
    ("T10", "T10_Drift_Detection", "acrl_t10"),
    ("T14", "T14_Repository_Intelligence_Context", "acrl_t14"),
    ("T14", "T14_Full_Regression", "acrl_t14_full_regression"),
    ("T16", "T16_Repository_Intelligence_File_Discovery", "acrl_t16"),
    ("T17", "T17_Change_Impact_Dependency_Analysis", "acrl_t17"),
    ("T19", "T19_Intelligent_Test_Selection_Failure_Diagnosis", "acrl_t19"),
    ("T20", "T20_Autonomous_Repair_Patch_Verification", "acrl_t20"),
    ("T21", "T21_Git_Repository_Read_Write_Coordination", "acrl_t21"),
    ("T23", "T23_Reference_Evidence_Resolution_Engine", "acrl_t23"),
    ("T24", "T24_Cross_Chat_Continuity_Recovery_Engine", "acrl_t24"),
    ("T25", "T25_Context_Token_Work_Budget_Manager", "acrl_t25"),
    ("T28", "T28_Conflict_Resolution_Reconciliation_Engine", "acrl_t28"),
    ("T29", "T29_Human_Decision_Boundary_Controller", "acrl_t29"),
    ("T30", "T30_Autonomous_Completion_Handoff_Engine", "acrl_t30"),
)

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
    """Use the existing Atlas safe AST extractor as the sole registry parser."""
    extractor = _canonical_registry_extractor()
    result = extractor(context)
    if not isinstance(result, Mapping):
        raise ValueError("The canonical registry extractor returned a non-mapping result")
    if result.get("source_blob_sha") != context.entrypoint_blob_sha:
        raise ValueError("Registry extraction is not bound to the exact EntryPoint blob")
    registries = result.get("registries")
    registry = registries.get("ACRL_OWNER_ROUTING") if isinstance(registries, Mapping) else None
    if not isinstance(registry, Mapping):
        raise ValueError("Canonical extraction omitted ACRL_OWNER_ROUTING")
    entries = registry.get("entries")
    if not isinstance(entries, Mapping):
        raise ValueError("Canonical ACRL_OWNER_ROUTING entries are not a mapping")
    if not isinstance(registry.get("assignment_count"), int):
        raise ValueError("Canonical ACRL_OWNER_ROUTING assignment count is missing")
    return result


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
        mode_valid = bool(mode)
        provenance_valid = sha_valid and mode_valid and bool(_SHA1_RE.fullmatch(source_commit_sha))
        reason_codes: list[str] = []
        owner_record: dict[str, Any] | None = None

        if not provenance_valid:
            invalid_provenance_count += 1
            reason_codes.append("MISSING_OR_INVALID_EXACT_GIT_PROVENANCE")

        if len(claims) > 1:
            status = "CONFLICTED"
            conflicted_count += 1
            reason_codes.append("MULTIPLE_OWNER_CLAIMS_FOR_ONE_TRACKED_PATH")
            owner_candidates = sorted({str(item.get("owner_id")) for item in claims})
        elif len(claims) == 1:
            claim = claims[0]
            route_status = str(claim.get("entrypoint_registration_status") or "UNKNOWN")
            if route_status not in {"EXACT", "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"}:
                status = "UNRESOLVED"
                reason_codes.append("OWNER_ROUTE_NOT_EXACT")
                owner_candidates = [str(claim.get("owner_id"))]
            elif not provenance_valid:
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
                    "entrypoint_registration_status": route_status,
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
    """Reconcile existing ACRL owner directories against one exact Git snapshot."""
    entries: dict[str, Mapping[str, Any]] = {}
    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in entries:
            raise ValueError(f"Duplicate tracked repository path: {path}")
        entries[path] = item

    # The canonical T16 AST extractor is the only EntryPoint registry parser.
    # It preserves safe literal entries alongside dynamic/ambiguous siblings.
    registry_extraction = _load_registry_extraction(context)
    registry_payload = registry_extraction["registries"]["ACRL_OWNER_ROUTING"]
    routing = dict(registry_payload["entries"])
    assignment_count = int(registry_payload["assignment_count"])
    registry_unresolved = list(registry_payload.get("unresolved_entries", []))
    registry_status = str(registry_payload.get("status") or "UNKNOWN")

    owners: list[dict[str, Any]] = []
    owners_internal: list[dict[str, Any]] = []
    missing_dirs: list[str] = []
    routing_mismatches: list[str] = []
    source_refs = [
        SourceReference(
            path=ENTRYPOINT_PATH,
            blob_sha=context.entrypoint_blob_sha,
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_ENTRYPOINT_ACRL_OWNER_ROUTING_REGISTRY",
        )
    ]

    for family, folder, owner_key in OWNER_SPECS:
        owner_directory = f"{ACRL_ROOT}/{folder}"
        prefix = owner_directory + "/"
        owned = sorted(path for path in entries if path.startswith(prefix))
        exists = bool(owned)
        route_names = EXPECTED_ROUTE_KEYS.get(owner_key, ())
        observed_routes = {
            route_name: routing.get(route_name)
            for route_name in route_names
            if route_name in routing
        }
        exact_registration = bool(route_names) and all(
            observed_routes.get(route_name) == owner_key
            for route_name in route_names
        )
        if exact_registration:
            registration_status = "EXACT"
        elif route_names and not observed_routes:
            registration_status = "MISSING"
        elif route_names:
            registration_status = "MISMATCH"
        else:
            registration_status = "NOT_DECLARED_BY_ACRL_OWNER_ROUTING"

        if exists and exact_registration:
            ownership_claim = "EXACT_DIRECTORY_AND_ENTRYPOINT_ROUTE_MATCH"
        elif exists and not route_names:
            ownership_claim = "TRACKED_OWNER_DIRECTORY_WITHOUT_ROUTE_REQUIREMENT"
        else:
            ownership_claim = "PARTIAL_OR_UNKNOWN"

        regular_owned = [
            path for path in owned
            if str(entries[path].get("mode", "")) in {"100644", "100755"}
            and str(entries[path].get("object_type", "blob")) == "blob"
        ]
        owner_source_path = regular_owned[0] if regular_owned else None
        owner_source_blob_sha = (
            str(entries[owner_source_path].get("object_sha"))
            if owner_source_path else None
        )
        owner_source_mode = (
            str(entries[owner_source_path].get("mode"))
            if owner_source_path else None
        )

        record = {
            "family": family,
            "owner_key": owner_key,
            "owner_directory": owner_directory,
            "directory_exists_in_git_tree": exists,
            "entrypoint_registration_status": registration_status,
            "entrypoint_route_names": list(route_names),
            "entrypoint_routing_values": observed_routes,
            "tracked_file_count": len(owned),
            "tracked_files": [
                {
                    "path": path,
                    "blob_sha": entries[path].get("object_sha"),
                    "mode": entries[path].get("mode"),
                }
                for path in owned
            ],
            "owner_source_path": owner_source_path,
            "owner_source_blob_sha": owner_source_blob_sha,
            "owner_source_mode": owner_source_mode,
            "ownership_claim": ownership_claim,
        }
        owners_internal.append(record)
        public_record = dict(record)
        public_record["tracked_files"] = []
        for tracked_file in record["tracked_files"]:
            public_path, path_redacted, path_hash = _display_path(
                str(tracked_file["path"])
            )
            public_file = {
                **tracked_file,
                "path": public_path,
                "path_redacted": path_redacted,
            }
            if path_hash:
                public_file["path_sha256"] = path_hash
            public_record["tracked_files"].append(public_file)
        if isinstance(owner_source_path, str):
            public_record["owner_source_path"] = _display_path(owner_source_path)[0]
        owners.append(public_record)

        if not exists:
            missing_dirs.append(owner_directory)
        if route_names and not exact_registration:
            routing_mismatches.append(owner_key)
        if owner_source_path:
            source_refs.append(
                SourceReference(
                    path=_display_path(owner_source_path)[0],
                    blob_sha=owner_source_blob_sha,
                    source_commit_sha=context.source_commit_sha,
                    authority=f"EXISTING_ACRL_OWNER_DIRECTORY:{owner_key}",
                )
            )

    t14 = [item for item in owners if item["family"] == "T14"]
    t14_distinct = (
        len(t14) == 2
        and t14[0]["owner_directory"] != t14[1]["owner_directory"]
        and t14[0]["owner_key"] != t14[1]["owner_key"]
    )

    inventory_reconciliation = _inventory_owner_reconciliation(
        entries,
        owners_internal,
        source_commit_sha=context.source_commit_sha,
        entrypoint_blob_sha=context.entrypoint_blob_sha,
    )

    structural_issues = (
        assignment_count != 1
        or registry_status != "STATIC_ENTRIES_RESOLVED"
        or bool(registry_unresolved)
        or bool(missing_dirs)
        or bool(routing_mismatches)
        or not t14_distinct
    )
    ownership_status = (
        ModuleStatus.CURRENT
        if not structural_issues and inventory_reconciliation["status"] == "CURRENT"
        else ModuleStatus.PARTIAL
    )

    findings = [
        "Existing ACRL owner directories were reconciled against the exact Git tree and canonical safe EntryPoint registry extraction.",
        (
            "Every tracked path has exactly one explicit resolved, unresolved, or conflicted outcome; no owner is guessed."
            if inventory_reconciliation["inventory_coverage_complete"]
            else "Inventory ownership reconciliation did not cover every tracked path."
        ),
    ]
    if inventory_reconciliation["unresolved_count"]:
        findings.append(
            f"{inventory_reconciliation['unresolved_count']} tracked paths have categorized unresolved ownership; overall ownership remains PARTIAL."
        )
    if inventory_reconciliation["conflicted_count"]:
        findings.append("Conflicting owner claims were detected and were not silently selected.")
    if inventory_reconciliation["stale_owner_reference_count"]:
        findings.append("Stale or SHA/mode-mismatched owner references were detected.")
    if registry_unresolved:
        findings.append("The canonical EntryPoint extractor preserved static routes and retained unresolved dynamic registry entries.")

    data = {
        "owner_registry_owner": ENTRYPOINT_PATH,
        "entrypoint_blob_sha": context.entrypoint_blob_sha,
        "registry_extraction": {
            "source_path": registry_extraction.get("source_path"),
            "source_blob_sha": registry_extraction.get("source_blob_sha"),
            "extraction_method": registry_extraction.get("extraction_method"),
            "status": registry_status,
            "assignment_count": assignment_count,
            "static_route_count": len(routing),
            "unresolved_entries": registry_unresolved,
            "dynamic_expressions_executed": registry_extraction.get("dynamic_expressions_executed") is True,
            "canonical_parser_reused": True,
        },
        "routing_assignment_count": assignment_count,
        "routing_registry_static": registry_status == "STATIC_ENTRIES_RESOLVED",
        "required_owner_count": len(OWNER_SPECS),
        "entrypoint_route_keys_expected_by_this_adapter": EXPECTED_ROUTE_KEYS,
        "owners": owners,
        "inventory_reconciliation": inventory_reconciliation,
        "missing_owner_directories": missing_dirs,
        "missing_or_mismatched_routing_keys": routing_mismatches,
        "t14_context_and_full_regression_distinct": t14_distinct,
        "no_owner_registry_created": True,
    }

    return make_module_result(
        "ownership_intelligence",
        ownership_status,
        records=(data,),
        findings=findings,
        sources=tuple(source_refs),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "owner_specs": OWNER_SPECS,
            "registry_extraction_status": registry_status,
            "registry_static_route_count": len(routing),
            "tracked_entry_count": len(context.tracked_entries),
        },
        metrics={
            "required_owner_count": len(OWNER_SPECS),
            "existing_owner_directories": len(owners) - len(missing_dirs),
            "exact_entrypoint_registrations": len(OWNER_SPECS) - len(routing_mismatches),
            "tracked_path_count": inventory_reconciliation["inventory_count"],
            "tracked_paths_with_explicit_outcome": inventory_reconciliation["record_count"],
            "resolved_path_count": inventory_reconciliation["resolved_count"],
            "unresolved_path_count": inventory_reconciliation["unresolved_count"],
            "conflicted_path_count": inventory_reconciliation["conflicted_count"],
            "stale_owner_reference_count": inventory_reconciliation["stale_owner_reference_count"],
            "invalid_git_provenance_count": inventory_reconciliation["invalid_provenance_count"],
        },
    )


__all__ = [
    "EXPECTED_ROUTE_KEYS",
    "OWNER_SPECS",
    "_canonical_registry_extractor",
    "_inventory_owner_reconciliation",
    "build_ownership_intelligence",
]
