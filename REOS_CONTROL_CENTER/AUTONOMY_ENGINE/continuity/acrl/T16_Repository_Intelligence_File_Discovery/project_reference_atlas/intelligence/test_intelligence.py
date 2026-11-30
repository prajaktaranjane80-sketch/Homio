"""Test inventory and selective-test adapter reusing T16 and T19."""
from __future__ import annotations

import importlib
import sys
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence

from .contracts import (
    AtlasContext,
    ModuleResult,
    ModuleStatus,
    SourceReference,
    make_module_result,
    normalize_repo_path,
)

T16_PACKAGE = (
    "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
    "T16_Repository_Intelligence_File_Discovery"
)
T19_PACKAGE = (
    "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
    "T19_Intelligent_Test_Selection_Failure_Diagnosis"
)

TEST_NAME_SUFFIXES = (".test.py", ".spec.py", "_test.py")
MAX_TEST_RECORDS = 20_000


def _entries(context: AtlasContext) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for entry in context.tracked_entries:
        path = normalize_repo_path(str(entry.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate tracked path: {path}")
        result[path] = entry

    return result


def _is_test_path(path: str) -> bool:
    name = PurePosixPath(path).name.casefold()
    return (
        name.startswith("test_")
        or name.endswith(TEST_NAME_SUFFIXES)
        or "/tests/" in f"/{path.casefold()}/"
        or path.casefold().startswith("tests/")
    )


def _module_paths(snapshot: Any) -> dict[str, str]:
    modules = getattr(snapshot, "modules", None)
    if modules is None:
        raise ValueError("T16 snapshot does not expose its modules collection")

    result: dict[str, str] = {}
    for module in modules:
        module_name = str(getattr(module, "module_name", "") or "")
        source_path = str(getattr(module, "relative_path", "") or "")
        if module_name and source_path:
            result[module_name] = source_path

    return result


def _resolve_static_import(
    import_name: str,
    module_paths: Mapping[str, str],
) -> str | None:
    normalized = import_name.strip().lstrip(".")
    if normalized in module_paths:
        return module_paths[normalized]

    matches = [
        name
        for name in module_paths
        if normalized.startswith(name + ".")
        or name.startswith(normalized + ".")
    ]
    if not matches:
        return None

    return module_paths[max(matches, key=len)]


def _build_t19_plan(
    context: AtlasContext,
    execution_state_snapshot: Any,
    resume_report: Any,
    impact_report: Any,
    failure_paths: Sequence[str],
) -> dict[str, Any]:
    """Invoke T19 only with its real, type-checked owner inputs."""
    root = str(context.repository_root)
    if root not in sys.path:
        sys.path.insert(0, root)

    state_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T03_State_Reconstruction.state_reconstruction"
    )
    resume_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T12_Resume_Safety_Validation.resume_safety_validation"
    )
    impact_module = importlib.import_module(
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T17_Change_Impact_Dependency_Analysis.impact_models"
    )
    engine_module = importlib.import_module(
        T19_PACKAGE + ".selection_engine"
    )

    expected_inputs = (
        (execution_state_snapshot, state_module.ExecutionStateSnapshot),
        (resume_report, resume_module.ResumeSafetyReport),
        (impact_report, impact_module.ChangeImpactReport),
    )
    for value, expected_type in expected_inputs:
        if not isinstance(value, expected_type):
            raise TypeError(
                f"T19 requires a real {expected_type.__name__} input"
            )

    engine = engine_module.T19TestSelectionEngine(
        context.repository_root
    )
    plan = engine.build_plan(
        context.repository_root,
        execution_state_snapshot,
        resume_report,
        impact_report,
        failure_paths=tuple(failure_paths),
    )

    if not hasattr(plan, "to_dict") or not callable(plan.to_dict):
        raise TypeError("T19 returned a plan without its canonical to_dict()")

    return plan.to_dict()


