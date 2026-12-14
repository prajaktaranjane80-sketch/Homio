
"""Atlas evidence projection over the shared canonical T23 result."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from .acrl_integration import build_integration_bundle
from .acrl_integration.owner_loader import source_references


def build_evidence_intelligence(
    context: AtlasContext,
    *,
    resolution_request: Any | None = None,
    evidence_references: Sequence[Any] = (),
    registry: Any | None = None,
    store: Any | None = None,
    requirements: Sequence[Mapping[str, Any]] = (),
) -> ModuleResult:
    """Expose the same T23 result used by T24; never run T23 twice."""

    bundle = build_integration_bundle(context)
    evidence_context = bundle.evidence_continuity_context

    errors: list[str] = []

    # The existing generator calls this adapter without T23 owner objects.
    # All T23 owner calls are therefore supplied by the shared pipeline.
    # Independent caller-provided registries/stores are not substituted.
    supplied_overrides = (
        resolution_request is not None
        or bool(evidence_references)
        or registry is not None
        or store is not None
    )

    if supplied_overrides:
        errors.append(
            "Independent T23 inputs cannot bypass the canonical shared integration pipeline."
        )

    result = (
        evidence_context.t23_result
        if evidence_context is not None
        else None
    )

    references = (
        evidence_context.evidence_items
        if evidence_context is not None
        else ()
    )

    resolution_store = (
        evidence_context.resolution_store
        if evidence_context is not None
        else None
    )

    owner_outcome = bundle.owner_outcomes.get("T23")

    resolution_payload = None
    decision = (
        result.decision.value
        if result is not None
        else (
            owner_outcome.status
            if owner_outcome is not None
            else "UNAVAILABLE"
        )
    )

    exact_store_readback = False
    clean_resolution = False

    if result is not None:
        try:
            owners = bundle.state_context.owners

            if not isinstance(
                result,
                owners.t23_models.ResolutionResult,
            ):
                raise TypeError(
                    "T23 result is not the canonical ResolutionResult."
                )

            resolution_payload = result.to_dict()

            if (
                result.decision.value == "RESOLVED"
                and resolution_store is not None
            ):
                stored = resolution_store.get(
                    result.resolution_id
                )

                if stored is None:
                    raise ValueError(
                        "T23 RESOLVED result has no exact store readback."
                    )

                if (
                    stored.resolution_fingerprint
                    != result.resolution_fingerprint
                ):
                    raise ValueError(
                        "T23 store readback fingerprint mismatch."
                    )

                exact_store_readback = True

            clean_resolution = (
                result.decision.value in {"RESOLVED", "READ_ONLY"}
                and result.selected_evidence is not None
                and not result.missing_evidence_ids
                and not result.conflicting_evidence
                and not result.stale_evidence
            )

        except Exception as exc:
            errors.append(
                f"T23 result verification failed: {type(exc).__name__}: {exc}"
            )
            clean_resolution = False

    requirement_records: list[dict[str, Any]] = []

    for requirement in requirements:
        if not isinstance(requirement, Mapping):
            requirement_records.append({
                "traceability_status": "UNKNOWN_INVALID_REQUIREMENT_RECORD",
                "verification_claim": "NOT_VERIFIED",
            })
            continue

        requirement_records.append({
            "requirement_id": requirement.get("requirement_id"),
            "source_pointer": requirement.get("source_pointer"),
            "traceability_status": "UNKNOWN",
            "evidence_resolution_id": None,
            "evidence_ids": [],
            "verification_claim": (
                "NOT_VERIFIED_WITHOUT_REQUIREMENT_BOUND_T23_EVIDENCE"
            ),
        })

    outcome_payload = (
        owner_outcome.to_dict()
        if owner_outcome is not None
        else None
    )

    records = {
        "resolver_owner": "T23_Reference_Evidence_Resolution_Engine",
        "owner_outcome": outcome_payload,
        "resolution_status": decision,
        "resolution_result": resolution_payload,
        "evidence_reference_count": len(references),
        "requirements": requirement_records,
        "resolution_store_readback_verified": exact_store_readback,
        "clean_current_resolution": clean_resolution,
        "registry_owner_reused": True,
        "store_owner_reused": resolution_store is not None,
        "atlas_created_evidence_registry": False,
        "atlas_created_evidence_store": False,
        "second_t23_invocation_by_adapter": False,
    }

    sources = source_references(
        context,
        (
            "t23_models",
            "t23_registry",
            "t23_store",
            "t23_coordinator",
        ),
    )

    if errors:
        status = ModuleStatus.FAILED
    elif result is None:
        status = ModuleStatus.UNKNOWN
    elif clean_resolution and not requirement_records:
        status = ModuleStatus.CURRENT
    else:
        status = ModuleStatus.PARTIAL

    return make_module_result(
        "evidence_intelligence",
        status,
        records=(records,),
        findings=(
            "The existing T23 EvidenceRegistry is the only evidence registry.",
            "The existing T23 ResolutionStore is reused by the shared pipeline.",
            "The exact T23 ResolutionResult is passed to T24 without a second resolution.",
            "A continuity evidence resolution does not prove requirement-level compliance.",
            "Missing, conflicting and stale evidence remain explicitly visible.",
        ),
        sources=sources,
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "resolution_id": (
                result.resolution_id
                if result is not None
                else None
            ),
            "resolution_fingerprint": (
                result.resolution_fingerprint
                if result is not None
                else None
            ),
            "evidence_ids": [
                item.evidence_id
                for item in references
            ],
        },
        errors=tuple(errors),
        metrics={
            "t23_invoked": result is not None,
            "evidence_reference_count": len(references),
            "requirement_count": len(requirement_records),
            "exact_store_readback": exact_store_readback,
        },
    )


__all__ = ["build_evidence_intelligence"]
