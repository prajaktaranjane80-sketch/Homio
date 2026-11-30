"""Adapter over the existing T16 MicroModuleContract graph reader."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Mapping

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

T16_ROOT = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery"
)
CONTRACT_DIRECTORY = T16_ROOT + "/contracts"


def _contract_entries(
    context: AtlasContext,
) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    prefix = CONTRACT_DIRECTORY + "/"

    for entry in context.tracked_entries:
        path = normalize_repo_path(str(entry.get("path", "")))

        if not path.startswith(prefix) or not path.endswith(".contract.json"):
            continue

        if str(entry.get("mode", "")) not in {"100644", "100755"}:
            continue

        if path in result:
            raise ValueError(f"Duplicate tracked contract path: {path}")

        result[path] = entry

    return result


def _load_reader(root: Path) -> Any:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    module_name = T16_ROOT.replace("/", ".") + ".contract_graph"
    module = importlib.import_module(module_name)
    reader = getattr(module, "ContractGraphReader", None)

    if reader is None:
        raise ImportError(
            "Existing T16 ContractGraphReader is unavailable"
        )

    return reader


def build_contract_intelligence(context: AtlasContext) -> ModuleResult:
    """Read the existing T16 contract graph without introducing another registry."""
    tracked = _contract_entries(context)
    contracts_root = Path(context.repository_root) / CONTRACT_DIRECTORY

    if not contracts_root.is_dir():
        return make_module_result(
            "contract_intelligence",
            ModuleStatus.UNAVAILABLE,
            records=({
                "contract_directory": CONTRACT_DIRECTORY,
                "tracked_contract_count": len(tracked),
                "status": "OWNER_DIRECTORY_UNAVAILABLE",
            },),
            errors=("Existing T16 contract directory is unavailable.",),
            input_payload={
                "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            },
        )

    try:
        reader_type = _load_reader(Path(context.repository_root))
        graph = reader_type(contracts_root).discover()
    except Exception as exc:
        return make_module_result(
            "contract_intelligence",
            ModuleStatus.FAILED,
            records=({
                "contract_directory": CONTRACT_DIRECTORY,
                "tracked_contract_count": len(tracked),
                "failure_type": type(exc).__name__,
            },),
            errors=(
                f"Existing T16 contract graph failed: {type(exc).__name__}.",
            ),
            input_payload={
                "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            },
        )

    records: list[dict[str, Any]] = []

    for contract in graph.contracts:
        records.append({
            "module_id": str(contract.module_id),
            "module_path": str(contract.module_path),
            "status": str(contract.status),
            "owner": str(contract.owner),
            "layer": str(contract.layer),
            "derived_from": list(contract.derived_from),
            "depends_on": list(contract.depends_on),
            "consumes": list(contract.consumes),
            "produces": list(contract.produces),
            "supersedes": list(contract.supersedes),
            "replaces": list(contract.replaces),
            "graph_owner": "EXISTING_T16_CONTRACT_GRAPH_READER",
        })

    source_refs: list[SourceReference] = []
    reader_path = T16_ROOT + "/contract_graph.py"
    reader_entry = next(
        (
            item
            for item in context.tracked_entries
            if item.get("path") == reader_path
        ),
        None,
    )

    if reader_entry is not None:
        source_refs.append(
            SourceReference(
                path=reader_path,
                blob_sha=str(reader_entry.get("object_sha", "")),
                source_commit_sha=context.source_commit_sha,
                authority="EXISTING_T16_MICROMODULE_CONTRACT_GRAPH_READER",
            )
        )

    for path, entry in sorted(tracked.items()):
        source_refs.append(
            SourceReference(
                path=path,
                blob_sha=str(entry.get("object_sha", "")),
                source_commit_sha=context.source_commit_sha,
                authority="TRACKED_T16_MICROMODULE_CONTRACT_SOURCE",
            )
        )

    graph_ids = [item["module_id"] for item in records]
    duplicate_ids = sorted({
        module_id
        for module_id in graph_ids
        if graph_ids.count(module_id) > 1
    })

    if len(records) != len(tracked) or reader_entry is None:
        status = ModuleStatus.PARTIAL
        findings = (
            "T16 graph read count differs from exact tracked contract-file count; reconciliation is incomplete.",
        )
    else:
        status = ModuleStatus.CURRENT
        findings = (
            "Existing T16 ContractGraphReader validated tracked MicroModuleContract files.",
        )

    if duplicate_ids:
        status = ModuleStatus.FAILED
        findings += (
            "Duplicate contract identifiers were returned by the existing graph owner.",
        )

    reconciliation = {
        "tracked_contract_count": len(tracked),
        "graph_contract_count": len(records),
        "duplicate_module_ids": duplicate_ids,
        "no_duplicate_contract_registry_created": True,
    }

    return make_module_result(
        "contract_intelligence",
        status,
        records=tuple(records) + ({"reconciliation": reconciliation},),
        findings=findings,
        sources=tuple(source_refs),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "tracked_contract_paths": sorted(tracked),
        },
        errors=(
            ("Contract graph contains duplicate module identifiers.",)
            if duplicate_ids
            else ()
        ),
        metrics={
            "tracked_contract_count": len(tracked),
            "graph_contract_count": len(records),
            "duplicate_module_id_count": len(duplicate_ids),
        },
    )


__all__ = ["build_contract_intelligence"]
