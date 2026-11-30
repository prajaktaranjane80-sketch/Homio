"""Dependency and symbol intelligence adapter reusing T16's existing owners."""
from __future__ import annotations

import importlib
import sys
from pathlib import PurePosixPath
from typing import Any, Mapping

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

MAX_SYMBOL_FILES = 5_000
MAX_SYMBOL_FILE_BYTES = 1_000_000
MAX_SYMBOL_TOTAL_BYTES = 100_000_000


def _tracked_entries(
    context: AtlasContext,
) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}

    for item in context.tracked_entries:
        path = normalize_repo_path(str(item.get("path", "")))
        if path in result:
            raise ValueError(f"Duplicate Git path in Atlas context: {path}")
        result[path] = item

    return result


def _module_records(snapshot: Any) -> tuple[Any, ...]:
    modules = getattr(snapshot, "modules", None)
    if modules is None:
        raise ValueError("T16 RepositorySnapshot has no modules collection")
    return tuple(modules)


def _resolve_import(
    import_name: str,
    module_names: Mapping[str, str],
) -> str | None:
    value = import_name.strip().lstrip(".")
    if not value:
        return None

    if value in module_names:
        return module_names[value]

    matches = [
        name
        for name in module_names
        if value.startswith(name + ".") or name.startswith(value + ".")
    ]
    if not matches:
        return None

    selected = max(matches, key=len)
    return module_names[selected]


def _load_symbol_owner(repository_root: Any) -> Any:
    root = str(repository_root)
    if root not in sys.path:
        sys.path.insert(0, root)

    module = importlib.import_module(
        T16_PACKAGE + ".symbol_intelligence.symbols"
    )
    extractor = getattr(module, "extract_symbols", None)

    if not callable(extractor):
        raise ImportError(
            "Existing T16 extract_symbols owner is not callable"
        )

    return extractor


