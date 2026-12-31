"""Research gate for provenance-aware reuse of HOMIO research evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Mapping
import re


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return None

    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class ResearchRequirement:
    """Research requirements for a requested operation."""

    required: bool = False
    minimum_sources: int = 0
    required_topics: tuple[str, ...] = ()

    # Strict checks are enabled by the Atlas research adapter. Defaults keep
    # existing callers backward-compatible unless they opt into strict reuse.
    require_current_freshness: bool = False
    require_validation_provenance: bool = False
    require_source_identity: bool = False
    required_scope_fingerprint: str | None = None


@dataclass(frozen=True)
class ResearchEvidence:
    """Normalized evidence plus the metadata needed for independent checks."""

    sources: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    verified: bool = False
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ResearchGateResult:
    """Deterministic result returned by the research gate."""

    allowed: bool
    reason: str
    source_count: int
    missing_topics: tuple[str, ...] = ()


class ResearchGate:
    """Evaluate evidence without trusting a verified boolean by itself."""

    def evaluate(
        self,
        requirement: ResearchRequirement,
        evidence: ResearchEvidence | None = None,
        *,
        evaluated_at: datetime | str | None = None,
    ) -> ResearchGateResult:
        if not requirement.required:
            return ResearchGateResult(
                allowed=True,
                reason="research_not_required",
                source_count=(
                    0 if evidence is None else len(
                        normalize_sources(evidence.sources)
                    )
                ),
            )

        if evidence is None:
            return ResearchGateResult(
                allowed=False,
                reason="research_evidence_missing",
                source_count=0,
            )

        sources = normalize_sources(evidence.sources)
        source_count = len(sources)

        if not evidence.verified:
            return ResearchGateResult(
                allowed=False,
                reason="research_evidence_unverified",
                source_count=source_count,
            )

        metadata = evidence.metadata

        if requirement.require_source_identity:
            source_identity = metadata.get("source_identity")

            if (
                not isinstance(source_identity, (list, tuple))
                or not source_identity
                or any(not isinstance(item, Mapping) for item in source_identity)
            ):
                return ResearchGateResult(
                    allowed=False,
                    reason="research_source_identity_missing",
                    source_count=source_count,
                )

        if requirement.required_scope_fingerprint is not None:
            actual_scope = metadata.get("scope_fingerprint")

            if actual_scope != requirement.required_scope_fingerprint:
                return ResearchGateResult(
                    allowed=False,
                    reason="research_scope_mismatch",
                    source_count=source_count,
                )

        if requirement.require_current_freshness:
            freshness_status = metadata.get("freshness_status")
            retrieved_at = _parse_time(metadata.get("retrieved_at"))
            expires_at = _parse_time(metadata.get("expires_at"))
            freshness_rule = metadata.get("freshness_rule")

            max_age = (
                freshness_rule.get("max_age_seconds")
                if isinstance(freshness_rule, Mapping)
                else None
            )

            if (
                freshness_status != "CURRENT"
                or retrieved_at is None
                or expires_at is None
                or isinstance(max_age, bool)
                or not isinstance(max_age, int)
                or max_age <= 0
            ):
                return ResearchGateResult(
                    allowed=False,
                    reason="research_freshness_unknown_or_invalid",
                    source_count=source_count,
                )

            now = (
                datetime.now(timezone.utc)
                if evaluated_at is None
                else _parse_time(
                    evaluated_at.isoformat()
                    if isinstance(evaluated_at, datetime)
                    else evaluated_at
                )
            )

            if now is None:
                return ResearchGateResult(
                    allowed=False,
                    reason="research_gate_time_invalid",
                    source_count=source_count,
                )

            expected_expiry = retrieved_at.timestamp() + max_age

            if (
                retrieved_at > now
                or expires_at <= now
                or expires_at.timestamp() != expected_expiry
            ):
                return ResearchGateResult(
                    allowed=False,
                    reason="research_evidence_stale",
                    source_count=source_count,
                )

        if requirement.require_validation_provenance:
            provenance = metadata.get("validation_provenance")

            if not isinstance(provenance, Mapping):
                return ResearchGateResult(
                    allowed=False,
                    reason="research_validation_provenance_missing",
                    source_count=source_count,
                )

            validator = provenance.get("validator")
            method = provenance.get("method")
            validated_at = _parse_time(provenance.get("validated_at"))
            evidence_fingerprint = provenance.get("evidence_fingerprint")
            stored_evidence_fingerprint = metadata.get(
                "evidence_fingerprint"
            )
            record_fingerprint = metadata.get("record_fingerprint")
            retrieved_at = _parse_time(metadata.get("retrieved_at"))

            if (
                provenance.get("status") != "VERIFIED"
                or not isinstance(validator, str)
                or not validator.strip()
                or not isinstance(method, str)
                or not method.strip()
                or validated_at is None
                or retrieved_at is None
                or validated_at < retrieved_at
                or not isinstance(evidence_fingerprint, str)
                or not _SHA256.fullmatch(evidence_fingerprint)
                or evidence_fingerprint != stored_evidence_fingerprint
                or not isinstance(record_fingerprint, str)
                or not _SHA256.fullmatch(record_fingerprint)
            ):
                return ResearchGateResult(
                    allowed=False,
                    reason="research_validation_provenance_invalid",
                    source_count=source_count,
                )

        if source_count < requirement.minimum_sources:
            return ResearchGateResult(
                allowed=False,
                reason="minimum_source_requirement_not_met",
                source_count=source_count,
            )

        available_topics = {
            topic.strip().casefold()
            for topic in evidence.topics
            if isinstance(topic, str) and topic.strip()
        }

        missing_topics = tuple(
            topic
            for topic in requirement.required_topics
            if topic.strip().casefold() not in available_topics
        )

        if missing_topics:
            return ResearchGateResult(
                allowed=False,
                reason="required_research_topics_missing",
                source_count=source_count,
                missing_topics=missing_topics,
            )

        return ResearchGateResult(
            allowed=True,
            reason="research_requirements_satisfied",
            source_count=source_count,
        )


def normalize_sources(sources: Iterable[str]) -> tuple[str, ...]:
    """Return deterministic, de-duplicated source identifiers."""

    normalized: list[str] = []
    seen: set[str] = set()

    for source in sources:
        value = str(source).strip()
        if not value or value in seen:
            continue

        seen.add(value)
        normalized.append(value)

    return tuple(normalized)
