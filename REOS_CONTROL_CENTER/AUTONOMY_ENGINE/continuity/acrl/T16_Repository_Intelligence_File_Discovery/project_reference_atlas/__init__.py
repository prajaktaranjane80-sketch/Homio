"""HOMIO / REOS Project Reference Atlas package compatibility boundary.

The existing Atlas is loaded in two supported repository contexts:

* direct module discovery (``intelligence`` on ``sys.path``); and
* fully-qualified ACRL package discovery (``AUTONOMY_ENGINE...``).

This initializer maps both contexts to the same package and adapter modules.
It does not create an alternate scanner, owner, registry, or authority.
"""
from __future__ import annotations

import sys
from pathlib import Path

_PACKAGE_ROOT = Path(__file__).resolve().parent
_PACKAGE_ROOT_TEXT = str(_PACKAGE_ROOT)

# Existing Atlas adapters intentionally use the stable top-level
# ``intelligence`` package name in both CI collection modes.
if _PACKAGE_ROOT_TEXT not in sys.path:
    sys.path.insert(0, _PACKAGE_ROOT_TEXT)

# Keep legacy ``from project_reference_atlas import ...`` test imports bound
# to this exact package when pytest imports it through the full ACRL path.
_current_package = sys.modules[__name__]
_existing_alias = sys.modules.get("project_reference_atlas")
if _existing_alias is None:
    sys.modules["project_reference_atlas"] = _current_package
else:
    _existing_file = getattr(_existing_alias, "__file__", None)
    if (
        _existing_file is None
        or Path(_existing_file).resolve() != Path(__file__).resolve()
    ):
        raise ImportError(
            "A different project_reference_atlas package is already loaded; "
            "refusing to mix repository owners."
        )

# Refuse to reuse a different module that happens to have the generic
# top-level name ``intelligence``; a cross-project import would corrupt
# source ownership and contract identity.
_existing_intelligence = sys.modules.get("intelligence")
if _existing_intelligence is not None:
    _intelligence_file = getattr(_existing_intelligence, "__file__", None)
    _expected_intelligence_dir = _PACKAGE_ROOT / "intelligence"
    if (
        _intelligence_file is None
        or Path(_intelligence_file).resolve().parent != _expected_intelligence_dir
    ):
        raise ImportError(
            "A different intelligence package is already loaded; refusing "
            "to mix Atlas adapter owners."
        )

from intelligence.contracts import (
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
from .project_reference_atlas import (
    SOURCE_BRANCH,
    AtlasGenerationError,
    build_atlas,
    build_atlas_from_context,
    main,
    write_json_atomic,
    _extract_entrypoint_registries,
)

__all__ = [
    "ATLAS_RELATIVE_PATH",
    "ATLAS_SCHEMA_VERSION",
    "AtlasContext",
    "AtlasError",
    "AtlasGenerationError",
    "AtlasIntegrityError",
    "AtlasOwnerUnavailableError",
    "AtlasSecurityError",
    "AtlasStatus",
    "AtlasValidationError",
    "CANONICAL_BRANCH",
    "ENTRYPOINT_RELATIVE_PATH",
    "GENERATION_PLAN_RELATIVE_PATH",
    "ModuleResult",
    "ModuleStatus",
    "PLAN_RELATIVE_PATH",
    "REPOSITORY_FULL_NAME",
    "SOURCE_BRANCH",
    "STATE_RELATIVE_PATH",
    "SourceReference",
    "build_atlas",
    "build_atlas_from_context",
    "canonical_json",
    "json_safe",
    "main",
    "make_module_result",
    "normalize_repo_path",
    "sha256_json",
    "write_json_atomic",
]
