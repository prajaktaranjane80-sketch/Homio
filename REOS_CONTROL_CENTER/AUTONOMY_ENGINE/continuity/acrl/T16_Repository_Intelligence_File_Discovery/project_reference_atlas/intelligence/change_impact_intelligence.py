
"""Atlas adapter over the canonical T17 owner and shared source delta."""

from __future__ import annotations

from typing import Any, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from .acrl_integration import build_integration_bundle
from .acrl_integration.owner_loader import source_references


def _module_status(value: str) -> ModuleStatus:
    return {
        "CURRENT": ModuleStatus.CURRENT,
        "NOT_APPLICABLE": ModuleStatus.NOT_APPLICABLE,
        "BLOCKED": ModuleStatus.BLOCKED,
        "UNAVAILABLE": ModuleStatus.UNAVAILABLE,
        "FAILED": ModuleStatus.FAILED,
    }.get(value, ModuleStatus.PARTIAL)


def build_change_impact_intelligence(
    context: AtlasContext,
    *,
    changed_paths: Sequence[str] = (),
    deleted_paths: Sequence[str] = (),
    impact_report: Any | None = None,
) -> ModuleResult:
    bundle = build_integration_bundle(context)
    change_context = bundle.change_test_context
    delta = (
        change_context.source_delta
        if change_context is not None
        else None
    )

    outcome = bundle.owner_outcomes.get("T17")
    errors: list[str] = []

    changed = tuple(
        delta.changed_paths if delta is not None else ()
    )
    deleted = tuple(
        delta.deleted_paths if delta is not None else ()
    )

    # A caller cannot silently replace the canonical Git delta with a
    # manually supplied path list.
    if changed_paths and tuple(sorted(set(changed_paths))) != tuple(
        sorted(set(changed))
    ):
        errors.append(
            "Caller changed_paths differ from the verified source delta."
        )

    if deleted_paths and tuple(sorted(set(deleted_paths))) != tuple(
        sorted(set(deleted))
    ):
        errors.append(
            "Caller deleted_paths differ from the verified source delta."
        )

    report = (
        impact_report
        if impact_report is not None
        else (
            change_context.t17_report
            if change_context is not None
            else None
        )
    )

    if report is not None:
        try:
            owners = bundle.state_context.owners
            if not isinstance(
                report,
                owners.t17.ChangeImpactReport,
            ):
                raise TypeError(
                    "Report is not the canonical T17 ChangeImpactReport."
                )

            analyzer = owners.t17.ChangeImpactAnalyzer(
                context.repository_root
            )
            analyzer.validate_report(report)

            if report.state_mutated or report.execution_authorized:
                raise ValueError(
                    "T17 report violates its read-only authority boundary."
                )

            if tuple(report.changed_paths) != changed:
                raise ValueError(
                    "T17 report is not bound to the exact source delta."
                )

        except Exception as exc:
            errors.append(
                f"T17 report validation failed: {type(exc).__name__}: {exc}"
            )
            report = None

    outcome_status = (
        outcome.status
        if outcome is not None
        else "UNAVAILABLE"
    )

    if errors:
        status = ModuleStatus.FAILED
    elif outcome_status == "NOT_APPLICABLE":
        status = ModuleStatus.NOT_APPLICABLE
    elif report is not None and report.ready_for_handoff:
        status = ModuleStatus.CURRENT
    elif outcome_status == "UNAVAILABLE":
        status = ModuleStatus.UNAVAILABLE
    elif outcome_status == "FAILED":
        status = ModuleStatus.FAILED
    elif outcome_status == "BLOCKED":
        status = ModuleStatus.BLOCKED
    else:
        status = ModuleStatus.PARTIAL

    delta_data = (
        delta.to_dict()
        if delta is not None
        else {
            "status": "UNKNOWN",
            "changed_paths": [],
            "deleted_paths": [],
            "reason": "No validated source delta is available.",
        }
    )

    records = {
        "source_owner": "T17_Change_Impact_Dependency_Analysis",
        "owner_outcome": (
            outcome.to_dict()
            if outcome is not None
            else None
        ),
        "source_delta": delta_data,
        "impact_status": (
            report.decision.value
            if report is not None
            else outcome_status
        ),
        "impact_report": (
            report.to_dict()
            if report is not None
            else None
        ),
        "t17_engine_invoked": report is not None,
        "ready_for_handoff": (
            report.ready_for_handoff
            if report is not None
            else False
        ),
        "state_mutated": False,
        "execution_authorized": False,
    }

    return make_module_result(
        "change_impact_intelligence",
        status,
        records=(records,),
        findings=(
            "The existing T17 ChangeImpactAnalyzer is the only impact engine.",
            "The previous Atlas baseline and exact source delta come from Git history.",
            "The generated Atlas artifact is excluded from source-change classification.",
            "Deleted files remain separate from existing changed-file inputs.",
            "T17 decisions cannot authorize execution or mutate state.",
        ),
        sources=source_references(
            context,
            ("t17",),
        ),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "source_delta": delta_data,
            "t17_report_fingerprint": (
                report.fingerprint
                if report is not None
                else None
            ),
        },
        errors=tuple(errors),
        metrics={
            "changed_path_count": len(changed),
            "deleted_path_count": len(deleted),
            "t17_engine_invoked": report is not None,
            "t17_ready_for_handoff": (
                report.ready_for_handoff
                if report is not None
                else False
            ),
        },
    )


__all__ = ["build_change_impact_intelligence"]
