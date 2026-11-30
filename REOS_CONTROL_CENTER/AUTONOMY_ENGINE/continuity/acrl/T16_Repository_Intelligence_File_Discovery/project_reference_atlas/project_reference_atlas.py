#!/usr/bin/env python3
"""Compose HOMIO / REOS Project Reference Atlas from existing owners."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from intelligence.architecture_intelligence import build_architecture_intelligence
from intelligence.change_impact_intelligence import build_change_impact_intelligence
from intelligence.ci_intelligence import build_ci_intelligence
from intelligence.contract_intelligence import build_contract_intelligence
from intelligence.continuity_intelligence import build_continuity_intelligence
from intelligence.contracts import (
    ATLAS_SCHEMA_VERSION,
    REPOSITORY_FULL_NAME,
    AtlasContext,
    AtlasStatus,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from intelligence.dependency_intelligence import build_dependency_intelligence
from intelligence.delivery_verification import build_delivery_verification
from intelligence.evidence_intelligence import build_evidence_intelligence
from intelligence.integrity_validation import (
    atlas_fingerprint,
    build_integrity_validation,
)
from intelligence.ownership_intelligence import build_ownership_intelligence
from intelligence.quality_intelligence import build_quality_intelligence
from intelligence.repository_intelligence import build_repository_context
from intelligence.research_intelligence import build_research_intelligence
from intelligence.test_intelligence import build_test_intelligence

SOURCE_BRANCH = "reos-development"
ATLAS_RELATIVE_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
STATE_PATH = "REOS_CONTROL_CENTER/data/state.json"
ENTRYPOINT_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
PLAN_PATH = (
    "REOS_CONTROL_CENTER/architecture/"
    "PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md"
)
GENERATION_PLAN_PATH = (
    "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan"
)
SCHEMA_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
GENERATOR_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "project_reference_atlas/project_reference_atlas.py"
)

SENSITIVE_PARTS = {
    ".env", ".env.local", ".env.production", "secrets", "secret",
    "credentials", "credential", "private", "token-store",
    "id_rsa", "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".secret"}
MAX_OUTPUT_BYTES = 100_000_000


class AtlasGenerationError(RuntimeError):
    """Generation cannot safely proceed from the current source."""


def _git_text(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise AtlasGenerationError(
            f"Required read-only Git command failed: {' '.join(args)}"
        )
    return result.stdout.strip()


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
            raise AtlasGenerationError("A tracked entry has no path.")
        if path in result:
            raise AtlasGenerationError(f"Duplicate Git path: {path}")
        result[path] = entry
    return result


def _public_inventory(
    context: AtlasContext,
    repository_result: ModuleResult,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records = list(repository_result.records)
    if len(records) != len(context.tracked_entries):
        raise AtlasGenerationError(
            "Repository inventory count differs from the validated T16 context."
        )

    public: list[dict[str, Any]] = []
    categories: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    authorities: Counter[str] = Counter()
    redacted = 0

    for source in records:
        item = dict(source)
        path = str(item.get("path", ""))
        if not path:
            raise AtlasGenerationError("Inventory record is missing its path.")

        if _is_sensitive_path(path):
            redacted += 1
            digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:20]
            item["path"] = f"REDACTED/SENSITIVE/{digest}"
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

        categories[str(item.get("category", "UNCLASSIFIED"))] += 1
        kinds[str(item.get("source_kind", "UNKNOWN"))] += 1
        authorities[str(item.get("authority_classification", "UNKNOWN"))] += 1
        public.append(item)

    public.sort(key=lambda item: str(item["path"]).casefold())

    indexes = {
        "by_category": dict(sorted(categories.items())),
        "by_source_kind": dict(sorted(kinds.items())),
        "by_authority": dict(sorted(authorities.items())),
        "sensitive_path_records_redacted": redacted,
    }
    return public, indexes


def _module_data(result: ModuleResult) -> dict[str, Any]:
    return dict(result.records[0]) if result.records else {}


def _overall_status(results: Sequence[ModuleResult]) -> str:
    if any(item.status is ModuleStatus.FAILED for item in results):
        return AtlasStatus.BLOCKED.value
    if all(item.status is ModuleStatus.CURRENT for item in results):
        return AtlasStatus.CURRENT.value
    return AtlasStatus.PARTIAL.value


def _verify_live_remote_tip(context: AtlasContext) -> None:
    """Require checkout HEAD and the live remote branch to be identical."""
    live = _git_text(
        context.repository_root,
        "ls-remote",
        "origin",
        f"refs/heads/{SOURCE_BRANCH}",
    )
    matches = [line.split()[0] for line in live.splitlines() if line.split()]

    if len(matches) != 1 or matches[0] != context.branch_tip_sha:
        raise AtlasGenerationError(
            "Live reos-development tip changed or is not uniquely resolvable."
        )


def _previous_atlas_run_observations(
    context: AtlasContext,
) -> list[dict[str, Any]]:
    """Reuse prior run evidence only when it belongs to this exact source SHA."""
    try:
        blob_sha = _git_text(
            context.repository_root,
            "rev-parse",
            f"{context.branch_tip_sha}:{ATLAS_RELATIVE_PATH}",
        )
        raw = subprocess.check_output(
            ["git", "cat-file", "blob", blob_sha],
            cwd=context.repository_root,
            timeout=30,
        )
        old = json.loads(raw.decode("utf-8-sig"))

        if not isinstance(old, dict):
            return []
        if old.get("repository") != REPOSITORY_FULL_NAME:
            return []
        if old.get("atlas_schema_version") != ATLAS_SCHEMA_VERSION:
            return []
        if old.get("source_baseline", {}).get("source_commit_sha") != (
            context.source_commit_sha
        ):
            return []

        integrity = old.get("integrity", {})
        if (
            not isinstance(integrity, dict)
            or integrity.get("sha256") != atlas_fingerprint(old)
        ):
            return []

        for module in old.get("modules", []):
            if not isinstance(module, dict):
                continue
            if module.get("module") != "ci_intelligence":
                continue
            records = module.get("records", [])
            if not records or not isinstance(records[0], dict):
                continue
            run_evidence = records[0].get("run_evidence", {})
            observations = run_evidence.get("observations", [])
            if isinstance(observations, list):
                return [
                    item for item in observations
                    if isinstance(item, dict)
                ]
    except Exception:
        # A prior Atlas is an optimization/evidence source, never an authority.
        return []

    return []


def _merge_run_observations(
    old: Sequence[Mapping[str, Any]],
    new: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[tuple[int, int, str], dict[str, Any]] = {}

    for item in (*old, *new):
        try:
            key = (
                int(item["run_id"]),
                int(item["run_attempt"]),
                str(item["head_sha"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        merged[key] = dict(item)

    return [
        merged[key]
        for key in sorted(merged)
    ]


def _build_module_results(
    context: AtlasContext,
    repository_result: ModuleResult,
    run_observations: Sequence[Mapping[str, Any]],
) -> list[ModuleResult]:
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

    tests = build_test_intelligence(context)
    results.append(tests)

    ci = build_ci_intelligence(
        context,
        run_observations=run_observations,
    )
    results.append(ci)

    research = build_research_intelligence(context)
    results.append(research)

    # T17 is deliberately not invoked here: its current analyzer performs
    # another repository discovery. This adapter records changes as UNKNOWN
    # until an actual T17 report is supplied through a validated composition.
    impact = build_change_impact_intelligence(context)
    results.append(impact)

    architecture_data = _module_data(architecture)
    requirement_data = architecture_data.get("requirements", {})
    requirement_records: list[Mapping[str, Any]] = []

    if isinstance(requirement_data, Mapping):
        for group in ("business", "technical"):
            values = requirement_data.get(group, [])
            if isinstance(values, list):
                requirement_records.extend(
                    item for item in values if isinstance(item, Mapping)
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
    *,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Compose the Atlas from one validated T16 repository context."""
    context.validate()
    entries = _entry_map(context)

    if repository_result is None:
        repository_result = make_module_result(
            "repository_intelligence",
            ModuleStatus.CURRENT,
            records=context.tracked_entries,
            findings=("Reused caller-supplied validated repository context.",),
            input_payload={
                "source_commit_sha": context.source_commit_sha,
                "source_tree_sha": context.source_tree_sha,
            },
            metrics={"tracked_entry_count": len(context.tracked_entries)},
        )

    if repository_result.module != "repository_intelligence":
        raise AtlasGenerationError(
            "Initial module result must be repository_intelligence."
        )
    repository_result.validate()

    previous_runs = _previous_atlas_run_observations(context)
    merged_runs = _merge_run_observations(
        previous_runs,
        run_observations,
    )
    results = _build_module_results(
        context,
        repository_result,
        merged_runs,
    )

    inventory, indexes = _public_inventory(context, repository_result)

    ownership = _module_data(next(
        item for item in results
        if item.module == "ownership_intelligence"
    ))
    architecture = _module_data(next(
        item for item in results
        if item.module == "architecture_intelligence"
    ))
    dependency = _module_data(next(
        item for item in results
        if item.module == "dependency_intelligence"
    ))
    tests = _module_data(next(
        item for item in results
        if item.module == "test_intelligence"
    ))
    ci = _module_data(next(
        item for item in results
        if item.module == "ci_intelligence"
    ))
    impact = _module_data(next(
        item for item in results
        if item.module == "change_impact_intelligence"
    ))

    required_paths = {
        STATE_PATH,
        ENTRYPOINT_PATH,
        PLAN_PATH,
        GENERATION_PLAN_PATH,
        SCHEMA_PATH,
        GENERATOR_PATH,
    }
    missing = sorted(required_paths - set(entries))
    if missing:
        raise AtlasGenerationError(
            "Required source-bound Atlas files are missing: "
            + ", ".join(missing)
        )

    state_entry = entries[STATE_PATH]
    entrypoint_entry = entries[ENTRYPOINT_PATH]
    plan_entry = entries[PLAN_PATH]
    generation_entry = entries[GENERATION_PLAN_PATH]
    schema_entry = entries[SCHEMA_PATH]
    generator_entry = entries[GENERATOR_PATH]

    dependency_graph = dependency.get("dependency_graph", {})
    static_imports = (
        dependency_graph.get("resolved_static_import_edges", [])
        if isinstance(dependency_graph, Mapping)
        else []
    )

    reverse: dict[str, list[str]] = {}
    for edge in static_imports:
        if isinstance(edge, Mapping):
            target = edge.get("target_path")
            source = edge.get("source_path")
            if isinstance(target, str) and isinstance(source, str):
                reverse.setdefault(target, []).append(source)

    reverse_edges = [
        {
            "target_path": target,
            "imported_by": sorted(set(paths), key=str.casefold),
        }
        for target, paths in sorted(
            reverse.items(),
            key=lambda pair: pair[0].casefold(),
        )
    ]

    module_dicts = [item.to_dict() for item in results]
    module_statuses = {
        item.module: item.status.value
        for item in results
    }

    status = _overall_status(results)

    atlas: dict[str, Any] = {
        "atlas_schema_version": ATLAS_SCHEMA_VERSION,
        "status": status,
        "repository": REPOSITORY_FULL_NAME,
        "source_baseline": {
            "repository": REPOSITORY_FULL_NAME,
            "source_branch": SOURCE_BRANCH,
            "source_commit_sha": context.source_commit_sha,
            "source_tree_sha": context.source_tree_sha,
            "state_json_path": STATE_PATH,
            "state_json_blob_sha": context.state_blob_sha,
            "entrypoint_path": ENTRYPOINT_PATH,
            "entrypoint_blob_sha": context.entrypoint_blob_sha,
            "atlas_schema_path": SCHEMA_PATH,
            "atlas_schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_path": PLAN_PATH,
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_path": GENERATION_PLAN_PATH,
            "generation_plan_blob_sha": generation_entry.get("object_sha"),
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
            "inventory_entry_count": len(inventory),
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
            "entries": inventory,
            "indexes": indexes,
        },
        "architecture": {
            "approved_architecture": architecture.get(
                "architecture", {}
            ).get("approved_architecture", []),
            "tracked_architecture_documents": architecture.get(
                "architecture", {}
            ).get("tracked_architecture_documents", []),
            "ownership_reconciliation": ownership,
            "requirements": architecture.get("requirements", {}),
            "documentation_references": architecture.get(
                "documentation_references", {}
            ),
            "quality_policy_owner": ENTRYPOINT_PATH,
        },
        "relationships": {
            "static_imports": static_imports,
            "reverse_static_imports": reverse_edges,
            "test_inventory": tests.get("inventory", {}),
            "test_selection": tests.get("selection", {}),
            "ci_inventory": ci.get("workflow_inventory", {}),
            "ci_run_evidence": ci.get("run_evidence", {}),
            "change_impact": impact,
            "test_to_source_links_are_static_only": True,
        },
        "modules": module_dicts,
        "provenance": {
            "generator_version": ATLAS_SCHEMA_VERSION,
            "generator_path": GENERATOR_PATH,
            "generator_blob_sha": generator_entry.get("object_sha"),
            "schema_path": SCHEMA_PATH,
            "schema_blob_sha": schema_entry.get("object_sha"),
            "implementation_plan_blob_sha": plan_entry.get("object_sha"),
            "generation_plan_blob_sha": generation_entry.get("object_sha"),
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16": {
                "status": "AVAILABLE",
                "fingerprint": getattr(
                    context.t16_snapshot, "fingerprint", None
                ),
                "metadata_count": len(context.t16_metadata),
                "single_repository_snapshot_reused": True,
            },
            "module_statuses": module_statuses,
            "module_errors": {
                item.module: list(item.errors)
                for item in results if item.errors
            },
            "previous_ci_run_history_reused": bool(previous_runs),
            "no_full_repository_source_copied": True,
            "sensitive_path_names_redacted": True,
            "secret_values_copied": False,
        },
        "known_limitations": [
            "Inventory completeness applies to the exact semantic source commit's Git-tracked entries.",
            "The generated Atlas file is excluded from its own source inventory.",
            "T16 filtering does not redefine Git inventory completeness.",
            "Static import edges are not a runtime call graph.",
            "Static test imports are not proof of executed tests or test coverage.",
            "Workflow text parsing is not proof of Actions runtime execution.",
            "T19 requires genuine T03, T12 and T17 input objects.",
            "T17 is not invoked during generation because its present adapter repeats repository discovery.",
            "Research cache reuse requires an explicitly supplied, validated existing cache path.",
            "T23 is not called without actual request, references, registry and store inputs.",
            "T07, T14 and T24 outcomes are not fabricated without real continuity inputs.",
            "Saved-file delivery requires exact connected-GitHub readback content and blob SHA.",
            "Static quality-policy presence does not prove actual ChatGPT behavior or new-chat retrieval.",
            "The Atlas never changes state.json or advances a project gate.",
        ],
        "integrity_validation": {
            "module": "integrity_validation",
            "status": "UNKNOWN",
            "records": [],
            "findings": [],
            "sources": [],
            "input_fingerprint": "0" * 64,
            "output_fingerprint": "0" * 64,
            "errors": [],
            "metrics": {},
        },
        "integrity": {
            "algorithm": "sha256",
            "sha256": "0" * 64,
        },
    }

    integrity_result = build_integrity_validation(context, atlas)
    atlas["integrity_validation"] = integrity_result.to_dict()

    if integrity_result.status is ModuleStatus.FAILED:
        atlas["status"] = AtlasStatus.INVALID.value

    atlas["integrity"]["sha256"] = atlas_fingerprint(atlas)

    encoded = json.dumps(
        atlas,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")

    if len(encoded) > MAX_OUTPUT_BYTES:
        raise AtlasGenerationError("Atlas output exceeds the 100 MB limit.")

    return atlas


def build_atlas(
    repository_root: Path | str,
    *,
    require_live_tip: bool = True,
    run_observations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    context, repository_result = build_repository_context(
        repository_root,
        expected_branch=SOURCE_BRANCH,
    )

    if require_live_tip:
        _verify_live_remote_tip(context)

    atlas = build_atlas_from_context(
        context,
        repository_result,
        run_observations=run_observations,
    )

    if require_live_tip:
        _verify_live_remote_tip(context)

    return atlas


def write_json_atomic(
    path: Path,
    payload: Mapping[str, Any],
    *,
    repository_root: Path,
) -> None:
    output_path = Path(path).expanduser().resolve()
    root = Path(repository_root).expanduser().resolve()

    try:
        output_path.relative_to(root)
    except ValueError:
        pass
    else:
        raise AtlasGenerationError(
            "Atlas output must be outside the repository checkout."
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
            fd, "w", encoding="utf-8", newline="\n"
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
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-branch", default=SOURCE_BRANCH)
    parser.add_argument("--require-live-tip", action="store_true")
    parser.add_argument("--upstream-run-id", type=int)
    parser.add_argument("--upstream-run-attempt", type=int)
    parser.add_argument("--upstream-head-sha")
    parser.add_argument("--upstream-workflow-name")
    parser.add_argument("--upstream-event")
    parser.add_argument("--upstream-conclusion")
    args = parser.parse_args(argv)

    if args.expected_branch != SOURCE_BRANCH:
        parser.error("Only canonical reos-development generation is allowed.")

    observations: list[dict[str, Any]] = []
    upstream_fields = (
        args.upstream_run_id,
        args.upstream_run_attempt,
        args.upstream_head_sha,
        args.upstream_workflow_name,
        args.upstream_conclusion,
    )

    if any(value is not None for value in upstream_fields):
        if not all(value is not None for value in upstream_fields):
            parser.error(
                "Upstream CI evidence requires run ID, attempt, head SHA, "
                "workflow name and conclusion together."
            )
        observations.append({
            "run_id": args.upstream_run_id,
            "run_attempt": args.upstream_run_attempt,
            "head_sha": args.upstream_head_sha,
            "workflow_name": args.upstream_workflow_name,
            "event": args.upstream_event,
            "conclusion": args.upstream_conclusion,
        })

    atlas = build_atlas(
        args.repo_root,
        require_live_tip=args.require_live_tip,
        run_observations=observations,
    )
    write_json_atomic(
        args.output,
        atlas,
        repository_root=args.repo_root,
    )

    print(json.dumps({
        "status": atlas["status"],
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
