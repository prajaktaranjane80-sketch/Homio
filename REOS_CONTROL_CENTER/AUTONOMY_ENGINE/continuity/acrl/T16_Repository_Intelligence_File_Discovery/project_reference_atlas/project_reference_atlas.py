#!/usr/bin/env python3
"""Compose the source-bound HOMIO / REOS Project Reference Atlas.

This file is an orchestrator, not a second repository scanner. T16 supplies
the single repository snapshot; the other adapters consume that shared
context and return the common ModuleResult contract.

The generator never updates state.json, performs Git writes, publishes files
inside the checkout, or grants project execution authority.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from intelligence.architecture_intelligence import (
    build_architecture_intelligence,
)
from intelligence.change_impact_intelligence import (
    build_change_impact_intelligence,
)
from intelligence.ci_intelligence import build_ci_intelligence
from intelligence.contract_intelligence import build_contract_intelligence
from intelligence.contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
    AtlasContext,
    AtlasStatus,
    ModuleResult,
    ModuleStatus,
    make_module_result,
    sha256_json,
)
from intelligence.continuity_intelligence import (
    build_continuity_intelligence,
)
from intelligence.dependency_intelligence import (
    build_dependency_intelligence,
)
from intelligence.delivery_verification import (
    build_delivery_verification,
)
from intelligence.evidence_intelligence import (
    build_evidence_intelligence,
)
from intelligence.integrity_validation import (
    atlas_fingerprint,
    build_integrity_validation,
)
from intelligence.ownership_intelligence import (
    build_ownership_intelligence,
)
from intelligence.quality_intelligence import (
    build_quality_intelligence,
)
from intelligence.repository_intelligence import (
    build_repository_context,
)
from intelligence.research_intelligence import (
    build_research_intelligence,
)
from intelligence.test_intelligence import (
    build_test_intelligence,
)

SOURCE_BRANCH = "reos-development"
ATLAS_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
)
STATE_RELATIVE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_RELATIVE_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
PLAN_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/architecture/"
    "PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
)
GENERATION_PLAN_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan"
)
SCHEMA_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
)
GENERATOR_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "project_reference_atlas/project_reference_atlas.py"
)

SENSITIVE_PARTS = {
    ".env",
    ".env.local",
    ".env.production",
    "secrets",
    "secret",
    "credentials",
    "credential",
    "private",
    "token-store",
    "id_rsa",
    "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".secret"}

MAX_OUTPUT_BYTES = 100_000_000


class AtlasGenerationError(RuntimeError):
    """The Atlas cannot be safely generated from the supplied source."""


def _is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    name = PurePosixPath(path).name.casefold()

    return (
        bool(parts & SENSITIVE_PARTS)
        or name in SENSITIVE_PARTS
        or any(name.endswith(suffix) for suffix in SENSITIVE_SUFFIXES)
    )


def _entry_map(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for entry in context.tracked_entries:
        path = str(entry.get("path", ""))
        if not path:
            raise AtlasGenerationError(
                "A tracked Git entry has no repository-relative path."
            )

        if path in result:
            raise AtlasGenerationError(
                f"Duplicate path in the canonical Git tree: {path}"
            )

        result[path] = entry

    return result


def _public_inventory(
    context: AtlasContext,
    repository_result: ModuleResult,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Publish complete inventory while redacting sensitive path names."""
    source_records = list(repository_result.records)
    if len(source_records) != len(context.tracked_entries):
        raise AtlasGenerationError(
            "Repository adapter inventory count differs from AtlasContext."
        )

    public_entries: list[dict[str, Any]] = []
    redacted_count = 0
    categories: Counter[str] = Counter()
    source_kinds: Counter[str] = Counter()
    authorities: Counter[str] = Counter()

    for source in source_records:
        path = str(source.get("path", ""))
        if not path:
            raise AtlasGenerationError(
                "Repository adapter returned an inventory record without path."
            )

        item = dict(source)
        sensitive = _is_sensitive_path(path)

        if sensitive:
            redacted_count += 1
            path_digest = hashlib.sha256(
                path.encode("utf-8")
            ).hexdigest()[:20]
            item["path"] = f"REDACTED/SENSITIVE/{path_digest}"
            item["sensitive_path_redacted"] = True
            item["owner"] = {
                "status": "UNKNOWN",
                "owner_id": None,
                "source_path": None,
                "source_blob_sha": None,
            }
            item["domains"] = []
        else:
            item["sensitive_path_redacted"] = False

        category = str(item.get("category", "UNCLASSIFIED"))
        source_kind = str(item.get("source_kind", "UNKNOWN"))
        authority = str(item.get("authority_classification", "UNKNOWN"))

        categories[category] += 1
        source_kinds[source_kind] += 1
        authorities[authority] += 1

        public_entries.append(item)

    public_entries.sort(
        key=lambda item: str(item["path"]).casefold()
    )

    indexes = {
        "by_category": dict(sorted(categories.items())),
        "by_source_kind": dict(sorted(source_kinds.items())),
        "by_authority": dict(sorted(authorities.items())),
        "sensitive_path_records_redacted": redacted_count,
        "owner_resolution": (
            "RECONCILED_BY_OWNERSHIP_INTELLIGENCE_MODULE"
        ),
    }

    return public_entries, indexes