def build_dependency_intelligence(context: AtlasContext) -> ModuleResult:
    """Reconcile static import topology from the single T16 snapshot.

    Symbol extraction is delegated to T16's existing per-file AST extractor;
    this module does not build another parser or dependency graph engine.
    """
    modules = _module_records(context.t16_snapshot)

    module_names: dict[str, str] = {}
    for item in modules:
        name = str(getattr(item, "module_name", "") or "")
        path = str(getattr(item, "relative_path", "") or "")
        if name and path:
            module_names[name] = path

    edges: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    external_imports: list[dict[str, Any]] = []
    parse_failures: list[str] = []

    for item in modules:
        source_path = str(getattr(item, "relative_path", "") or "")
        parse_valid = bool(getattr(item, "parse_valid", False))
        imports = tuple(getattr(item, "imports", ()) or ())

        if not parse_valid:
            parse_failures.append(source_path)

        for imported in imports:
            target = _resolve_import(str(imported), module_names)
            record = {
                "source_path": source_path,
                "import_name": str(imported),
            }

            if target is None:
                top_level = str(imported).lstrip(".").split(".", 1)[0]
                if top_level in getattr(sys, "stdlib_module_names", set()):
                    external_imports.append({
                        **record,
                        "dependency_class": "PYTHON_STDLIB",
                        "resolution_status": (
                            "EXTERNAL_RUNTIME_DEPENDENCY_NOT_A_REPOSITORY_EDGE"
                        ),
                    })
                else:
                    unresolved.append({
                        **record,
                        "resolution_status": (
                            "UNRESOLVED_EXTERNAL_OR_DYNAMIC_NOT_GUESSED"
                        ),
                    })
            else:
                edges.append({
                    **record,
                    "target_path": target,
                    "resolution_status": "STATIC_T16_MODULE_NAME_MATCH",
                })

    entries = _tracked_entries(context)
    symbol_errors: list[dict[str, str]] = []
    symbols: list[dict[str, Any]] = []
    symbol_status = "AVAILABLE"

    eligible = [
        (path, entry)
        for path, entry in sorted(entries.items())
        if str(entry.get("mode", "")) in {"100644", "100755"}
        and PurePosixPath(path).suffix.casefold() in {".py", ".pyi"}
        and str(entry.get("source_kind", "")).upper() in {"PYTHON", "TEST"}
    ]
    eligible = eligible[:MAX_SYMBOL_FILES]
    total_bytes = 0

    try:
        extractor = _load_symbol_owner(context.repository_root)
    except Exception as exc:
        extractor = None
        symbol_status = "UNAVAILABLE"
        symbol_errors.append({
            "path": T16_PACKAGE + ".symbol_intelligence.symbols",
            "error_type": type(exc).__name__,
        })

    if extractor is not None:
        for path, entry in eligible:
            size = entry.get("byte_size")

            if isinstance(size, int) and size > MAX_SYMBOL_FILE_BYTES:
                symbol_errors.append({
                    "path": path,
                    "error_type": "PER_FILE_SYMBOL_BUDGET_EXCEEDED",
                })
                continue

            if (
                isinstance(size, int)
                and total_bytes + size > MAX_SYMBOL_TOTAL_BYTES
            ):
                symbol_errors.append({
                    "path": path,
                    "error_type": "TOTAL_SYMBOL_BUDGET_EXCEEDED",
                })
                break

            try:
                extracted = extractor(context.repository_root, path)

                for record in extracted:
                    symbols.append({
                        "source_path": record.source_path,
                        "qualified_name": record.qualified_name,
                        "symbol_name": record.symbol_name,
                        "kind": record.kind,
                        "line_number": record.line_number,
                        "end_line_number": record.end_line_number,
                        "source_blob_sha": entry.get("object_sha"),
                    })

                if isinstance(size, int):
                    total_bytes += size

            except Exception as exc:
                symbol_errors.append({
                    "path": path,
                    "error_type": type(exc).__name__,
                })

    edges.sort(key=lambda item: (
        item["source_path"].casefold(),
        item["import_name"].casefold(),
        item["target_path"].casefold(),
    ))
    unresolved.sort(key=lambda item: (
        item["source_path"].casefold(),
        item["import_name"].casefold(),
    ))
    symbols.sort(key=lambda item: (
        item["source_path"].casefold(),
        item["line_number"],
        item["qualified_name"].casefold(),
    ))

    owner_sources: list[SourceReference] = []
    owner_paths = (
        T16_PACKAGE.replace(".", "/") + "/repository_intelligence.py",
        T16_PACKAGE.replace(".", "/") + "/symbol_intelligence/symbols.py",
    )

    for owner_path in owner_paths:
        owner_entry = entries.get(owner_path)
        if owner_entry is not None:
            owner_sources.append(
                SourceReference(
                    path=owner_path,
                    blob_sha=str(owner_entry.get("object_sha", "")),
                    source_commit_sha=context.source_commit_sha,
                    authority="EXISTING_T16_DEPENDENCY_OR_SYMBOL_OWNER",
                )
            )

    status = ModuleStatus.CURRENT
    findings: list[str] = [
        "Import topology reuses T16 RepositorySnapshot.modules; no second repository graph scan was run."
    ]

    if (
        parse_failures
        or unresolved
        or symbol_errors
        or symbol_status != "AVAILABLE"
        or len(eligible) >= MAX_SYMBOL_FILES
    ):
        status = ModuleStatus.PARTIAL
        findings.append(
            "Parser failures, unresolved imports, or bounded symbol extraction remain explicit."
        )

    payload = {
        "dependency_graph": {
            "source_owner": "T16 RepositorySnapshot.modules",
            "module_count": len(modules),
            "resolved_static_import_edges": edges,
            "unresolved_imports": unresolved,
            "external_standard_library_imports": external_imports,
            "parse_failure_paths": sorted(
                set(parse_failures),
                key=str.casefold,
            ),
            "runtime_call_graph_proven": False,
        },
        "symbol_intelligence": {
            "source_owner": (
                T16_PACKAGE + ".symbol_intelligence.symbols.extract_symbols"
            ),
            "status": symbol_status,
            "scanned_python_file_count": len(eligible),
            "scanned_source_bytes": total_bytes,
            "symbol_count": len(symbols),
            "symbols": symbols,
            "errors": symbol_errors,
            "full_repository_symbol_snapshot_owner_invoked": False,
        },
    }

    return make_module_result(
        "dependency_intelligence",
        status,
        records=(payload,),
        findings=tuple(findings),
        sources=tuple(owner_sources),
        input_payload={
            "source_snapshot_fingerprint": context.source_snapshot_fingerprint,
            "t16_snapshot_fingerprint": str(
                getattr(context.t16_snapshot, "fingerprint", "")
            ),
        },
        metrics={
            "module_count": len(modules),
            "resolved_import_edge_count": len(edges),
            "unresolved_import_count": len(unresolved),
            "external_standard_library_import_count": len(external_imports),
            "symbol_count": len(symbols),
            "symbol_error_count": len(symbol_errors),
        },
    )


__all__ = ["build_dependency_intelligence"]
