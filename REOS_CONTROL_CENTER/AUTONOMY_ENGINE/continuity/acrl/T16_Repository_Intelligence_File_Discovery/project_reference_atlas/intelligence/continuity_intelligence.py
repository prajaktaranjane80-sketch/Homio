
"""Atlas continuity projection over existing T07, T14 and T24 owners."""

from __future__ import annotations

import re
from typing import Any

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from .acrl_integration import build_integration_bundle
from .acrl_integration.owner_loader import source_references


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def build_continuity_intelligence(
    context: AtlasContext,
    *,
    bootstrap_result: Any | None = None,
    resume_assessment: Any | None = None,
    continuity_result: Any | None = None,
) -> ModuleResult:
    bundle = build_integration_bundle(context)

    state_context = bundle.state_context
    resume_context = bundle.resume_context
    evidence_context = bundle.evidence_continuity_context

    if state_context is None:
        return make_module_result(
            "continuity_intelligence",
            ModuleStatus.UNKNOWN,
            records=({
                "owner_results": {},
                "new_chat_resume_acceptance": "UNKNOWN",
                "reason": "Canonical state reconstruction is unavailable.",
            },),
            findings=(
                "T07/T14/T24 cannot be validated without canonical state.",
            ),
            input_payload={
                "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            },
            errors=bundle.errors,
            metrics={
                "bootstrap_validated": False,
                "resume_assessment_validated": False,
                "continuity_result_validated": False,
                "external_new_chat_acceptance": False,
            },
        )

    owners = state_context.owners

    bootstrap = (
        bootstrap_result
        if bootstrap_result is not None
        else state_context.bootstrap
    )

    assessment = (
        resume_assessment
        if resume_assessment is not None
        else (
            resume_context.t14_assessment
            if resume_context is not None
            else None
        )
    )

    recovery = (
        continuity_result
        if continuity_result is not None
        else (
            evidence_context.t24_result
            if evidence_context is not None
            else None
        )
    )

    errors: list[str] = []
    findings: list[str] = []

    validated: dict[str, Any] = {
        "T07": None,
        "T14": None,
        "T24": None,
    }

    # T07 exact type, canonical integrity and resume validation.
    try:
        if bootstrap is None:
            findings.append(
                "T07 BootstrapContext is unavailable."
            )
        elif not isinstance(
            bootstrap,
            owners.t07.BootstrapContext,
        ):
            raise TypeError(
                "T07 result is not the canonical BootstrapContext."
            )
        else:
            if not bootstrap.verify_integrity():
                raise ValueError(
                    "T07 bootstrap integrity verification failed."
                )

            owners.t07.NewChatBootstrapEngine.validate_for_resume(
                bootstrap
            )

            validated["T07"] = bootstrap.to_dict()
            findings.append(
                "T07 BootstrapContext passed exact owner-type and integrity validation."
            )

    except Exception as exc:
        errors.append(
            f"T07: {type(exc).__name__}: {exc}"
        )

    # T14 is a derived cache assessment, not execution authority.
    try:
        if assessment is None:
            findings.append(
                "T14 ResumeAssessment is unavailable."
            )
        elif not isinstance(
            assessment,
            owners.t14.ResumeAssessment,
        ):
            raise TypeError(
                "T14 result is not the canonical ResumeAssessment."
            )
        else:
            validated["T14"] = assessment.to_dict()
            findings.append(
                "T14 ResumeAssessment passed exact owner-type validation."
            )

    except Exception as exc:
        errors.append(
            f"T14: {type(exc).__name__}: {exc}"
        )

    # T24 exact result identity and fingerprints.
    try:
        if recovery is None:
            findings.append(
                "T24 ContinuityResult is unavailable."
            )
        elif not isinstance(
            recovery,
            owners.t24_models.ContinuityResult,
        ):
            raise TypeError(
                "T24 result is not the canonical ContinuityResult."
            )
        else:
            if not _SHA256.fullmatch(
                str(recovery.request_fingerprint)
            ):
                raise ValueError(
                    "T24 request fingerprint is invalid."
                )

            if not _SHA256.fullmatch(
                str(recovery.recovery_fingerprint)
            ):
                raise ValueError(
                    "T24 recovery fingerprint is invalid."
                )

            if (
                recovery.decision.value in {"RECOVERED", "READ_ONLY"}
                and recovery.snapshot is None
            ):
                raise ValueError(
                    "T24 recovered result has no continuity snapshot."
                )

            validated["T24"] = recovery.to_dict()
            findings.append(
                "T24 ContinuityResult passed exact owner-type and fingerprint validation."
            )

    except Exception as exc:
        errors.append(
            f"T24: {type(exc).__name__}: {exc}"
        )

    outcomes = {
        key: (
            bundle.owner_outcomes[key].to_dict()
            if key in bundle.owner_outcomes
            else None
        )
        for key in ("T07", "T14", "T24")
    }

    availability = {
        "T07": validated["T07"] is not None,
        "T14": validated["T14"] is not None,
        "T24": validated["T24"] is not None,
    }

    full_internal_result = all(availability.values())
    recovered = (
        recovery is not None
        and recovery.decision.value in {"RECOVERED", "READ_ONLY"}
    )

    record = {
        "owner_outcomes": outcomes,
        "validated_results": validated,
        "owner_result_availability": availability,
        "supplied_owner_result_count": sum(availability.values()),
        "required_owner_result_count": 3,
        "t24_decision": (
            recovery.decision.value
            if recovery is not None
            else "UNKNOWN"
        ),
        "t24_recovery_fingerprint": (
            recovery.recovery_fingerprint
            if recovery is not None
            else None
        ),
        "internal_continuity_recovered": recovered,
        "new_chat_resume_acceptance": (
            "UNKNOWN_REQUIRES_REAL_NEW_CHAT_TEST"
        ),
        "atlas_created_checkpoint": False,
        "atlas_created_resume_cache": False,
        "state_mutated": False,
        "gate_advanced": False,
        "execution_authorized": False,
    }

    sources = source_references(
        context,
        (
            "t07",
            "t14",
            "t24_models",
            "t24_coordinator",
        ),
    )

    # Internal owner success is not external ChatGPT new-chat proof.
    # Keep the module PARTIAL until the separate external acceptance test.
    if errors:
        status = ModuleStatus.PARTIAL
    elif full_internal_result:
        status = ModuleStatus.PARTIAL
    else:
        status = ModuleStatus.UNKNOWN

    return make_module_result(
        "continuity_intelligence",
        status,
        records=(record,),
        findings=tuple(findings) + (
            "T07, T14 and T24 remain the sole continuity owners.",
            "An uninitialized or invalid T14 manifest cannot authorize FAST_RESUME.",
            "T24 recovery does not mutate state or advance the Control Center gate.",
            "A real new ChatGPT conversation test is still required for external acceptance.",
        ),
        sources=sources,
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t07_bootstrap_fingerprint": (
                bootstrap.fingerprint
                if bootstrap is not None
                else None
            ),
            "t14_resume_decision": (
                assessment.decision.value
                if assessment is not None
                else None
            ),
            "t24_recovery_fingerprint": (
                recovery.recovery_fingerprint
                if recovery is not None
                else None
            ),
        },
        errors=tuple(errors),
        metrics={
            "t07_bootstrap_validated": availability["T07"],
            "t14_assessment_validated": availability["T14"],
            "t24_result_validated": availability["T24"],
            "internal_continuity_recovered": recovered,
            "external_new_chat_acceptance": False,
        },
    )


__all__ = ["build_continuity_intelligence"]
