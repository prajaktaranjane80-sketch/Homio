
"""Adapter over the existing T16 MicroModuleContract graph reader."""
from __future__ import annotations

import hashlib
import importlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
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
CONTRACT_GRAPH_OWNER_PATH = T16_ROOT + "/contract_graph.py"

_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")

MICROMODULE_REQUIRED_FIELDS = frozenset({
    "module_id",
    "module_path",
    "status",
    "owner",
    "layer",
    "derived_from",
    "depends_on",
    "consumes",
    "produces",
    "supersedes",
    "replaces",
})


def _contract_entries(
    context: AtlasContext,
) -> dict[str, Mapping[str, Any]]:
    """Return exact tracked regular contract files owned by this T16 path."""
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


def _read_exact_git_blob(
    context: AtlasContext,
    path: str,
    entry: Mapping[str, Any],
) -> bytes:
    """Read and verify the exact contract bytes from the source Git tree."""
    expected_sha = str(entry.get("object_sha", ""))

    if not _SHA1_RE.fullmatch(expected_sha):
        raise ValueError(
            f"Tracked contract has an invalid Git blob SHA: {path}"
        )

    result = subprocess.run(
        ["git", "cat-file", "blob", expected_sha],
        cwd=context.repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=30,
    )

    if result.returncode != 0:
        raise ValueError(
            f"Unable to read the exact Git contract blob: {path}"
        )

    raw = result.stdout
    actual_sha = hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()

    if actual_sha != expected_sha:
        raise ValueError(
            f"Contract bytes do not match their tracked Git blob: {path}"
        )

    return raw


def _parse_contract_payload(
    path: str,
    raw: bytes,
) -> dict[str, Any]:
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Tracked contract is not valid UTF-8 JSON: {path}"
        ) from exc

    if not isinstance(payload, dict):
        raise ValueError(
            f"Tracked contract root must be a JSON object: {path}"
        )

    return payload


def _is_micromodule_contract(payload: Mapping[str, Any]) -> bool:
    """Identify graph records without confusing system contracts with modules."""
    return (
        "module_id" in payload
        or "module_path" in payload
    )


def _load_reader(root: Path) -> Any:
    """Load the existing T16 graph reader; do not create another owner."""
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


def _source_reference(
    path: str,
    entry: Mapping[str, Any],
    context: AtlasContext,
    authority: str,
) -> SourceReference:
    source = SourceReference(
        path=path,
        blob_sha=str(entry.get("object_sha", "")),
        source_commit_sha=context.source_commit_sha,
        authority=authority,
    )
    source.validate()
    return source


def _make_unknown_result(
    context: AtlasContext,
    *,
    tracked_count: int,
    excluded_paths: list[str],
    reason: str,
) -> ModuleResult:
    """Represent absent module-graph inputs without inventing a failure."""
    reconciliation = {
        "tracked_contract_file_count": tracked_count,
        "module_contract_input_count": 0,
        "graph_contract_count": 0,
        "excluded_non_module_contract_metadata_count": len(excluded_paths),
        "excluded_non_module_contract_paths": excluded_paths,
        "no_duplicate_contract_registry_created": True,
    }

    data = {
        "status": "UNKNOWN_NO_MICROMODULE_CONTRACT_INPUTS",
        "contract_directory": CONTRACT_DIRECTORY,
        "reader_owner": "EXISTING_T16_CONTRACT_GRAPH_READER",
        "graph_reader_invoked": False,
        "reason": reason,
        "reconciliation": reconciliation,
    }

    return make_module_result(
        "contract_intelligence",
        ModuleStatus.UNKNOWN,
        records=(data,),
        findings=(
            "System-level contract metadata is not treated as a MicroModuleContract graph record.",
            "No module graph is claimed when no compatible tracked module-contract input exists.",
            "The existing T16 ContractGraphReader remains the only graph reader.",
        ),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "tracked_contract_file_count": tracked_count,
            "module_contract_input_count": 0,
            "excluded_non_module_contract_paths": excluded_paths,
        },
        metrics={
            "tracked_contract_file_count": tracked_count,
            "module_contract_input_count": 0,
            "graph_contract_count": 0,
            "excluded_non_module_contract_metadata_count": len(excluded_paths),
            "graph_reader_invoked": False,
        },
    )


