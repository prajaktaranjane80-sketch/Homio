"""Atlas adapter over the canonical T17 owner and verified Git source identity."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Callable

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    make_module_result,
)
from .acrl_integration import build_integration_bundle
from .acrl_integration.owner_loader import source_references


_GIT_BLOB_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_EXPECTED_T17_CASE_MISMATCH = (
    "T17: ValueError: T17 changed-path identity differs from the exact Git delta."
)


class _T17PathIdentityError(ValueError):
    """The typed T17 report cannot be bound to the exact current Git tree."""


class _T17PathIdentityAmbiguity(_T17PathIdentityError):
    """More than one exact Git path maps to the same T17 path identity."""


def _build_t17_source_path_bindings(
    *,
    tracked_entries: Sequence[Mapping[str, Any]],
    changed_paths: Sequence[str],
    report_paths: Sequence[str],
    path_blob_shas: Mapping[str, str],
    normalize_path: Callable[[str], str],
    report_ready_for_handoff: bool = False,
    impact_paths: Sequence[str] = (),
    dependency_paths: Sequence[str] = (),
) -> dict[str, Any]:
    """Reconcile T17's normalized paths with exact Git paths and blob SHAs.

    T17's existing T16 path normalizer lowercases paths. Git's source delta
    retains their exact case. This adapter boundary proves a unique mapping
    back to the current Git tree; it does not change T17's owner contract.
    """
    if not isinstance(path_blob_shas, Mapping):
        raise _T17PathIdentityError(
            "The verified source delta has no exact path-to-blob mapping."
        )

    exact_entries: dict[str, Mapping[str, Any]] = {}
    normalized_paths: dict[str, set[str]] = {}

    for entry in tracked_entries:
        if not isinstance(entry, Mapping):
            raise _T17PathIdentityError(
                "The Git tree contains a malformed tracked-entry record."
            )

        git_path = entry.get("path")
        if not isinstance(git_path, str) or not git_path:
            raise _T17PathIdentityError(
                "The Git tree contains a missing or invalid exact path."
            )

        if git_path in exact_entries:
            raise _T17PathIdentityError(
                f"The Git tree contains a duplicate exact path: {git_path}"
            )

        t17_path = normalize_path(git_path)
        if (
            not isinstance(t17_path, str)
            or not t17_path
            or normalize_path(t17_path) != t17_path
        ):
            raise _T17PathIdentityError(
                f"T17 returned an invalid normalized identity for {git_path}."
            )

        exact_entries[git_path] = entry
        normalized_paths.setdefault(t17_path, set()).add(git_path)

    exact_changed_paths = tuple(changed_paths)
    if any(
        not isinstance(path, str) or not path
        for path in exact_changed_paths
    ):
        raise _T17PathIdentityError(
            "The verified source delta contains an invalid changed path."
        )

    if len(exact_changed_paths) != len(set(exact_changed_paths)):
        raise _T17PathIdentityError(
            "The verified source delta contains duplicate exact changed paths."
        )

    expected_report_paths = tuple(sorted({
        normalize_path(path)
        for path in exact_changed_paths
    }))
    if tuple(report_paths) != expected_report_paths:
        raise _T17PathIdentityError(
            "T17 report paths do not match the normalized exact Git source delta."
        )

    changed_bindings: list[dict[str, str]] = []
    for git_path in exact_changed_paths:
        t17_path = normalize_path(git_path)
        candidates = normalized_paths.get(t17_path, set())

        if len(candidates) > 1:
            raise _T17PathIdentityAmbiguity(
                f"Case-normalized Git path is ambiguous: {t17_path}"
            )

        if not candidates or next(iter(candidates)) != git_path:
            raise _T17PathIdentityError(
                "The exact changed Git path cannot be uniquely resolved "
                f"from T17 identity: {git_path}"
            )

        entry = exact_entries[git_path]
        if (
            entry.get("mode") not in {"100644", "100755"}
            or entry.get("object_type") != "blob"
        ):
            raise _T17PathIdentityError(
                f"Changed path is not a current regular Git blob: {git_path}"
            )

        blob_sha = path_blob_shas.get(git_path)
        if (
            not isinstance(blob_sha, str)
            or not _GIT_BLOB_SHA1.fullmatch(blob_sha)
            or blob_sha != entry.get("object_sha")
        ):
            raise _T17PathIdentityError(
                f"Exact Git blob provenance is missing or mismatched: {git_path}"
            )

        changed_bindings.append({
            "git_path": git_path,
            "t17_path": t17_path,
            "blob_sha": blob_sha,
        })

    impact_bindings: list[dict[str, str]] = []
    if report_ready_for_handoff:
        references = set(impact_paths)
        references.update(dependency_paths)

        for t17_path in sorted(references):
            if not isinstance(t17_path, str) or not t17_path:
                raise _T17PathIdentityError(
                    "A ready T17 report contains an invalid impact path."
                )

            normalized = normalize_path(t17_path)
            candidates = normalized_paths.get(normalized, set())

            if len(candidates) > 1:
                raise _T17PathIdentityAmbiguity(
                    f"Case-normalized impact path is ambiguous: {normalized}"
                )

            if not candidates:
                raise _T17PathIdentityError(
                    "A ready T17 impact path has no exact Git-tree binding: "
                    f"{t17_path}"
                )

            exact_path = next(iter(candidates))
            entry = exact_entries[exact_path]
            blob_sha = entry.get("object_sha")

            if (
                entry.get("mode") not in {"100644", "100755"}
                or entry.get("object_type") != "blob"
                or not isinstance(blob_sha, str)
                or not _GIT_BLOB_SHA1.fullmatch(blob_sha)
            ):
                raise _T17PathIdentityError(
                    "A ready T17 impact path has no valid regular Git blob: "
                    f"{exact_path}"
                )

            impact_bindings.append({
                "git_path": exact_path,
                "t17_path": normalized,
                "blob_sha": blob_sha,
            })

    binding_status = (
        "EXACT"
        if all(
            item["git_path"] == item["t17_path"]
            for item in changed_bindings
        )
        else "CASE_NORMALIZED_UNIQUE"
    )

    return {
        "status": binding_status,
        "changed_path_bindings": changed_bindings,
        "impact_path_bindings": impact_bindings,
    }


def _is_recoverable_t17_case_normalization_mismatch(
    errors: Sequence[str],
    owner_status: str,
) -> bool:
    """Recover only the one known case-normalization mismatch after proof."""
    t17_errors = tuple(
        error
        for error in errors
        if isinstance(error, str) and error.startswith("T17:")
    )
    return (
        owner_status == "MALFORMED"
        and t17_errors == (_EXPECTED_T17_CASE_MISMATCH,)
    )


def build_change_impact_intelligence(
    context: AtlasContext,
    *,
    changed_paths: Sequence[str] = (),
    deleted_paths: Sequence[str] = (),
    impact_report: Any | None = None,
) -> ModuleResult:
    bundle = build_integration_bundle(context)
    change_context = bundle.change_test_context
    delta = change_context.source_delta if change_context is not None else None
    outcome = bundle.owner_outcomes.get("T17")

    errors: list[str] = []
    identity_blocked = False
    identity_block_reason: str | None = None
    source_identity: dict[str, Any] | None = None

    changed = tuple(delta.changed_paths if delta is not None else ())
    deleted = tuple(delta.deleted_paths if delta is not None else ())

    if changed_paths and tuple(sorted(set(changed_paths))) != tuple(sorted(set(changed))):
        errors.append(
            "Caller changed_paths differ from the verified source delta."
        )

    if deleted_paths and tuple(sorted(set(deleted_paths))) != tuple(sorted(set(deleted))):
        errors.append(
            "Caller deleted_paths differ from the verified source delta."
        )

    report = (
        impact_report
        if impact_report is not None
        else (change_context.t17_report if change_context is not None else None)
    )

    outcome_status = outcome.status if outcome is not None else "UNAVAILABLE"
    effective_outcome_status = outcome_status
    normalization_recovered = False

    change_errors = change_context.errors if change_context is not None else ()
    t17_errors = tuple(
        item for item in change_errors
        if isinstance(item, str) and item.startswith("T17:")
    )

    if report is not None:
        try:
            if bundle.state_context is None:
                raise ValueError(
                    "Canonical ACRL state context is unavailable for T17 validation."
                )

            owners = bundle.state_context.owners
            if not isinstance(report, owners.t17.ChangeImpactReport):
                raise TypeError(
                    "Report is not the canonical T17 ChangeImpactReport."
                )

            analyzer = owners.t17.ChangeImpactAnalyzer(context.repository_root)
            analyzer.validate_report(report)

            if report.state_mutated or report.execution_authorized:
                raise ValueError(
                    "T17 report violates its read-only authority boundary."
                )

            if delta is None or delta.status != "CURRENT":
                raise ValueError(
                    "A T17 report cannot be bound without a current verified Git source delta."
                )

            if (
                delta.current_source_commit_sha != context.source_commit_sha
                or context.source_commit_sha != context.branch_tip_sha
            ):
                raise ValueError(
                    "T17 source delta is not bound to the exact current branch-tip commit."
                )

            impact_paths = tuple(
                item.relative_path for item in report.impacts
            )
            dependency_paths = tuple(
                path
                for item in report.dependency_impacts
                for path in (item.changed_path, item.impacted_path)
            )

            source_identity = {
                **_build_t17_source_path_bindings(
                    tracked_entries=context.tracked_entries,
                    changed_paths=changed,
                    report_paths=tuple(report.changed_paths),
                    path_blob_shas=delta.path_blob_shas,
                    normalize_path=owners.t17.normalize_repository_path,
                    report_ready_for_handoff=bool(report.ready_for_handoff),
                    impact_paths=impact_paths,
                    dependency_paths=dependency_paths,
                ),
                "repository": context.repository,
                "branch": context.branch,
                "source_commit_sha": context.source_commit_sha,
                "source_tree_sha": context.source_tree_sha,
                "delta_base_commit_sha": delta.previous_source_commit_sha,
            }

        except _T17PathIdentityAmbiguity as exc:
            identity_blocked = True
            identity_block_reason = str(exc)
        except Exception as exc:
            errors.append(
                f"T17 report/source validation failed: {type(exc).__name__}: {exc}"
            )
            report = None

    elif outcome_status == "MALFORMED" and not t17_errors:
        errors.append(
            "T17 owner reported MALFORMED without a preserved owner diagnostic."
        )

    if (
        report is not None
        and source_identity is not None
        and _is_recoverable_t17_case_normalization_mismatch(
            change_errors,
            outcome_status,
        )
    ):
        normalization_recovered = True
        effective_outcome_status = (
            "CURRENT" if report.ready_for_handoff else "PARTIAL"
        )
    elif t17_errors:
        errors.extend(t17_errors)

    if outcome_status == "MALFORMED" and not normalization_recovered:
        errors.append(
            "T17 owner outcome remains MALFORMED because exact Git path identity was not safely reconciled."
        )

    if identity_blocked:
        status = ModuleStatus.BLOCKED
    elif errors:
        status = ModuleStatus.FAILED
    elif outcome_status == "NOT_APPLICABLE":
        status = ModuleStatus.NOT_APPLICABLE
    elif effective_outcome_status == "UNAVAILABLE":
        status = ModuleStatus.UNAVAILABLE
    elif effective_outcome_status == "FAILED":
        status = ModuleStatus.FAILED
    elif effective_outcome_status == "BLOCKED":
        status = ModuleStatus.BLOCKED
    elif (
        report is not None
        and report.ready_for_handoff
        and effective_outcome_status == "CURRENT"
    ):
        status = ModuleStatus.CURRENT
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

    reported_outcome = outcome.to_dict() if outcome is not None else None
    effective_outcome = (
        {
            **reported_outcome,
            "status": effective_outcome_status,
            "reported_status": outcome_status,
            "normalization_recovered": normalization_recovered,
        }
        if reported_outcome is not None
        else None
    )

    required_owner_outcomes = {
        key: bundle.owner_outcomes[key].to_dict()
        for key in ("T16", "T17", "T19", "T23", "T07", "T14", "T24")
        if key in bundle.owner_outcomes
    }

    t19_attempted = bool(
        change_context is not None
        and (
            change_context.t19_plan is not None
            or any(
                isinstance(item, str) and item.startswith("T19:")
                for item in change_context.errors
            )
        )
    )

    records = {
        "source_owner": "T17_Change_Impact_Dependency_Analysis",
        "reported_owner_outcome": reported_outcome,
        "reported_owner_errors": list(t17_errors),
        "effective_owner_outcome": effective_outcome,
        "required_owner_outcomes": required_owner_outcomes,
        "source_delta": delta_data,
        "source_identity_reconciliation": source_identity,
        "source_identity_block_reason": identity_block_reason,
        "impact_status": (
            report.decision.value if report is not None else outcome_status
        ),
        "impact_report": report.to_dict() if report is not None else None,
        "t17_engine_invoked": report is not None,
        "t17_ready_for_handoff": (
            report.ready_for_handoff if report is not None else False
        ),
        "t17_case_normalization_recovered": normalization_recovered,
        "t19_engine_invoked": t19_attempted,
        "t19_plan_decision": (
            change_context.t19_plan.decision.value
            if change_context is not None and change_context.t19_plan is not None
            else None
        ),
        "t19_owner_outcome": (
            bundle.owner_outcomes["T19"].to_dict()
            if "T19" in bundle.owner_outcomes
            else None
        ),
        "state_mutated": False,
        "execution_authorized": False,
    }

    findings = [
        "The existing T17 ChangeImpactAnalyzer is the only impact engine.",
        "The exact Git source delta is reconciled to T17 normalized paths through a unique current-tree path and blob-SHA binding.",
        "Case-normalization is accepted only when one exact Git path maps to each T17 path; collisions remain blocked.",
        "The previous Atlas baseline and exact source delta come from Git history.",
        "The generated Atlas artifact is excluded from source-change classification.",
        "Deleted files remain separate from existing changed-file inputs.",
        "T17 decisions cannot authorize execution or mutate state.",
    ]
    if identity_block_reason:
        findings.append(
            "T17 handoff remains blocked because exact Git path identity is ambiguous."
        )
    if normalization_recovered:
        findings.append(
            "The known T17 lowercase-path mismatch was reconciled without hiding the originally reported MALFORMED owner outcome."
        )

    return make_module_result(
        "change_impact_intelligence",
        status,
        records=(records,),
        findings=tuple(findings),
        sources=source_references(context, ("t17",)),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "source_delta": delta_data,
            "source_identity_reconciliation": source_identity,
            "t17_report_fingerprint": (
                report.fingerprint if report is not None else None
            ),
        },
        errors=tuple(errors),
        metrics={
            "changed_path_count": len(changed),
            "deleted_path_count": len(deleted),
            "t17_engine_invoked": report is not None,
            "t17_ready_for_handoff": (
                report.ready_for_handoff if report is not None else False
            ),
            "t17_case_normalization_recovered": normalization_recovered,
            "t19_engine_invoked": t19_attempted,
            "t16_t17_t19_t23_and_continuity_outcomes_present": len(required_owner_outcomes) == 7,
        },
    )


__all__ = [
    "build_change_impact_intelligence",
    "_build_t17_source_path_bindings",
    "_is_recoverable_t17_case_normalization_mismatch",
    "_T17PathIdentityAmbiguity",
    "_T17PathIdentityError",
]