def build_test_intelligence(
    context: AtlasContext,
    *,
    execution_state_snapshot: Any | None = None,
    resume_report: Any | None = None,
    impact_report: Any | None = None,
    failure_paths: Sequence[str] = (),
) -> ModuleResult:
    """Map repository tests and optionally use T19's real selection contract."""
    entries = _entries(context)
    modules = _module_paths(context.t16_snapshot)

    test_paths = [
        path for path in sorted(entries)
        if _is_test_path(path)
        and str(entries[path].get("mode", "")) in {"100644", "100755"}
    ]

    tests: list[dict[str, Any]] = []
    for path in test_paths[:MAX_TEST_RECORDS]:
        entry = entries[path]
        module = next(
            (
                item for item in getattr(context.t16_snapshot, "modules", ())
                if str(getattr(item, "relative_path", "")) == path
            ),
            None,
        )

        imports = tuple(getattr(module, "imports", ()) or ())
        resolved_sources = sorted({
            target
            for name in imports
            if (target := _resolve_static_import(str(name), modules)) is not None
            and target != path
        })

        tests.append({
            "test_path": path,
            "test_blob_sha": entry.get("object_sha"),
            "test_classification": "TRACKED_TEST_PATH",
            "parse_status": (
                "PARSED_BY_T16"
                if module is not None and bool(getattr(module, "parse_valid", False))
                else "UNKNOWN_OR_NOT_IN_T16_MODULE_SNAPSHOT"
            ),
            "static_imported_source_paths": resolved_sources,
            "coverage_claim": (
                "STATIC_IMPORT_RELATIONSHIP_ONLY_NOT_PROOF_OF_TEST_COVERAGE"
            ),
        })

    inputs_present = all(
        value is not None
        for value in (
            execution_state_snapshot,
            resume_report,
            impact_report,
        )
    )

    t19: dict[str, Any]
    errors: tuple[str, ...] = ()
    findings: list[str] = [
        "Test inventory is based on exact Git-tracked paths and the supplied T16 snapshot.",
        "Static import relationships are not proof of assertions, execution, or passing status.",
    ]

    if inputs_present:
        try:
            t19 = {
                "status": "PLAN_CREATED",
                "plan": _build_t19_plan(
                    context,
                    execution_state_snapshot,
                    resume_report,
                    impact_report,
                    failure_paths,
                ),
            }
            selection_status = ModuleStatus.CURRENT
        except Exception as exc:
            t19 = {
                "status": "FAILED",
                "failure_type": type(exc).__name__,
            }
            selection_status = ModuleStatus.FAILED
            errors = (
                f"T19 selection failed: {type(exc).__name__}.",
            )
    else:
        t19 = {
            "status": "UNKNOWN_MISSING_VALIDATED_T03_T12_T17_INPUTS",
            "engine_invoked": False,
        }
        selection_status = ModuleStatus.UNKNOWN
        findings.append(
            "T19 was not invoked because genuine T03 execution state, "
            "T12 resume safety and T17 impact inputs were not supplied."
        )

    status = (
        ModuleStatus.PARTIAL
        if selection_status is ModuleStatus.CURRENT
        and len(test_paths) > MAX_TEST_RECORDS
        else selection_status
    )

    owner_path = (
        "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
        "T19_Intelligent_Test_Selection_Failure_Diagnosis/selection_engine.py"
    )
    owner_entry = entries.get(owner_path)
    sources: list[SourceReference] = []

    if owner_entry:
        sources.append(SourceReference(
            path=owner_path,
            blob_sha=str(owner_entry.get("object_sha", "")),
            source_commit_sha=context.source_commit_sha,
            authority="EXISTING_T19_TEST_SELECTION_OWNER",
        ))

    payload = {
        "inventory": {
            "source": "GIT_TRACKED_TEST_PATHS",
            "test_count": len(tests),
            "truncated": len(test_paths) > MAX_TEST_RECORDS,
            "tests": tests,
        },
        "selection": {
            "owner": "T19_Intelligent_Test_Selection_Failure_Diagnosis",
            "status": t19.get("status"),
            "result": t19,
        },
        "test_execution": {
            "status": "UNKNOWN_NO_TEST_RUN_EXECUTION_PERFORMED_BY_ATLAS_GENERATOR",
            "passing_test_count": None,
            "failing_test_count": None,
        },
    }

    return make_module_result(
        "test_intelligence",
        status,
        records=(payload,),
        findings=tuple(findings),
        sources=tuple(sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "test_count": len(tests),
            "t19_inputs_present": inputs_present,
        },
        errors=errors,
        metrics={
            "tracked_test_count": len(tests),
            "t19_engine_invoked": inputs_present,
            "static_test_source_links": sum(
                len(item["static_imported_source_paths"])
                for item in tests
            ),
        },
    )


__all__ = ["build_test_intelligence"]