def _module_data(result: ModuleResult) -> dict[str, Any]:
    if not result.records:
        return {}
    return dict(result.records[0])


def _module_status(results: list[ModuleResult]) -> str:
    if any(item.status is ModuleStatus.FAILED for item in results):
        return AtlasStatus.BLOCKED.value

    if all(item.status is ModuleStatus.CURRENT for item in results):
        return AtlasStatus.CURRENT.value

    return AtlasStatus.PARTIAL.value


def _source_file_entry(
    entries: Mapping[str, Mapping[str, Any]],
    path: str,
) -> Mapping[str, Any] | None:
    return entries.get(path)


def _verify_live_remote_tip(
    context: AtlasContext,
) -> None:
    """Reject generation if the checked-out branch is no longer the live tip."""
    result = subprocess.run(
        [
            "git",
            "ls-remote",
            "origin",
            f"refs/heads/{SOURCE_BRANCH}",
        ],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        timeout=30,
    )

    if result.returncode != 0:
        raise AtlasGenerationError(
            "Unable to verify the live canonical branch tip."
        )

    matches = [
        line.split()[0]
        for line in result.stdout.splitlines()
        if line.split()
    ]

    if len(matches) != 1 or matches[0] != context.branch_tip_sha:
        raise AtlasGenerationError(
            "The live reos-development HEAD changed or could not be "
            "uniquely resolved during Atlas generation."
        )


def _build_module_results(
    context: AtlasContext,
    repository_result: ModuleResult,
) -> list[ModuleResult]:
    """Run all adapters once in the approved dependency order."""
    results: list[ModuleResult] = [repository_result]

    ownership = build_ownership_intelligence(context)
    results.append(ownership)

    architecture = build_architecture_intelligence(
        context,
        ownership_result=ownership,
    )
    results.append(architecture)

    dependency = build_dependency_intelligence(context)
    results.append(dependency)

    contracts = build_contract_intelligence(context)
    results.append(contracts)

    # T19 is called only if real T03/T12/T17 objects are provided by an
    # explicitly validated runtime composition. Atlas generation itself does
    # not synthesize execution, recovery or impact reports.
    tests = build_test_intelligence(context)
    results.append(tests)

    ci = build_ci_intelligence(context)
    results.append(ci)

    research = build_research_intelligence(context)
    results.append(research)

    change_impact = build_change_impact_intelligence(context)
    results.append(change_impact)

    architecture_data = _module_data(architecture)
    requirements_data = architecture_data.get("requirements", {})
    requirement_records: list[Mapping[str, Any]] = []

    if isinstance(requirements_data, Mapping):
        for group in ("business", "technical"):
            group_records = requirements_data.get(group, [])
            if isinstance(group_records, list):
                requirement_records.extend(
                    item for item in group_records
                    if isinstance(item, Mapping)
                )

    evidence = build_evidence_intelligence(
        context,
        requirements=requirement_records,
    )
    results.append(evidence)

    continuity = build_continuity_intelligence(context)
    results.append(continuity)

    delivery = build_delivery_verification(context)
    results.append(delivery)

    quality = build_quality_intelligence(context)
    results.append(quality)

    return results


