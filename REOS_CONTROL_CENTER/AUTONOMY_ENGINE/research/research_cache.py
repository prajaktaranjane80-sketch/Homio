from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping, Sequence


CACHE_SCHEMA_VERSION = "2.0"
CACHE_RECORD_PREFIX = "research:v2:"
MAX_CACHE_BYTES = 20_000_000
MAX_FINDING_BYTES = 16_384


class ResearchCacheError(RuntimeError):
    """Base error for research cache operations."""


class ResearchCacheCorruptError(ResearchCacheError):
    """The cache exists but cannot be trusted as a JSON object."""


class ResearchCacheValidationError(ResearchCacheError):
    """A reusable research record does not satisfy its data contract."""


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(
        _canonical_json(value).encode("utf-8")
    ).hexdigest()


def _parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ResearchCacheValidationError(
                "Timestamp must be a valid ISO-8601 value."
            ) from exc
    else:
        raise ResearchCacheValidationError(
            "Timestamp is missing or malformed."
        )

    if parsed.tzinfo is None:
        raise ResearchCacheValidationError(
            "Timestamp must include a timezone."
        )

    return parsed.astimezone(timezone.utc)


def _time_text(value: datetime) -> str:
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _normalize_scope(scope: Mapping[str, Any] | str) -> dict[str, Any]:
    if isinstance(scope, str):
        value: dict[str, Any] = {"scope": scope.strip()}
    elif isinstance(scope, Mapping):
        value = dict(scope)
    else:
        raise ResearchCacheValidationError(
            "Research scope must be a non-empty string or mapping."
        )

    if not value:
        raise ResearchCacheValidationError(
            "Research scope cannot be empty."
        )

    try:
        return json.loads(_canonical_json(value))
    except (TypeError, ValueError) as exc:
        raise ResearchCacheValidationError(
            "Research scope must contain JSON-compatible values."
        ) from exc


def _normalize_sources(
    sources: Sequence[str | Mapping[str, Any]],
    *,
    label: str,
) -> list[dict[str, Any]]:
    if (
        not isinstance(sources, Sequence)
        or isinstance(sources, (str, bytes))
    ):
        raise ResearchCacheValidationError(
            f"{label} must be a sequence."
        )

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()

    identity_keys = (
        "url",
        "uri",
        "reference",
        "path",
        "source_id",
        "id",
        "source_name",
    )

    for item in sources:
        if isinstance(item, str):
            record = {"reference": item.strip()}
        elif isinstance(item, Mapping):
            record = dict(item)
        else:
            raise ResearchCacheValidationError(
                f"{label} contains an unsupported source identity."
            )

        if not any(
            isinstance(record.get(key), str)
            and record[key].strip()
            for key in identity_keys
        ):
            raise ResearchCacheValidationError(
                f"{label} contains a source without a stable identity."
            )

        try:
            encoded = _canonical_json(record)
        except (TypeError, ValueError) as exc:
            raise ResearchCacheValidationError(
                f"{label} contains non-JSON source metadata."
            ) from exc

        if encoded in seen:
            continue

        seen.add(encoded)
        normalized.append(json.loads(encoded))

    normalized.sort(key=_canonical_json)
    return normalized


def _source_tokens(value: Any) -> set[str]:
    if isinstance(value, str):
        token = value.strip()
        return {token} if token else set()

    if not isinstance(value, Mapping):
        return set()

    keys = (
        "path",
        "url",
        "uri",
        "reference",
        "source_id",
        "id",
        "blob_sha",
    )

    return {
        item.strip()
        for key in keys
        if isinstance((item := value.get(key)), str)
        and item.strip()
    }


