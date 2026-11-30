"""HOMIO Project Reference Atlas adapters.

Adapters are read-only projections over existing ACRL/research owners.
The package does not own task state, execution authorization, or persistence.
"""
from .contracts import (
    ATLAS_RELATIVE_PATH,
    ATLAS_SCHEMA_VERSION,
    AtlasContext,
    AtlasError,
    AtlasIntegrityError,
    AtlasOwnerUnavailableError,
    AtlasSecurityError,
    AtlasStatus,
    AtlasValidationError,
    CANONICAL_BRANCH,
    ENTRYPOINT_RELATIVE_PATH,
    GENERATION_PLAN_RELATIVE_PATH,
    ModuleResult,
    ModuleStatus,
    PLAN_RELATIVE_PATH,
    REPOSITORY_FULL_NAME,
    STATE_RELATIVE_PATH,
    SourceReference,
    canonical_json,
    json_safe,
    make_module_result,
    normalize_repo_path,
    sha256_json,
)

__all__ = [
    "ATLAS_RELATIVE_PATH", "ATLAS_SCHEMA_VERSION", "AtlasContext", "AtlasError",
    "AtlasIntegrityError", "AtlasOwnerUnavailableError", "AtlasSecurityError",
    "AtlasStatus", "AtlasValidationError", "CANONICAL_BRANCH",
    "ENTRYPOINT_RELATIVE_PATH", "GENERATION_PLAN_RELATIVE_PATH", "ModuleResult",
    "ModuleStatus", "PLAN_RELATIVE_PATH", "REPOSITORY_FULL_NAME", "STATE_RELATIVE_PATH",
    "SourceReference", "canonical_json", "json_safe", "make_module_result",
    "normalize_repo_path", "sha256_json",
]