def build_atlas_from_context(
    context: AtlasContext,
    repository_result: ModuleResult | None = None,
) -> dict[str, Any]:
    """Compose the deterministic Atlas from one already-built T16 context."""
    context.validate()

    if repository_result is None:
        repository_result = make_module_result(
            "repository_intelligence",
            ModuleStatus.CURRENT,
            records=context.tracked_entries,
            findings=(
                "Repository inventory supplied by the caller's validated AtlasContext.",
            ),
            input_payload={
                "source_commit_sha": context.source_commit_sha,
                "source_tree_sha": context.source_tree_sha,
            },
            metrics={
                "tracked_entry_count": len(context.tracked_entries),
                "t16_snapshot_reused": True,
            },
        )

    if repository_result.module != "repository_intelligence":
        raise AtlasGenerationError(
            "The initial ModuleResult must belong to repository_intelligence."
        )

    repository_result.validate()

    entries = _entry_map(context)
    results = _build_module_results(context, repository_result)

    public_inventory, indexes = _public_inventory(
        context,
        repository_result,
    )

    ownership_data = _module_data(
        next(item for item in results if item.module == "ownership_intelligence")
    )
    architecture_data = _module_data(
        next(item for item in results if item.module == "architecture_intelligence")
    )
    dependency_data = _module_data(
        next(item for item in results if item.module == "dependency_intelligence")
    )
    test_data = _module_data(
        next(item for item in results if item.module == "test_intelligence")
    )
    ci_data = _module_data(
        next(item for item in results if item.module == "ci_intelligence")
    )

    plan_entry = _source_file_entry(entries, PLAN_RELATIVE_PATH)
    generation_plan_entry = _source_file_entry(
        entries,
        GENERATION_PLAN_RELATIVE_PATH,
    )
    schema_entry = _source_file_entry(entries, SCHEMA_RELATIVE_PATH)
    generator_entry = _source_file_entry(
        entries,
        GENERATOR_RELATIVE_PATH,
    )

    if plan_entry is None or generation_plan_entry is None:
        raise AtlasGenerationError(
            "Both approved Atlas implementation plans must be in the source snapshot."
        )

    if schema_entry is None:
        raise AtlasGenerationError(
            "The canonical Atlas JSON schema is missing from the source snapshot."
        )

    if generator_entry is None:
        raise AtlasGenerationError(
            "The Atlas generator is missing from the source snapshot."
        )

    dependency_graph = dependency_data.get("dependency_graph", {})
    static_imports = (
        dependency_graph.get("resolved_static_import_edges", [])
        if isinstance(dependency_graph, Mapping)
        else []
    )

    reverse_imports: dict[str, list[str]] = {}
    for item in static_imports:
        if not isinstance(item, Mapping):
            continue
        target = item.get("target_path")
        source = item.get("source_path")
        if isinstance(target, str) and isinstance(source, str):
            reverse_imports.setdefault(target, []).append(source)

    reverse_edges = [
        {
            "target_path": path,
            "imported_by": sorted(set(sources), key=str.casefold),
        }
        for path, sources in sorted(
            reverse_imports.items(),
            key=lambda pair: pair[0].casefold(),
        )
    ]

    state_entry = entries.get(STATE_RELATIVE_PATH)
    entrypoint_entry = entries.get(ENTRYPOINT_RELATIVE_PATH)
    if state_entry is None or entrypoint_entry is None:
        raise AtlasGenerationError(
            "Canonical state.json or AI_AGENT_ENTRYPOINT.py is missing."
        )

    module_dicts = [
        item.to_dict()
        for item in results
    ]

    module_statuses = {
        item.module: item.status.value
        for item in results
    }

    source_status = _module_status(results)

    atlas: dict[str, Any] = {
        "atlas_schema_version": ATLAS_SCHEMA_VERSION,
        "status": source_status,
        "repository": REPOSITORY_FULL_NAME,
        "source_baseline": {
            "repository": REPOSITORY_FULL_NAME,
            "source_branch": SOURCE_BRANCH,
            "branch_tip_sha": context.branch_tip_sha,
            "source_commit_sha": context.source_commit_sha,
            "source_tree_sha": context.source_tree_sha,
            "state_json_path": STATE_RELATIVE_PATH,
            "state_json_blob_sha": context.state_blob_sha,
            "entrypoint_path": ENTRYPOINT_RELATIVE_PATH,
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "atlas_schema_path": SCHEMA_RELATIVE_PATH,
            "atlas_schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_path": PLAN_RELATIVE_PATH,
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_path": GENERATION_PLAN_RELATIVE_PATH,
            "generation_plan_blob_sha": generation_plan_entry.get("object_sha"),
            "publication_branch": SOURCE_BRANCH,
            "reference_path": ATLAS_RELATIVE_PATH,
        },
        "authority_model": {
            "atlas_role": "DERIVED_TECHNICAL_REFERENCE_ONLY",
            "execution_authority": False,
            "task_state_authority": False,
            "approval_authority": False,
            "evidence_authority": False,
            "state_json_is_sole_task_status_authority": True,
            "github_is_canonical_code_and_history_source": True,
            "acrl_is_continuity_and_recovery_boundary_only": True,
        },
        "coverage": {
            "tracked_entry_count": len(context.tracked_entries),
            "inventory_entry_count": len(public_inventory),
            "inventory_complete": True,
            "t16_classified_entry_count": len(context.t16_metadata),
            "t16_coverage_is_not_used_as_git_inventory_coverage": True,
            "semantic_coverage": "PARTIAL_BY_DESIGN",
            "runtime_relationships_proven": False,
            "all_repository_code_semantics_proven": False,
        },
        "inventory": {
            "source": (
                "git ls-tree -r -z --full-tree "
                + context.source_commit_sha
            ),
            "entries": public_inventory,
            "indexes": indexes,
        },
        "architecture": {
            "approved_architecture": architecture_data.get(
                "architecture",
                {},
            ).get("approved_architecture", []),
            "tracked_architecture_documents": architecture_data.get(
                "architecture",
                {},
            ).get("tracked_architecture_documents", []),
            "ownership_reconciliation": ownership_data,
            "requirements": architecture_data.get("requirements", {}),
            "documentation_references": architecture_data.get(
                "documentation_references",
                {},
            ),
            "quality_policy_owner": ENTRYPOINT_RELATIVE_PATH,
        },
        "relationships": {
            "static_imports": static_imports,
            "reverse_static_imports": reverse_edges,
            "test_inventory": test_data.get("inventory", {}),
            "test_selection": test_data.get("selection", {}),
            "ci_inventory": ci_data.get("workflow_inventory", {}),
            "ci_run_evidence": ci_data.get("run_evidence", {}),
            "change_impact": _module_data(
                next(
                    item for item in results
                    if item.module == "change_impact_intelligence"
                )
            ),
            "test_to_source_links_are_static_only": True,
        },
        "modules": module_dicts,
        "provenance": {
            "generator_version": ATLAS_SCHEMA_VERSION,
            "generator_path": GENERATOR_RELATIVE_PATH,
            "generator_blob_sha": generator_entry.get("object_sha"),
            "schema_path": SCHEMA_RELATIVE_PATH,
            "schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_blob_sha": generation_plan_entry.get("object_sha"),
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16": {
                "status": "AVAILABLE",
                "fingerprint": getattr(
                    context.t16_snapshot,
                    "fingerprint",
                    None,
                ),
                "metadata_count": len(context.t16_metadata),
                "single_repository_snapshot_reused": True,
            },
            "module_statuses": module_statuses,
            "module_errors": {
                item.module: list(item.errors)
                for item in results
                if item.errors
            },
            "no_full_repository_source_copied": True,
            "sensitive_path_names_redacted": True,
            "secret_values_copied": False,
        },
        "known_limitations": [
            "The inventory is complete for the exact source commit's Git-tracked entries.",
            "The derived Atlas output itself is not included in its own source inventory.",
            "T16 exclusions affect semantic classification only; they do not redefine Git inventory completeness.",
            "Static import edges are not a runtime call graph.",
            "Static test imports are not proof of executed tests or test coverage.",
            "Workflow text parsing is not proof of Actions runtime behavior.",
            "External service availability and production credentials are not inspected.",
            "T19 is not invoked without real T03, T12 and T17 owner inputs.",
            "ResearchCache is not trusted without an explicitly supplied and validated existing cache path.",
            "T23 evidence resolution is not claimed without real request, references, registry and store inputs.",
            "T07, T14 and T24 results are not fabricated when actual bootstrap and continuity inputs are absent.",
            "Saved-file delivery is not VERIFIED without exact connected-GitHub readback content and blob SHA.",
            "Static quality-policy presence is not proof of actual ChatGPT behavior or new-chat retrieval.",
            "state.json remains the sole task-status authority; the Atlas never updates state or advances a gate.",
        ],
    }

    # Integrity metadata is separate from the ordinary module list so the
    # fingerprint can exclude its own result and remain deterministic.
    integrity_result = build_integrity_validation(
        context,
        atlas,
    )
    atlas["integrity_validation"] = integrity_result.to_dict()
    atlas["status"] = (
        AtlasStatus.INVALID.value
        if integrity_result.status is ModuleStatus.FAILED
        else source_status
    )
    atlas["integrity"] = {
        "algorithm": "sha256",
        "sha256": atlas_fingerprint(atlas),
    }

    final_bytes = json.dumps(
        atlas,
        sort_keys=True,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")

    if len(final_bytes) > MAX_OUTPUT_BYTES:
        raise AtlasGenerationError(
            "Generated Atlas exceeds the configured output size limit."
        )

    return atlas


def build_atlas(
    repository_root: Path | str,
    *,
    require_live_tip: bool = True,
) -> dict[str, Any]:
    """Build from the canonical branch using one T16-backed source context."""
    context, repository_result = build_repository_context(
        repository_root,
        expected_branch=SOURCE_BRANCH,
    )

    if require_live_tip:
        _verify_live_remote_tip(context)

    atlas = build_atlas_from_context(
        context,
        repository_result=repository_result,
    )

    if require_live_tip:
        _verify_live_remote_tip(context)

    return atlas


def write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    """Write generated output atomically, but only outside the source checkout."""
    output_path = Path(path).expanduser().resolve()
    repo_root = Path(payload["source_baseline"]["repository_root"]).resolve() \
        if "repository_root" in payload.get("source_baseline", {}) else None

    if repo_root is not None:
        try:
            output_path.relative_to(repo_root)
        except ValueError:
            pass
        else:
            raise AtlasGenerationError(
                "Generated Atlas output must be outside the source repository."
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    data = (
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )

    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.",
        suffix=".tmp",
        dir=output_path.parent,
    )

    try:
        with os.fdopen(
            fd,
            "w",
            encoding="utf-8",
            newline="\n",
        ) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temporary_name, output_path)

    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path.cwd(),
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--expected-branch",
        default=SOURCE_BRANCH,
    )
    parser.add_argument(
        "--require-live-tip",
        action="store_true",
    )
    args = parser.parse_args(argv)

    if args.expected_branch != SOURCE_BRANCH:
        parser.error(
            f"Refusing non-canonical source branch: {args.expected_branch}"
        )

    atlas = build_atlas(
        args.repo_root,
        require_live_tip=args.require_live_tip,
    )
    write_json_atomic(args.output, atlas)

    print(json.dumps({
        "status": atlas["status"],
        "repository": atlas["repository"],
        "branch_tip_sha": atlas["source_baseline"]["branch_tip_sha"],
        "source_commit_sha": atlas["source_baseline"]["source_commit_sha"],
        "source_tree_sha": atlas["source_baseline"]["source_tree_sha"],
        "tracked_entry_count": atlas["coverage"]["tracked_entry_count"],
        "inventory_complete": atlas["coverage"]["inventory_complete"],
        "module_statuses": atlas["provenance"]["module_statuses"],
        "integrity_sha256": atlas["integrity"]["sha256"],
        "output": str(args.output.resolve()),
    }, indent=2))

    return 0 if atlas["status"] in {
        AtlasStatus.CURRENT.value,
        AtlasStatus.PARTIAL.value,
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
