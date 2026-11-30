"""Evidence resolution adapter reusing existing T23; no duplicate registry."""
from __future__ import annotations

import importlib
import sys
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

T23_PACKAGE = (
    "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
    "T23_Reference_Evidence_Resolution_Engine"
)


def _entries(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = item
    return result


def _load_t23(root: Any) -> dict[str, Any]:
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    models = importlib.import_module(T23_PACKAGE + ".evidence_models")
    registry_module = importlib.import_module(T23_PACKAGE + ".evidence_registry")
    store_module = importlib.import_module(T23_PACKAGE + ".resolution_store")
    coordinator = importlib.import_module(T23_PACKAGE + ".resolution_coordinator")

    return {
        "ResolutionRequest": models.ResolutionRequest,
        "EvidenceReference": models.EvidenceReference,
        "EvidenceRegistry": registry_module.EvidenceRegistry,
        "ResolutionStore": store_module.ResolutionStore,
        "resolve_evidence": coordinator.resolve_evidence,
    }


def build_evidence_intelligence(
    context: AtlasContext,
    *,
    resolution_request: Any | None = None,
    evidence_references: Sequence[Any] = (),
    registry: Any | None = None,
    store: Any | None = None,
    requirements: Sequence[Mapping[str, Any]] = (),
) -> ModuleResult:
    """Resolve evidence only when exact existing T23 inputs are supplied.

    A new in-memory registry/store is not created here. T23's existing
    registry/store remain the only resolver state owners.
    """
    entries = _entries(context)
    owner_paths = {
        "evidence_models.py": (
            "evidence_models",
            "EXISTING_T23_EVIDENCE_DATA_CONTRACTS",
        ),
        "resolution_coordinator.py": (
            "resolution_coordinator",
            "EXISTING_T23_RESOLUTION_COORDINATOR",
        ),
        "evidence_registry.py": (
            "evidence_registry",
            "EXISTING_T23_EVIDENCE_REGISTRY",
        ),
        "resolution_store.py": (
            "resolution_store",
            "EXISTING_T23_RESOLUTION_STORE",
        ),
    }

    sources: list[SourceReference] = []
    for filename, (_module, authority) in owner_paths.items():
        path = (
            "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
            "T23_Reference_Evidence_Resolution_Engine/" + filename
        )
        entry = entries.get(path)
        if entry:
            sources.append(SourceReference(
                path=path,
                blob_sha=str(entry.get("object_sha", "")),
                source_commit_sha=context.source_commit_sha,
                authority=authority,
            ))

    supplied = (
        resolution_request is not None
        and registry is not None
        and store is not None
        and bool(evidence_references)
    )

    resolution_payload: dict[str, Any] | None = None
    status = ModuleStatus.UNKNOWN
    errors: tuple[str, ...] = ()
    findings: list[str] = []

    if supplied:
        try:
            owners = _load_t23(context.repository_root)

            if not isinstance(
                resolution_request,
                owners["ResolutionRequest"],
            ):
                raise TypeError("Request is not the existing T23 ResolutionRequest")

            if not isinstance(registry, owners["EvidenceRegistry"]):
                raise TypeError("Registry is not the existing T23 EvidenceRegistry")

            if not isinstance(store, owners["ResolutionStore"]):
                raise TypeError("Store is not the existing T23 ResolutionStore")

            for reference in evidence_references:
                if not isinstance(reference, owners["EvidenceReference"]):
                    raise TypeError(
                        "All supplied references must be existing T23 EvidenceReference instances"
                    )

            result = owners["resolve_evidence"](
                resolution_request,
                tuple(evidence_references),
                registry,
                store,
            )
            if not hasattr(result, "to_dict"):
                raise TypeError("T23 returned a result without canonical to_dict()")

            resolution_payload = result.to_dict()
            status = ModuleStatus.CURRENT
            findings.append(
                "Evidence resolution was performed by the existing T23 coordinator."
            )
        except Exception as exc:
            status = ModuleStatus.FAILED
            errors = (
                f"Existing T23 evidence resolution failed: {type(exc).__name__}.",
            )
            findings.append(
                "Evidence inputs were not converted into a successful resolution."
            )
    else:
        findings.extend((
            "T23 resolution requires a real request, evidence references, registry and store.",
            "Atlas does not create a fresh registry or store and does not treat caller assertions as verified evidence.",
        ))

    requirement_records: list[dict[str, Any]] = []
    for requirement in requirements:
        if not isinstance(requirement, Mapping):
            requirement_records.append({
                "status": "UNKNOWN_INVALID_REQUIREMENT_RECORD",
            })
            continue

        requirement_records.append({
            "requirement_id": requirement.get("requirement_id"),
            "source_pointer": requirement.get("source_pointer"),
            "traceability_status": "UNKNOWN",
            "evidence_resolution_id": None,
            "evidence_ids": [],
            "verification_claim": (
                "NOT_VERIFIED_WITHOUT_STORED_T23_RESOLUTION"
            ),
        })

    data = {
        "resolver_owner": "T23_Reference_Evidence_Resolution_Engine",
        "resolution_status": status.value,
        "resolution_result": resolution_payload,
        "requirements": requirement_records,
        "registry_owner_reused": True,
        "store_owner_reused": True,
        "atlas_created_evidence_registry": False,
        "atlas_created_evidence_store": False,
    }

    return make_module_result(
        "evidence_intelligence",
        status,
        records=(data,),
        findings=tuple(findings),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "request_supplied": resolution_request is not None,
            "reference_count": len(evidence_references),
            "registry_supplied": registry is not None,
            "store_supplied": store is not None,
        },
        errors=errors,
        metrics={
            "requirement_count": len(requirement_records),
            "evidence_reference_count": len(evidence_references),
            "t23_invoked": supplied,
        },
    )


__all__ = ["build_evidence_intelligence"]