class ResearchCache:
    """Existing JSON research cache with provenance-aware reuse.

    The legacy put/get interface remains available. New reusable findings use
    a namespaced, deterministic key and an integrity-checked record envelope.
    The cache does not become a second research database.
    """

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        if self.path.is_symlink():
            raise ResearchCacheCorruptError(
                "Research cache symlinks are not accepted."
            )

        if not self.path.exists():
            return {}

        if not self.path.is_file():
            raise ResearchCacheCorruptError(
                "Research cache is not a regular file."
            )

        try:
            raw = self.path.read_bytes()
        except OSError as exc:
            raise ResearchCacheCorruptError(
                "Research cache cannot be read."
            ) from exc

        if len(raw) > MAX_CACHE_BYTES:
            raise ResearchCacheCorruptError(
                "Research cache exceeds the configured byte limit."
            )

        try:
            payload = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ResearchCacheCorruptError(
                "Research cache is corrupt; it is not an empty valid cache."
            ) from exc

        if not isinstance(payload, dict):
            raise ResearchCacheCorruptError(
                "Research cache root must be a JSON object."
            )

        if any(not isinstance(key, str) for key in payload):
            raise ResearchCacheCorruptError(
                "Research cache keys must be strings."
            )

        return payload

    def _write(self, payload: Mapping[str, Any]) -> None:
        try:
            encoded = (
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                    allow_nan=False,
                )
                + "\n"
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise ResearchCacheValidationError(
                "Research cache payload is not JSON-compatible."
            ) from exc

        if len(encoded) > MAX_CACHE_BYTES:
            raise ResearchCacheValidationError(
                "Research cache write exceeds the configured byte limit."
            )

        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = None
        temporary_path: str | None = None

        try:
            descriptor, temporary_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=str(self.path.parent),
            )

            with os.fdopen(
                descriptor,
                "wb",
            ) as handle:
                descriptor = None
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())

            os.replace(temporary_path, self.path)
            temporary_path = None

        except OSError as exc:
            raise ResearchCacheError(
                "Research cache could not be atomically written."
            ) from exc

        finally:
            if descriptor is not None:
                os.close(descriptor)

            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass

    # ------------------------------------------------------------------
    # Backward-compatible legacy interface
    # ------------------------------------------------------------------

    def put(self, key: str, value: dict[str, Any]) -> None:
        if not isinstance(key, str) or not key.strip():
            raise ResearchCacheValidationError(
                "Legacy cache key must be non-empty."
            )

        if not isinstance(value, dict):
            raise ResearchCacheValidationError(
                "Legacy cache value must be a dictionary."
            )

        payload = self._load()
        payload[key] = value
        self._write(payload)

    def get(self, key: str) -> Any:
        if not isinstance(key, str) or not key.strip():
            raise ResearchCacheValidationError(
                "Legacy cache key must be non-empty."
            )

        return self._load().get(key)

    # ------------------------------------------------------------------
    # Provenance-aware reusable research records
    # ------------------------------------------------------------------

    @staticmethod
    def _input_identity(
        *,
        query: str,
        category: str,
        requirement_id: str | None,
        scope: Mapping[str, Any] | str,
        input_source_identity: Sequence[str | Mapping[str, Any]],
    ) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise ResearchCacheValidationError(
                "Research query must be non-empty."
            )

        if not isinstance(category, str) or not category.strip():
            raise ResearchCacheValidationError(
                "Research category must be non-empty."
            )

        normalized_query = " ".join(query.casefold().split())
        normalized_category = category.strip().casefold()

        normalized_scope = _normalize_scope(scope)
        normalized_inputs = _normalize_sources(
            input_source_identity,
            label="input_source_identity",
        )

        if not normalized_inputs:
            raise ResearchCacheValidationError(
                "Reusable research requires input source identity."
            )

        query_fingerprint = _fingerprint({
            "query": normalized_query,
            "category": normalized_category,
            "requirement_id": requirement_id,
        })

        scope_fingerprint = _fingerprint(normalized_scope)
        input_source_fingerprint = _fingerprint(normalized_inputs)

        input_fingerprint = _fingerprint({
            "query_fingerprint": query_fingerprint,
            "scope_fingerprint": scope_fingerprint,
            "input_source_fingerprint": input_source_fingerprint,
        })

        return {
            "query": normalized_query,
            "category": normalized_category,
            "requirement_id": requirement_id,
            "scope": normalized_scope,
            "scope_fingerprint": scope_fingerprint,
            "input_source_identity": normalized_inputs,
            "input_source_fingerprint": input_source_fingerprint,
            "query_fingerprint": query_fingerprint,
            "input_fingerprint": input_fingerprint,
            "cache_key": CACHE_RECORD_PREFIX + input_fingerprint,
        }

    def put_reusable(
        self,
        *,
        query: str,
        category: str,
        scope: Mapping[str, Any] | str,
        input_source_identity: Sequence[str | Mapping[str, Any]],
        source_identity: Sequence[str | Mapping[str, Any]],
        finding: Mapping[str, Any],
        retrieved_at: str | datetime,
        freshness_rule: Mapping[str, Any],
        validation_provenance: Mapping[str, Any],
        requirement_id: str | None = None,
    ) -> str:
        identity = self._input_identity(
            query=query,
            category=category,
            requirement_id=requirement_id,
            scope=scope,
            input_source_identity=input_source_identity,
        )

        normalized_sources = _normalize_sources(
            source_identity,
            label="source_identity",
        )

        if not normalized_sources:
            raise ResearchCacheValidationError(
                "Reusable findings require source identity."
            )

        if not isinstance(finding, Mapping):
            raise ResearchCacheValidationError(
                "Research finding must be a mapping."
            )

        normalized_finding = json.loads(_canonical_json(dict(finding)))

        conclusion = normalized_finding.get("conclusion")
        decision_supported = normalized_finding.get("decision_supported")
        verification_method = normalized_finding.get("verification_method")

        if not isinstance(conclusion, str) or not conclusion.strip():
            raise ResearchCacheValidationError(
                "Research finding requires a short verified conclusion."
            )

        if (
            not isinstance(decision_supported, str)
            or not decision_supported.strip()
        ):
            raise ResearchCacheValidationError(
                "Research finding requires its supported decision or requirement."
            )

        if (
            not isinstance(verification_method, str)
            or not verification_method.strip()
        ):
            raise ResearchCacheValidationError(
                "Research finding requires a verification method."
            )

        finding_bytes = len(
            _canonical_json(normalized_finding).encode("utf-8")
        )

        if finding_bytes > MAX_FINDING_BYTES:
            raise ResearchCacheValidationError(
                "Research finding is too large; store a short conclusion, not source pages."
            )

        if not isinstance(freshness_rule, Mapping):
            raise ResearchCacheValidationError(
                "Freshness rule must be a mapping."
            )

        max_age = freshness_rule.get("max_age_seconds")

        if (
            isinstance(max_age, bool)
            or not isinstance(max_age, int)
            or max_age <= 0
        ):
            raise ResearchCacheValidationError(
                "Freshness rule requires a positive max_age_seconds value."
            )

        retrieved = _parse_time(retrieved_at)
        expires = retrieved + timedelta(seconds=max_age)

        if not isinstance(validation_provenance, Mapping):
            raise ResearchCacheValidationError(
                "Validation provenance must be a mapping."
            )

        provenance = json.loads(
            _canonical_json(dict(validation_provenance))
        )

        if provenance.get("status") != "VERIFIED":
            raise ResearchCacheValidationError(
                "Only explicitly verified findings can enter reusable research."
            )

        for field in ("validator", "method"):
            value = provenance.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ResearchCacheValidationError(
                    f"Validation provenance requires {field}."
                )

        validated = _parse_time(provenance.get("validated_at"))

        if validated < retrieved:
            raise ResearchCacheValidationError(
                "Validation time cannot precede research retrieval time."
            )

        evidence_fingerprint = _fingerprint(normalized_finding)

        if provenance.get("evidence_fingerprint") != evidence_fingerprint:
            raise ResearchCacheValidationError(
                "Validation provenance does not bind to the exact finding."
            )

        source_fingerprint = _fingerprint(normalized_sources)
        finding_id = _fingerprint({
            "input_fingerprint": identity["input_fingerprint"],
            "source_fingerprint": source_fingerprint,
        })

        topics = normalized_finding.get("topics")

        if (
            not isinstance(topics, list)
            or not topics
            or any(not isinstance(item, str) for item in topics)
        ):
            topics = [identity["category"]]

        record: dict[str, Any] = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "finding_id": finding_id,
            "query": identity["query"],
            "query_fingerprint": identity["query_fingerprint"],
            "category": identity["category"],
            "topics": sorted(set(
                item.strip()
                for item in topics
                if item.strip()
            )),
            "requirement_id": requirement_id,
            "scope": identity["scope"],
            "scope_fingerprint": identity["scope_fingerprint"],
            "input_source_identity": identity["input_source_identity"],
            "input_source_fingerprint": identity["input_source_fingerprint"],
            "input_fingerprint": identity["input_fingerprint"],
            "source_identity": normalized_sources,
            "source_fingerprint": source_fingerprint,
            "finding": normalized_finding,
            "retrieved_at": _time_text(retrieved),
            "freshness_rule": {
                **dict(freshness_rule),
                "max_age_seconds": max_age,
            },
            "expires_at": _time_text(expires),
            "freshness_status": "CURRENT",
            "validation_status": "VERIFIED",
            "validation_provenance": {
                **provenance,
                "validated_at": _time_text(validated),
            },
            "evidence_fingerprint": evidence_fingerprint,
        }

        record["record_fingerprint"] = _fingerprint(record)

        payload = self._load()
        payload[identity["cache_key"]] = record
        self._write(payload)

        return identity["cache_key"]

    def get_reusable(
        self,
        *,
        query: str,
        category: str,
        scope: Mapping[str, Any] | str,
        input_source_identity: Sequence[str | Mapping[str, Any]],
        now: str | datetime | None = None,
        requirement_id: str | None = None,
    ) -> dict[str, Any]:
        identity = self._input_identity(
            query=query,
            category=category,
            requirement_id=requirement_id,
            scope=scope,
            input_source_identity=input_source_identity,
        )

        payload = self._load()
        record = payload.get(identity["cache_key"])

        if record is None:
            return {
                "status": "MISS",
                "record": None,
                "cache_key": identity["cache_key"],
            }

        if not isinstance(record, Mapping):
            return {
                "status": "INVALID",
                "record": None,
                "cache_key": identity["cache_key"],
                "reason": "CACHE_RECORD_MUST_BE_AN_OBJECT",
            }

        normalized_record = dict(record)
        supplied_fingerprint = normalized_record.pop(
            "record_fingerprint",
            None,
        )

        if (
            normalized_record.get("schema_version") != CACHE_SCHEMA_VERSION
            or supplied_fingerprint != _fingerprint(normalized_record)
            or record.get("input_fingerprint") != identity["input_fingerprint"]
            or record.get("scope_fingerprint") != identity["scope_fingerprint"]
            or record.get("input_source_fingerprint")
            != identity["input_source_fingerprint"]
        ):
            return {
                "status": "INVALID",
                "record": dict(record),
                "cache_key": identity["cache_key"],
                "reason": "RECORD_INTEGRITY_OR_IDENTITY_MISMATCH",
            }

        try:
            retrieved = _parse_time(record.get("retrieved_at"))
            expires = _parse_time(record.get("expires_at"))
            validation = record.get("validation_provenance")

            rule = record.get("freshness_rule")
            max_age = (
                rule.get("max_age_seconds")
                if isinstance(rule, Mapping)
                else None
            )

            if (
                isinstance(max_age, bool)
                or not isinstance(max_age, int)
                or max_age <= 0
            ):
                raise ResearchCacheValidationError(
                    "Cached freshness rule is invalid."
                )

            if expires != retrieved + timedelta(seconds=max_age):
                raise ResearchCacheValidationError(
                    "Cached expiration does not match its freshness rule."
                )

            if (
                not isinstance(validation, Mapping)
                or validation.get("status") != "VERIFIED"
            ):
                raise ResearchCacheValidationError(
                    "Cached validation provenance is not verified."
                )

            validated = _parse_time(validation.get("validated_at"))

            if (
                validated < retrieved
                or validation.get("evidence_fingerprint")
                != record.get("evidence_fingerprint")
            ):
                raise ResearchCacheValidationError(
                    "Cached validation provenance is inconsistent."
                )

            current = (
                datetime.now(timezone.utc)
                if now is None
                else _parse_time(now)
            )

        except ResearchCacheValidationError as exc:
            return {
                "status": "INVALID",
                "record": dict(record),
                "cache_key": identity["cache_key"],
                "reason": str(exc),
            }

        if retrieved > current or expires <= current:
            return {
                "status": "STALE",
                "record": dict(record),
                "cache_key": identity["cache_key"],
                "reason": "FRESHNESS_WINDOW_EXPIRED_OR_NOT_YET_VALID",
            }

        return {
            "status": "REUSED",
            "record": dict(record),
            "cache_key": identity["cache_key"],
            "reason": "SAME_INPUT_SCOPE_AND_SOURCE_IDENTITY",
        }

    def invalidate_changed_sources(
        self,
        changed_sources: Sequence[str | Mapping[str, Any]],
    ) -> dict[str, Any]:
        """Invalidate only findings that depend on T14-identified changes.

        The caller should pass the validated invalidated_paths returned by
        the existing T14 ResumeAssessment, optionally with source identifiers.
        Unrelated findings and legacy records are retained.
        """
        if (
            not isinstance(changed_sources, Sequence)
            or isinstance(changed_sources, (str, bytes))
        ):
            raise ResearchCacheValidationError(
                "Changed sources must be a sequence."
            )

        changed_tokens: set[str] = set()

        for item in changed_sources:
            if isinstance(item, str):
                changed_tokens.update(_source_tokens(item))
            elif isinstance(item, Mapping):
                changed_tokens.update(_source_tokens(item))
            else:
                raise ResearchCacheValidationError(
                    "Changed-source entries must be strings or mappings."
                )

        if not changed_tokens:
            return {
                "invalidated_count": 0,
                "invalidated_finding_ids": [],
                "retained_count": 0,
            }

        payload = self._load()
        invalidated: list[str] = []
        retained_count = 0

        for key, record in list(payload.items()):
            if not key.startswith(CACHE_RECORD_PREFIX):
                continue

            if not isinstance(record, Mapping):
                retained_count += 1
                continue

            dependencies: set[str] = set()

            for field in ("input_source_identity", "source_identity"):
                refs = record.get(field, ())
                if isinstance(refs, Sequence) and not isinstance(
                    refs,
                    (str, bytes),
                ):
                    for item in refs:
                        dependencies.update(_source_tokens(item))

            if dependencies.intersection(changed_tokens):
                finding_id = record.get("finding_id")
                invalidated.append(
                    finding_id if isinstance(finding_id, str) else key
                )
                del payload[key]
            else:
                retained_count += 1

        if invalidated:
            self._write(payload)

        return {
            "invalidated_count": len(invalidated),
            "invalidated_finding_ids": sorted(invalidated),
            "retained_count": retained_count,
        }