def _make_failed_result(
    context: AtlasContext,
    *,
    tracked_count: int,
    candidate_count: int,
    excluded_paths: list[str],
    failure_type: str,
    failure_message: str,
) -> ModuleResult:
    reconciliation = {
        "tracked_contract_file_count": tracked_count,
        "module_contract_input_count": candidate_count,
        "graph_contract_count": 0,
        "excluded_non_module_contract_metadata_count": len(excluded_paths),
        "excluded_non_module_contract_paths": excluded_paths,
        "no_duplicate_contract_registry_created": True,
    }

    data = {
        "status": "FAILED_EXISTING_T16_CONTRACT_GRAPH",
        "contract_directory": CONTRACT_DIRECTORY,
        "reader_owner": "EXISTING_T16_CONTRACT_GRAPH_READER",
        "graph_reader_invoked": candidate_count > 0,
        "failure_type": failure_type,
        "failure_message": failure_message,
        "reconciliation": reconciliation,
    }

    return make_module_result(
        "contract_intelligence",
        ModuleStatus.FAILED,
        records=(data,),
        findings=(
            "The existing T16 graph owner rejected tracked MicroModuleContract input.",
            "Failure details are preserved for targeted diagnosis.",
        ),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "tracked_contract_file_count": tracked_count,
            "module_contract_input_count": candidate_count,
            "excluded_non_module_contract_paths": excluded_paths,
        },
        errors=(
            f"Existing T16 contract graph failed: {failure_type}: {failure_message}",
        ),
        metrics={
            "tracked_contract_file_count": tracked_count,
            "module_contract_input_count": candidate_count,
            "graph_contract_count": 0,
            "excluded_non_module_contract_metadata_count": len(excluded_paths),
            "graph_reader_invoked": candidate_count > 0,
        },
    )


