"""HOMIO / REOS Project Reference Atlas intelligence package.

Each exported function adapts an existing source or owner into the shared
Atlas result contract. No module creates a second registry, scanner, cache,
or execution authority.
"""
from .architecture_intelligence import (
    build_architecture_intelligence,
    extract_document_references,
)
from .contract_intelligence import build_contract_intelligence
from .dependency_intelligence import build_dependency_intelligence
from .ownership_intelligence import build_ownership_intelligence
from .quality_intelligence import build_quality_intelligence
from .repository_intelligence import build_repository_context

__all__ = [
    "build_architecture_intelligence",
    "build_contract_intelligence",
    "build_dependency_intelligence",
    "build_ownership_intelligence",
    "build_quality_intelligence",
    "build_repository_context",
    "extract_document_references",
]
