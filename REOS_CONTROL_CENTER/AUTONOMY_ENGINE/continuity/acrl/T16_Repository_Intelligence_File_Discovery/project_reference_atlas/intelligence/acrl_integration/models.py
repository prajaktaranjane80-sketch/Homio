from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ..contracts import ModuleResult


def owner_exception_status(exc: Exception) -> str:
    """Map an owner exception to the stable Atlas outcome vocabulary."""

    if isinstance(
        exc,
        (
            ImportError,
            ModuleNotFoundError,
            FileNotFoundError,
            NotADirectoryError,
        ),
    ):
        return "UNAVAILABLE"

    if isinstance(
        exc,
        (
            TypeError,
            ValueError,
            KeyError,
            AttributeError,
            IndexError,
            UnicodeError,
            SyntaxError,
        ),
    ):
        return "MALFORMED"

    return "FAILED"


@dataclass(frozen=True, slots=True)
class OwnerOutcome:
    owner: str
    status: str
    source_paths: tuple[str, ...] = ()
    decision: str | None = None
    result_fingerprint: str | None = None
    reason: str = ""
    error_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner": self.owner,
            "status": self.status,
            "source_paths": list(self.source_paths),
            "decision": self.decision,
            "result_fingerprint": self.result_fingerprint,
            "reason": self.reason,
            "error_type": self.error_type,
        }


@dataclass(frozen=True, slots=True)
class StateContext:
    owners: Any
    state: Mapping[str, Any]
    state_blob_sha: str
    dna: Any
    architecture: Any
    execution: Any
    gate: Any
    dependency_map: Any
    checkpoint: Any
    state_identity: Any
    integrity_snapshot: Any
    integrity_report: Any
    git_snapshot: Any
    bootstrap: Any

    @property
    def project_fingerprint(self) -> str:
        return self.state_identity.semantic_sha256

    @property
    def state_fingerprint(self) -> str:
        return self.integrity_snapshot.overall_fingerprint


@dataclass(frozen=True, slots=True)
class ResumeContext:
    t12_report: Any
    t14_assessment: Any
    live_snapshot: Mapping[str, Any]
    status: str
    errors: tuple[str, ...] = ()
    t14_status: str = "UNKNOWN"
    t14_reason: str = ""
    t14_error_type: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeTestContext:
    t17_report: Any
    t19_plan: Any
    source_delta: Any
    t17_status: str
    t19_status: str
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EvidenceContinuityContext:
    t23_result: Any
    t24_result: Any
    resolution_store: Any
    evidence_items: tuple[Any, ...]
    status: str
    errors: tuple[str, ...] = ()
    t23_status: str = "UNKNOWN"
    t23_reason: str = ""
    t23_error_type: str | None = None
    t24_status: str = "UNKNOWN"
    t24_reason: str = ""
    t24_error_type: str | None = None


@dataclass(frozen=True, slots=True)
class PipelineBundle:
    cache_key: str
    owner_outcomes: Mapping[str, OwnerOutcome]
    module_results: Mapping[str, ModuleResult]
    state_context: StateContext | None
    resume_context: ResumeContext | None
    change_test_context: ChangeTestContext | None
    evidence_continuity_context: EvidenceContinuityContext | None
    errors: tuple[str, ...] = ()

    def module(self, name: str) -> ModuleResult:
        result = self.module_results.get(name)
        if result is None:
            raise KeyError(
                f"Integration module is not available: {name}"
            )
        return result