def build_contract_intelligence(context: AtlasContext) -> ModuleResult:
    """Read graph-compatible tracked contracts through the existing T16 owner.

    The T16 contracts directory can contain higher-level system contract
    metadata. Such metadata is not a MicroModuleContract and must not be
    passed into ContractGraphReader.

    Graph-compatible source files are read from their exact Git blobs and
    staged in a disposable temporary directory solely because the existing
    ContractGraphReader accepts a filesystem directory. The temporary input
    is never authoritative, committed, or retained as a second registry.
    """
    try:
        tracked = _contract_entries(context)
    except Exception as exc:
        return _make_failed_result(
            context,
            tracked_count=0,
            candidate_count=0,
            excluded_paths=[],
            failure_type=type(exc).__name__,
            failure_message=str(exc)[:500],
        )

    if not tracked:
        return _make_unknown_result(
            context,
            tracked_count=0,
            excluded_paths=[],
            reason=(
                "No tracked .contract.json files exist under the existing "
                "T16 contracts directory."
            ),
        )

    contracts_root = Path(context.repository_root) / CONTRACT_DIRECTORY

    if not contracts_root.is_dir():
        return make_module_result(
            "contract_intelligence",
            ModuleStatus.UNAVAILABLE,
            records=({
                "contract_directory": CONTRACT_DIRECTORY,
                "tracked_contract_file_count": len(tracked),
                "status": "OWNER_DIRECTORY_UNAVAILABLE",
            },),
            findings=(
                "The tracked contract directory is unavailable in the supplied repository context.",
            ),
            errors=(
                "Existing T16 contract directory is unavailable.",
            ),
            input_payload={
                "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            },
        )

    candidate_blobs: dict[str, tuple[Mapping[str, Any], bytes]] = {}
    excluded_paths: list[str] = []

    for path, entry in sorted(tracked.items()):
        try:
            raw = _read_exact_git_blob(context, path, entry)
            payload = _parse_contract_payload(path, raw)
        except Exception as exc:
            return _make_failed_result(
                context,
                tracked_count=len(tracked),
                candidate_count=len(candidate_blobs),
                excluded_paths=sorted(excluded_paths),
                failure_type=type(exc).__name__,
                failure_message=str(exc)[:500],
            )

        # The T16 owner graph reader models MicroModuleContract records.
        # A higher-level ACRL/system contract without module identity fields
        # is metadata, not a broken module graph record.
        if not _is_micromodule_contract(payload):
            excluded_paths.append(path)
            continue

        missing = sorted(MICROMODULE_REQUIRED_FIELDS - set(payload))
        if missing:
            return _make_failed_result(
                context,
                tracked_count=len(tracked),
                candidate_count=len(candidate_blobs) + 1,
                excluded_paths=sorted(excluded_paths),
                failure_type="IncompleteMicroModuleContract",
                failure_message=(
                    f"{path} is module-contract-shaped but lacks required "
                    f"fields: {', '.join(missing)}"
                ),
            )

        candidate_blobs[path] = (entry, raw)

    excluded_paths.sort()

    if not candidate_blobs:
        return _make_unknown_result(
            context,
            tracked_count=len(tracked),
            excluded_paths=excluded_paths,
            reason=(
                "Tracked contract files contain system-level metadata but "
                "no MicroModuleContract records with module identity fields."
            ),
        )

    reader_entry = next(
        (
            item
            for item in context.tracked_entries
            if item.get("path") == CONTRACT_GRAPH_OWNER_PATH
        ),
        None,
    )

    records: list[dict[str, Any]] = []
    source_refs: list[SourceReference] = []

    if reader_entry is not None:
        try:
            source_refs.append(
                _source_reference(
                    CONTRACT_GRAPH_OWNER_PATH,
                    reader_entry,
                    context,
                    "EXISTING_T16_MICROMODULE_CONTRACT_GRAPH_READER",
                )
            )
        except Exception as exc:
            return _make_failed_result(
                context,
                tracked_count=len(tracked),
                candidate_count=len(candidate_blobs),
                excluded_paths=excluded_paths,
                failure_type=type(exc).__name__,
                failure_message=str(exc)[:500],
            )

    try:
        # ContractGraphReader is the canonical graph implementation. Its
        # directory input is restricted to exact source blobs that have the
        # MicroModuleContract identity shape.
        with tempfile.TemporaryDirectory(
            prefix="homio-atlas-micromodule-contracts-"
        ) as temporary:
            staged_root = Path(temporary)

            for path, (entry, raw) in sorted(candidate_blobs.items()):
                relative = path[len(CONTRACT_DIRECTORY) + 1:]
                relative = normalize_repo_path(relative)
                destination = staged_root.joinpath(
                    *PurePosixPath(relative).parts
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(raw)

                source_refs.append(
                    _source_reference(
                        path,
                        entry,
                        context,
                        "TRACKED_T16_MICROMODULE_CONTRACT_SOURCE",
                    )
                )

            reader_type = _load_reader(Path(context.repository_root))
            graph = reader_type(staged_root).discover()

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

    except Exception as exc:
        detail = str(exc).strip()
        if "staged_root" in locals():
            detail = detail.replace(
                str(staged_root),
                "<temporary-contract-input>",
            )

        return _make_failed_result(
            context,
            tracked_count=len(tracked),
            candidate_count=len(candidate_blobs),
            excluded_paths=excluded_paths,
            failure_type=type(exc).__name__,
            failure_message=detail[:500] or "No exception detail supplied.",
        )

    records.sort(key=lambda item: item["module_id"])

    reconciliation = {
        "tracked_contract_file_count": len(tracked),
        "module_contract_input_count": len(candidate_blobs),
        "graph_contract_count": len(records),
        "excluded_non_module_contract_metadata_count": len(excluded_paths),
        "excluded_non_module_contract_paths": excluded_paths,
        "no_duplicate_contract_registry_created": True,
    }

    complete = (
        len(records) == len(candidate_blobs)
        and reader_entry is not None
    )

    if complete:
        status = ModuleStatus.CURRENT
        findings = (
            "The existing T16 ContractGraphReader validated exact Git-blob-backed MicroModuleContract inputs.",
            "Higher-level system contract metadata was excluded from module graph parsing.",
        )
    else:
        status = ModuleStatus.PARTIAL
        findings = (
            "The existing T16 graph reader processed the supplied module-contract inputs.",
            "Graph source provenance is incomplete because the reader owner source is not present in the supplied snapshot or graph counts differ.",
        )

    return make_module_result(
        "contract_intelligence",
        status,
        records=tuple(records) + ({"reconciliation": reconciliation},),
        findings=findings,
        sources=tuple(source_refs),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "tracked_contract_paths": sorted(tracked),
            "module_contract_input_paths": sorted(candidate_blobs),
            "excluded_non_module_contract_paths": excluded_paths,
        },
        metrics={
            "tracked_contract_file_count": len(tracked),
            "module_contract_input_count": len(candidate_blobs),
            "graph_contract_count": len(records),
            "excluded_non_module_contract_metadata_count": len(excluded_paths),
            "graph_reader_invoked": True,
        },
    )


__all__ = ["build_contract_intelligence"]
