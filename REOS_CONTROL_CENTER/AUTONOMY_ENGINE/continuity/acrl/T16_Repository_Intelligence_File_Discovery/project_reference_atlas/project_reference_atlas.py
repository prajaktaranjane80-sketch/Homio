"""Generate a provenance-bound HOMIO / REOS technical reference atlas.

This module reuses ACRL T16 for repository classification and static source
parsing. Git's tracked tree is the complete inventory authority; T16's normal
scanner exclusions therefore cannot silently remove tracked files.

The generator reads repository metadata and source text for static parsing only.
It never imports or executes HOMIO business code, changes state.json, authorizes
work, or writes to the source branch. Publication is owned by the GitHub Actions
workflow.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

REPOSITORY_FULL_NAME = "prajaktaranjane80-sketch/Homio"
SOURCE_BRANCH = "reos-development"
REFERENCE_BRANCH = "reos-project-reference"
ATLAS_RELATIVE_PATH = "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
ENTRYPOINT_RELATIVE_PATH = "REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py"
STATE_RELATIVE_PATH = "REOS_CONTROL_CENTER/data/state.json"
GENERATOR_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/"
    "T16_Repository_Intelligence_File_Discovery/"
    "project_reference_atlas/project_reference_atlas.py"
)
SCHEMA_RELATIVE_PATH = "REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json"
GENERATOR_VERSION = "1.0.0"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SENSITIVE_PARTS = {
    ".env", ".env.local", ".env.production", "secrets", "secret",
    "credentials", "credential", "private", "token-store", "id_rsa",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".secret"}
TEST_NAME_RE = re.compile(r"(^test_.*|.*_test|.*\.test|.*\.spec)$", re.I)
PATH_IN_CODE_RE = re.compile(r"`([^`\r\n]{2,240})`")


ACRL_ROOT_RELATIVE_PATH = (
    "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl"
)
_REQUIRED_ACRL_OWNER_SPECS = (
    ("T02", "T02_Architecture_Lock", "acrl_t02"),
    ("T05", "T05_Dependency_Authority_Map", "acrl_t05"),
    ("T07", "T07_New_Chat_Bootstrap", "acrl_t07"),
    ("T09", "T09_State_Fingerprint", "acrl_t09"),
    ("T10", "T10_Drift_Detection", "acrl_t10"),
    ("T14", "T14_Repository_Intelligence_Context", "acrl_t14"),
    ("T14", "T14_Full_Regression", "acrl_t14_full_regression"),
    ("T16", "T16_Repository_Intelligence_File_Discovery", "acrl_t16"),
    ("T17", "T17_Change_Impact_Dependency_Analysis", "acrl_t17"),
    ("T19", "T19_Intelligent_Test_Selection_Failure_Diagnosis", "acrl_t19"),
    ("T20", "T20_Autonomous_Repair_Patch_Verification", "acrl_t20"),
    ("T21", "T21_Git_Repository_Read_Write_Coordination", "acrl_t21"),
    ("T23", "T23_Reference_Evidence_Resolution_Engine", "acrl_t23"),
    ("T24", "T24_Cross_Chat_Continuity_Recovery_Engine", "acrl_t24"),
    ("T25", "T25_Context_Token_Work_Budget_Manager", "acrl_t25"),
    ("T28", "T28_Conflict_Resolution_Reconciliation_Engine", "acrl_t28"),
    ("T29", "T29_Human_Decision_Boundary_Controller", "acrl_t29"),
    ("T30", "T30_Autonomous_Completion_Handoff_Engine", "acrl_t30"),
)
T16_COMPONENT_SPECS = (
    ("repository_intelligence", "repository_intelligence.py", "EXISTING_T16_SINGLE_REPOSITORY_SNAPSHOT_OWNER"),
    ("contract_graph", "contract_graph.py", "EXISTING_T16_MICROMODULE_CONTRACT_GRAPH_OWNER"),
    ("python_source_parser", "source_intelligence/source_parser.py", "EXISTING_T16_STATIC_PYTHON_IMPORT_PARSER"),
    ("web_source_parser", "source_intelligence/web_source_parser.py", "EXISTING_T16_STATIC_WEB_IMPORT_PARSER"),
    ("dependency_graph", "source_intelligence/dependency_graph.py", "EXISTING_T16_DEPENDENCY_EDGE_AND_GRAPH_TYPES"),
    ("symbol_extractor", "symbol_intelligence/symbols.py", "EXISTING_T16_SINGLE_FILE_SYMBOL_EXTRACTOR"),
    ("symbol_snapshot", "symbol_intelligence/snapshot.py", "EXISTING_T16_FULL_SNAPSHOT_OWNER_NOT_INVOKED"),
    ("system_contract", "contracts/acrl.contract.json", "EXISTING_T16_SYSTEM_CONTRACT"),
)
T16_ROOT_RELATIVE_PATH = ACRL_ROOT_RELATIVE_PATH + "/T16_Repository_Intelligence_File_Discovery"
T16_MICROMODULE_REQUIRED_FIELDS = frozenset({
    "module_id", "module_path", "status", "owner", "layer",
    "derived_from", "depends_on", "consumes", "produces",
    "supersedes", "replaces",
})
T16_SYMBOL_MAX_FILE_BYTES = 2_000_000
MAX_ENTRYPOINT_SOURCE_BYTES = 2_000_000
MAX_STATIC_AST_NODES = 100_000
MAX_STATIC_AST_DEPTH = 256

_STATIC_UNRESOLVED = object()
_STATIC_REGISTRIES = {
    "DOCUMENT_REGISTRY": "document_registry",
    "WORKSTREAM_ROUTING": "workstream_routing",
    "ACRL_OWNER_ROUTING": "acrl_owner_routing",
}


class AtlasGenerationError(RuntimeError):
    """Raised when a trustworthy atlas cannot be generated."""


@dataclass(frozen=True)
class GitEntry:
    path: str
    mode: str
    object_type: str
    object_sha: str
    size_bytes: int | None

    @property
    def is_symlink(self) -> bool:
        return self.mode == "120000"

    @property
    def is_submodule(self) -> bool:
        return self.mode == "160000" or self.object_type == "commit"


def _run_git(root: Path, *args: str, input_text: str | None = None) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        raise AtlasGenerationError(
            f"git {' '.join(args)} failed ({completed.returncode}): "
            f"{completed.stderr.strip()[:500]}"
        )
    return completed.stdout.strip()


def _run_git_bytes(root: Path, *args: str) -> bytes:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", "replace")[:500]
        raise AtlasGenerationError(
            f"git {' '.join(args)} failed ({completed.returncode}): {message}"
        )
    return completed.stdout


def _live_remote_head(root: Path, branch: str) -> str:
    output = _run_git(root, "ls-remote", "origin", f"refs/heads/{branch}")
    if not output:
        raise AtlasGenerationError(
            f"Remote origin has no visible refs/heads/{branch} reference."
        )
    sha = output.split()[0]
    if not SHA_RE.fullmatch(sha):
        raise AtlasGenerationError("Remote branch returned an invalid commit SHA.")
    return sha


def _normalized_origin(origin: str) -> str:
    value = origin.strip()
    if value.startswith("git@github.com:"):
        value = "https://github.com/" + value.split(":", 1)[1]
    elif value.startswith("ssh://git@github.com/"):
        value = "https://github.com/" + value.removeprefix("ssh://git@github.com/")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != "github.com":
        raise AtlasGenerationError("Git origin is not the canonical GitHub host.")
    path = parsed.path.removesuffix(".git").strip("/").lower()
    return "https://github.com/" + path


def _identity(root: Path, expected_branch: str, require_live_tip: bool) -> dict[str, str]:
    top_level = Path(_run_git(root, "rev-parse", "--show-toplevel")).resolve()
    if top_level != root.resolve():
        raise AtlasGenerationError("Atlas root does not match the Git repository root.")
    branch = _run_git(root, "branch", "--show-current")
    if branch != expected_branch:
        raise AtlasGenerationError(
            f"Expected source branch {expected_branch!r}; found {branch!r}."
        )
    origin = _run_git(root, "remote", "get-url", "origin")
    if _normalized_origin(origin) != "https://github.com/" + REPOSITORY_FULL_NAME.lower():
        raise AtlasGenerationError("Git origin does not match the canonical HOMIO repository.")
    if _run_git(root, "status", "--porcelain=v1", "--untracked-files=all"):
        raise AtlasGenerationError("Working tree is dirty; refusing to mix uncommitted files into the T16 snapshot.")
    head = _run_git(root, "rev-parse", "HEAD")
    tree = _run_git(root, "rev-parse", "HEAD^{tree}")
    committed_at = _run_git(root, "show", "-s", "--format=%cI", "HEAD")
    if not SHA_RE.fullmatch(head) or not SHA_RE.fullmatch(tree):
        raise AtlasGenerationError("Git returned an invalid HEAD or tree SHA.")
    identity = {
        "repository": REPOSITORY_FULL_NAME,
        "source_branch": branch,
        "source_commit_sha": head,
        "source_tree_sha": tree,
        "source_commit_time": committed_at,
    }
    if require_live_tip:
        remote_head = _live_remote_head(root, expected_branch)
        if remote_head != head:
            raise AtlasGenerationError(
                "Checked-out source SHA is not the current live origin branch tip. "
                f"checkout={head}; remote={remote_head}. Refusing stale publication."
            )
    return identity


def _safe_repo_path(raw: str) -> str:
    normalized = raw.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    if (
        not normalized
        or normalized.startswith("/")
        or any(part in {"", ".", ".."} for part in normalized.split("/"))
        or candidate.is_absolute()
    ):
        raise AtlasGenerationError(f"Unsafe Git tree path: {raw!r}")
    return normalized


def _git_entries(root: Path) -> list[GitEntry]:
    """Read every tracked leaf from Git's tree, including T16-excluded paths."""
    raw = _run_git_bytes(root, "ls-tree", "-r", "-z", "--full-tree", "HEAD")
    records = [item for item in raw.split(b"\0") if item]
    parsed: list[tuple[str, str, str, str]] = []
    for record in records:
        try:
            metadata, path_bytes = record.split(b"\t", 1)
            mode, object_type, object_sha = metadata.decode("ascii").split(" ", 2)
            path = _safe_repo_path(path_bytes.decode("utf-8", "surrogateescape"))
        except (ValueError, UnicodeError) as exc:
            raise AtlasGenerationError("Could not parse a Git tree entry safely.") from exc
        if object_type not in {"blob", "commit"}:
            raise AtlasGenerationError(
                f"Unsupported Git tree object type {object_type!r} at {path!r}."
            )
        if not SHA_RE.fullmatch(object_sha):
            raise AtlasGenerationError(f"Invalid Git object SHA for {path!r}.")
        parsed.append((path, mode, object_type, object_sha))

    sizes: dict[str, int] = {}
    blob_shas = [sha for _, _, kind, sha in parsed if kind == "blob"]
    if blob_shas:
        batch_input = "".join(f"{sha}\n" for sha in blob_shas)
        batch_output = _run_git(root, "cat-file", "--batch-check", input_text=batch_input)
        for line in batch_output.splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[1] == "blob":
                try:
                    sizes[parts[0]] = int(parts[2])
                except ValueError as exc:
                    raise AtlasGenerationError("Git returned a non-numeric blob size.") from exc
        if len(sizes) != len(set(blob_shas)):
            raise AtlasGenerationError("Git did not return a size for every tracked blob.")

    entries = [
        GitEntry(path, mode, kind, sha, sizes.get(sha) if kind == "blob" else None)
        for path, mode, kind, sha in parsed
    ]
    entries.sort(key=lambda item: item.path.casefold())
    if len({entry.path for entry in entries}) != len(entries):
        raise AtlasGenerationError("Git tree contains duplicate tracked paths.")
    return entries


def _is_sensitive_path(path: str) -> bool:
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    suffix = PurePosixPath(path).suffix.casefold()
    name = PurePosixPath(path).name.casefold()
    return bool(parts.intersection(SENSITIVE_PARTS)) or name in SENSITIVE_PARTS or suffix in SENSITIVE_SUFFIXES


def _path_category(entry: GitEntry) -> str:
    path = entry.path
    lower = path.casefold()
    name = PurePosixPath(path).name.casefold()
    suffix = PurePosixPath(path).suffix.casefold()
    parts = {part.casefold() for part in PurePosixPath(path).parts}
    if entry.is_submodule:
        return "SUBMODULE"
    if entry.is_symlink:
        return "SYMLINK"
    if _is_sensitive_path(path):
        return "SENSITIVE_OR_SECRET_MATERIAL"
    if "node_modules" in parts or "vendor" in parts or "third_party" in parts:
        return "VENDOR"
    if any(part in {"dist", "build", "coverage", "generated", "__pycache__"} for part in parts):
            return "GENERATED_OR_BUILD_OUTPUT"
    if TEST_NAME_RE.match(name.rsplit(".", 1)[0]) or "tests" in parts or "test" in parts:
        return "TEST"
    if suffix in {".md", ".rst", ".txt", ".adoc"}:
        return "DOCUMENTATION"
    if suffix in {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".html", ".css", ".scss", ".sass", ".less"}:
        return "SOURCE"
    if suffix in {".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".xml"} or name in {
        "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
        "requirements.txt", "pyproject.toml", "setup.cfg", "tox.ini", "dockerfile",
        "makefile", "justfile",
    }:
        return "CONFIGURATION"
    if suffix in {".sql", ".json", ".jsonl", ".csv", ".tsv", ".parquet", ".db", ".sqlite"}:
        return "DATA_OR_SCHEMA"
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".zip", ".woff", ".woff2", ".ttf", ".otf"}:
        return "BINARY_ASSET"
    return "UNKNOWN"


def _path_domains(path: str) -> list[str]:
    lower = path.casefold()
    name = PurePosixPath(path).name.casefold()
    domains: list[str] = []
    if ".github/workflows/" in lower or ".github/actions/" in lower:
        domains.append("CI_CD_AND_AUTOMATION")
    if any(token in lower for token in ("openapi", "swagger", "api/", "route", "contract")):
        domains.append("API_OR_CONTRACT")
    if any(token in lower for token in ("migration", "schema", "database", "postgres", "redis", "/sql/", "/db/")) or name.endswith(".sql"):
        domains.append("DATABASE_AND_PERSISTENCE")
    if any(token in lower for token in ("event", "outbox", "queue", "workflow", "consumer", "publisher")):
        domains.append("EVENTS_AND_WORKFLOWS")
    if any(token in lower for token in ("search", "index", "embedding", "retrieval")):
        domains.append("SEARCH_AND_RETRIEVAL")
    if any(token in lower for token in ("auth", "security", "tenant", "permission", "policy")):
        domains.append("SECURITY_AND_TENANCY")
    if any(token in lower for token in ("package.json", "package-lock", "requirements", "pyproject", "poetry.lock", "uv.lock", "pnpm-lock", "yarn.lock")):
        domains.append("DEPENDENCY_MANAGEMENT")
    if not domains:
        domains.append("GENERAL_REPOSITORY")
    return domains


def _infer_owner(path: str, registry: Mapping[str, Any]) -> dict[str, str | None]:
    """Resolve explicit owners; unsupported ACRL folders remain unassigned."""
    candidates: list[tuple[int, str, str]] = []
    for key, value in registry.items():
        if not isinstance(value, Mapping):
            continue
        owner_path = value.get("path")
        if not isinstance(owner_path, str) or not owner_path.strip():
            continue
        try:
            normalized_path = _safe_repo_path(owner_path)
        except AtlasGenerationError:
            continue
        if path == normalized_path or path.startswith(normalized_path + "/"):
            candidates.append((len(normalized_path), str(key), normalized_path))
    if candidates:
        _, key, owner_path = max(candidates, key=lambda item: (item[0], item[1].casefold()))
        return {
            "owner_key": key,
            "owner_path": owner_path,
            "confidence": "HIGH_EXPLICIT_ENTRYPOINT_REGISTRY",
        }

    parts = PurePosixPath(path).parts
    root_parts = PurePosixPath(ACRL_ROOT_RELATIVE_PATH).parts
    if parts[:len(root_parts)] == root_parts:
        segment = next(
            (
                part for part in parts[len(root_parts):]
                if re.fullmatch(r"T\d{2}_.+", part)
            ),
            None,
        )
        if segment is not None:
            owner_keys = {
                directory: owner_key
                for _, directory, owner_key in _REQUIRED_ACRL_OWNER_SPECS
            }
            owner_key = owner_keys.get(segment)
            if owner_key is None:
                return {
                    "owner_key": None,
                    "owner_path": "/".join((*root_parts, segment)),
                    "confidence": "UNRESOLVED_UNSUPPORTED_ACRL_OWNER_DIRECTORY",
                }
            return {
                "owner_key": owner_key,
                "owner_path": "/".join((*root_parts, segment)),
                "confidence": "HIGH_EXPLICIT_ACRL_FOLDER_BOUNDARY",
            }

    if path.startswith(".github/workflows/") or path.startswith(".github/actions/"):
        return {
            "owner_key": "github_actions_pipeline",
            "owner_path": ".github",
            "confidence": "HIGH_EXPLICIT_PLATFORM_BOUNDARY",
        }
    if path.startswith("REOS_CONTROL_CENTER/backend/"):
        return {
            "owner_key": "backend_workstream",
            "owner_path": "REOS_CONTROL_CENTER/backend",
            "confidence": "HIGH_EXPLICIT_WORKSTREAM_PATH",
        }
    return {
        "owner_key": None,
        "owner_path": None,
        "confidence": "UNRESOLVED_NO_EXPLICIT_OWNER_EVIDENCE",
    }


def _load_entrypoint_literals(
    root: Path,
    *,
    source_blob_sha: str | None = None,
) -> dict[str, Any]:
    """Extract safe registry values without importing or executing EntryPoint.

    Registry dictionaries are resolved per key. One unsupported dynamic value
    therefore cannot erase unrelated literal entries. Only a bounded allowlist
    of AST nodes is interpreted; calls, imports, attributes, comprehensions,
    lambdas, and arbitrary expressions are never evaluated.
    """
    path = root / ENTRYPOINT_RELATIVE_PATH
    empty_registries = {
        "document_registry": {},
        "workstream_routing": {},
        "acrl_owner_routing": {},
    }
    if not path.is_file():
        return {
            **empty_registries,
            "extraction": {
                "status": "MISSING",
                "source_path": ENTRYPOINT_RELATIVE_PATH,
                "source_blob_sha": None,
                "registries": {},
                "resolved_entries": [],
                "unresolved": [],
            },
        }

    try:
        if path.stat().st_size > MAX_ENTRYPOINT_SOURCE_BYTES:
            raise AtlasGenerationError(
                "AI_AGENT_ENTRYPOINT.py exceeds the bounded static-extraction byte budget."
            )
        raw_source = path.read_bytes()
        if len(raw_source) > MAX_ENTRYPOINT_SOURCE_BYTES:
            raise AtlasGenerationError(
                "AI_AGENT_ENTRYPOINT.py exceeds the bounded static-extraction byte budget."
            )
        source = raw_source.decode("utf-8-sig")
        module = ast.parse(source, filename=str(path))
        pending = [(module, 0)]
        node_count = 0
        while pending:
            current, depth = pending.pop()
            node_count += 1
            if node_count > MAX_STATIC_AST_NODES:
                raise AtlasGenerationError(
                    "AI_AGENT_ENTRYPOINT.py exceeds the bounded static-extraction AST node budget."
                )
            if depth > MAX_STATIC_AST_DEPTH:
                raise AtlasGenerationError(
                    "AI_AGENT_ENTRYPOINT.py exceeds the bounded static-extraction AST depth budget."
                )
            pending.extend(
                (child, depth + 1)
                for child in ast.iter_child_nodes(current)
            )
    except (OSError, UnicodeError, SyntaxError, RecursionError) as exc:
        raise AtlasGenerationError(
            "The existing AI_AGENT_ENTRYPOINT.py could not be parsed safely."
        ) from exc

    actual_blob_sha = hashlib.sha1(
        f"blob {len(raw_source)}\0".encode("ascii") + raw_source
    ).hexdigest()
    if source_blob_sha is not None and source_blob_sha != actual_blob_sha:
        raise AtlasGenerationError(
            "The on-disk AI_AGENT_ENTRYPOINT.py does not match its exact Git tree blob SHA."
        )
    source_blob_sha = actual_blob_sha
    if not SHA_RE.fullmatch(source_blob_sha):
        raise AtlasGenerationError("AI_AGENT_ENTRYPOINT.py has an invalid Git blob SHA.")

    found = dict(empty_registries)
    namespace: dict[str, Any] = {}
    unresolved: list[dict[str, Any]] = []
    resolved_entries: list[dict[str, Any]] = []
    registry_counts: dict[str, dict[str, int]] = {
        output_name: {
            "resolved_entry_count": 0,
            "unresolved_entry_count": 0,
        }
        for output_name in _STATIC_REGISTRIES.values()
    }

    def record_unresolved(
        target: list[dict[str, Any]],
        *,
        registry_name: str,
        key_path: list[Any],
        node: ast.AST,
        reason: str,
    ) -> None:
        target.append({
            "registry": registry_name,
            "key_path": [str(item) for item in key_path],
            "reason": reason,
            "expression_type": type(node).__name__,
            "source_line": getattr(node, "lineno", None),
            "source_path": ENTRYPOINT_RELATIVE_PATH,
            "source_blob_sha": source_blob_sha,
        })

    def evaluate_static_node(
        node: ast.AST | None,
        *,
        registry_name: str,
        key_path: list[Any],
        failures: list[dict[str, Any]],
        resolved: list[dict[str, Any]],
    ) -> Any:
        """Interpret only explicitly supported Python literal AST forms."""
        if node is None:
            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=ast.Constant(value=None),
                reason="MISSING_VALUE",
            )
            return _STATIC_UNRESOLVED

        if isinstance(node, ast.Constant):
            value = node.value
            if value is None or isinstance(value, (str, int, bool)):
                return value
            if isinstance(value, float) and math.isfinite(value):
                return value
            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=node,
                reason="UNSUPPORTED_CONSTANT_TYPE",
            )
            return _STATIC_UNRESOLVED

        if isinstance(node, ast.Name):
            if node.id in namespace:
                return namespace[node.id]
            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=node,
                reason="UNRESOLVED_NAME_REFERENCE",
            )
            return _STATIC_UNRESOLVED

        if isinstance(node, ast.Dict):
            result: dict[str, Any] = {}
            failure_count_before = len(failures)

            for key_node, value_node in zip(node.keys, node.values):
                if key_node is None:
                    record_unresolved(
                        failures,
                        registry_name=registry_name,
                        key_path=key_path,
                        node=value_node,
                        reason="UNSUPPORTED_DICTIONARY_UNPACK",
                    )
                    continue

                key = evaluate_static_node(
                    key_node,
                    registry_name=registry_name,
                    key_path=key_path + ["<key>"],
                    failures=failures,
                    resolved=resolved,
                )
                if key is _STATIC_UNRESOLVED:
                    continue
                if not isinstance(key, str):
                    record_unresolved(
                        failures,
                        registry_name=registry_name,
                        key_path=key_path,
                        node=key_node,
                        reason="UNSUPPORTED_REGISTRY_KEY_TYPE",
                    )
                    continue

                child_path = key_path + [key]
                value = evaluate_static_node(
                    value_node,
                    registry_name=registry_name,
                    key_path=child_path,
                    failures=failures,
                    resolved=resolved,
                )
                if value is _STATIC_UNRESOLVED:
                    continue

                result[key] = value
                resolved.append({
                    "registry": registry_name,
                    "key_path": [str(item) for item in child_path],
                    "source_line": getattr(key_node, "lineno", None),
                    "value_source_line": getattr(value_node, "lineno", None),
                    "source_path": ENTRYPOINT_RELATIVE_PATH,
                    "source_blob_sha": source_blob_sha,
                })

            # Keep genuinely empty literal dictionaries, such as an empty
            # optional routing table. But when every child failed resolution,
            # propagate the sentinel so a parent cannot publish an empty
            # dictionary as a successfully extracted registry owner.
            if not result and len(failures) > failure_count_before:
                return _STATIC_UNRESOLVED
            return result

        if isinstance(node, (ast.List, ast.Tuple)):
            values: list[Any] = []
            for index, item in enumerate(node.elts):
                value = evaluate_static_node(
                    item,
                    registry_name=registry_name,
                    key_path=key_path + [index],
                    failures=failures,
                    resolved=resolved,
                )
                if value is _STATIC_UNRESOLVED:
                    return _STATIC_UNRESOLVED
                values.append(value)
            return tuple(values) if isinstance(node, ast.Tuple) else values

        if isinstance(node, ast.Subscript):
            base = evaluate_static_node(
                node.value,
                registry_name=registry_name,
                key_path=key_path,
                failures=failures,
                resolved=resolved,
            )
            index = evaluate_static_node(
                node.slice,
                registry_name=registry_name,
                key_path=key_path + ["<index>"],
                failures=failures,
                resolved=resolved,
            )
            if base is _STATIC_UNRESOLVED or index is _STATIC_UNRESOLVED:
                return _STATIC_UNRESOLVED

            if isinstance(base, Mapping):
                if index not in base:
                    record_unresolved(
                        failures,
                        registry_name=registry_name,
                        key_path=key_path,
                        node=node,
                        reason="UNRESOLVED_DICTIONARY_REFERENCE",
                    )
                    return _STATIC_UNRESOLVED
                return base[index]

            if (
                isinstance(base, (list, tuple, str))
                and isinstance(index, int)
                and not isinstance(index, bool)
            ):
                try:
                    return base[index]
                except IndexError:
                    record_unresolved(
                        failures,
                        registry_name=registry_name,
                        key_path=key_path,
                        node=node,
                        reason="UNRESOLVED_SEQUENCE_REFERENCE",
                    )
                    return _STATIC_UNRESOLVED

            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=node,
                reason="UNSUPPORTED_SUBSCRIPT_BASE",
            )
            return _STATIC_UNRESOLVED

        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left = evaluate_static_node(
                node.left,
                registry_name=registry_name,
                key_path=key_path,
                failures=failures,
                resolved=resolved,
            )
            right = evaluate_static_node(
                node.right,
                registry_name=registry_name,
                key_path=key_path,
                failures=failures,
                resolved=resolved,
            )
            if left is _STATIC_UNRESOLVED or right is _STATIC_UNRESOLVED:
                return _STATIC_UNRESOLVED

            allowed_types = (str, int, float, list, tuple)
            if (
                type(left) is type(right)
                and isinstance(left, allowed_types)
                and not isinstance(left, bool)
            ):
                try:
                    result = left + right
                    if not isinstance(result, float) or math.isfinite(result):
                        return result
                except (TypeError, OverflowError):
                    pass

            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=node,
                reason="UNSAFE_BINARY_OPERATION",
            )
            return _STATIC_UNRESOLVED

        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate_static_node(
                node.operand,
                registry_name=registry_name,
                key_path=key_path,
                failures=failures,
                resolved=resolved,
            )
            if value is _STATIC_UNRESOLVED:
                return _STATIC_UNRESOLVED
            if (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and (not isinstance(value, float) or math.isfinite(value))
            ):
                return +value if isinstance(node.op, ast.UAdd) else -value

            record_unresolved(
                failures,
                registry_name=registry_name,
                key_path=key_path,
                node=node,
                reason="UNSAFE_UNARY_OPERATION",
            )
            return _STATIC_UNRESOLVED

        record_unresolved(
            failures,
            registry_name=registry_name,
            key_path=key_path,
            node=node,
            reason="UNSUPPORTED_DYNAMIC_EXPRESSION",
        )
        return _STATIC_UNRESOLVED

    for node in module.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_names = [node.target.id]
            value_node = node.value
        elif isinstance(node, ast.Assign):
            target_names = [
                target.id
                for target in node.targets
                if isinstance(target, ast.Name)
            ]
            value_node = node.value
        else:
            continue

        if not target_names:
            continue

        for name in target_names:
            if name in _STATIC_REGISTRIES:
                value = evaluate_static_node(
                    value_node,
                    registry_name=name,
                    key_path=[],
                    failures=unresolved,
                    resolved=resolved_entries,
                )
                registry_value = (
                    value if isinstance(value, dict) else {}
                )
                found[_STATIC_REGISTRIES[name]] = registry_value
                if isinstance(value, dict):
                    namespace[name] = registry_value
                else:
                    namespace.pop(name, None)
                continue

            # Ordinary top-level constants are usable only when their whole
            # expression is statically resolvable. Diagnostics are emitted
            # later only when an unresolved name is actually referenced by a
            # wanted registry; arbitrary unrelated EntryPoint expressions do
            # not pollute the registry extraction report.
            ignored_failures: list[dict[str, Any]] = []
            ignored_resolved: list[dict[str, Any]] = []
            value = evaluate_static_node(
                value_node,
                registry_name="__CONSTANTS__",
                key_path=[name],
                failures=ignored_failures,
                resolved=ignored_resolved,
            )
            if value is _STATIC_UNRESOLVED:
                namespace.pop(name, None)
            else:
                namespace[name] = value

    for registry_name, output_name in _STATIC_REGISTRIES.items():
        registry_failures = [
            item for item in unresolved
            if item["registry"] == registry_name
        ]
        registry_counts[output_name] = {
            "resolved_entry_count": len(found[output_name]),
            "unresolved_entry_count": len(registry_failures),
        }

    extraction = {
        "status": "PARTIAL" if unresolved else "COMPLETE",
        "source_path": ENTRYPOINT_RELATIVE_PATH,
        "source_blob_sha": source_blob_sha,
        "registries": registry_counts,
        "resolved_entries": resolved_entries,
        "unresolved": unresolved,
    }
    return {**found, "extraction": extraction}


def _load_t16(root: Path, required: bool) -> tuple[Any | None, dict[str, Any]]:
    """Load and run exactly one existing T16 discovery snapshot."""
    repo_root = str(root)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    module_base = (
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T16_Repository_Intelligence_File_Discovery"
    )
    try:
        repository_module = importlib.import_module(
            module_base + ".repository_intelligence"
        )
        engine = repository_module.RepositoryIntelligenceEngine(root)
        snapshot = engine.discover()
    except Exception as exc:  # T16 boundary: classify the failure, do not swallow it silently.
        if required:
            raise AtlasGenerationError(
                "Existing T16 repository discovery failed; atlas generation is blocked. "
                f"Failure type: {type(exc).__name__}."
            ) from exc
        return None, {
            "status": "UNAVAILABLE",
            "failure_type": type(exc).__name__,
            "snapshot_count": 0,
        }

    metadata: dict[str, dict[str, Any]] = {}
    for item in snapshot.files:
        metadata[item.relative_path] = {
            "source_kind": getattr(item.source_kind, "value", str(item.source_kind)),
            "authority": getattr(item.authority, "value", str(item.authority)),
            "risk": getattr(item.risk, "value", str(item.risk)),
            "size_bytes": int(item.size_bytes),
            "t16_sha256": str(item.sha256),
            "is_symlink": bool(item.is_symlink),
        }
    module_records = [
        {
            "path": item.relative_path,
            "module_name": item.module_name,
            "imports": list(item.imports),
            "parse_valid": bool(item.parse_valid),
        }
        for item in snapshot.modules
    ]
    return {
        "metadata": metadata,
        "modules": module_records,
        "excluded_paths": list(snapshot.excluded_paths),
    }, {
        "status": "AVAILABLE",
        "snapshot_count": len(snapshot.files),
        "module_count": len(snapshot.modules),
    }


def _safe_relative_import_path(value: str) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        path = _safe_repo_path(value)
    except AtlasGenerationError:
        return None
    return path


def _git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(
        f"blob {len(raw)}\0".encode("ascii") + raw
    ).hexdigest()


def _git_blob_bytes(root: Path, sha: str) -> bytes:
    if not SHA_RE.fullmatch(sha):
        raise AtlasGenerationError("Refusing to read a blob with an invalid SHA.")
    return _run_git_bytes(root, "cat-file", "blob", sha)


def _entry_by_path(entries: Iterable[GitEntry]) -> dict[str, GitEntry]:
    result: dict[str, GitEntry] = {}
    for entry in entries:
        if entry.path in result:
            raise AtlasGenerationError(
                f"Duplicate tracked path while building indexes: {entry.path!r}"
            )
        result[entry.path] = entry
    return result


def _tracked_file_text(
    root: Path,
    entry: GitEntry,
    *,
    max_bytes: int = 2_000_000,
) -> str | None:
    if entry.object_type != "blob" or entry.is_symlink or entry.is_submodule:
        return None
    if entry.size_bytes is None or entry.size_bytes > max_bytes:
        return None
    raw = _git_blob_bytes(root, entry.object_sha)
    if _git_blob_sha(raw) != entry.object_sha:
        raise AtlasGenerationError(
            f"Git blob failed SHA verification: {entry.path}"
        )
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _document_reference_index(
    root: Path,
    entries: list[GitEntry],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract exact backtick paths from tracked documentation files."""
    known = {entry.path for entry in entries}
    references: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for entry in entries:
        if _path_category(entry) != "DOCUMENTATION" or _is_sensitive_path(entry.path):
            continue
        text = _tracked_file_text(root, entry, max_bytes=1_000_000)
        if text is None:
            continue
        for match in PATH_IN_CODE_RE.finditer(text):
            candidate = match.group(1).strip().strip("/")
            if candidate in known and candidate != entry.path:
                references.append({
                    "source_path": entry.path,
                    "target_path": candidate,
                    "evidence": "EXACT_BACKTICK_PATH",
                })
            elif "/" in candidate and not candidate.startswith(("http://", "https://")):
                skipped.append({
                    "source_path": entry.path,
                    "candidate": candidate[:240],
                    "reason": "NOT_AN_EXACT_TRACKED_PATH",
                })
    references.sort(key=lambda item: (item["source_path"], item["target_path"]))
    skipped.sort(key=lambda item: (item["source_path"], item["candidate"]))
    return references, skipped


def _workflow_reference_index(
    root: Path,
    entries: list[GitEntry],
) -> list[dict[str, Any]]:
    """Record exact reusable workflow/action references from tracked YAML."""
    known = {entry.path for entry in entries}
    results: list[dict[str, Any]] = []
    patterns = (
        re.compile(r"uses:\s*\./([A-Za-z0-9_./@-]+)"),
        re.compile(r"uses:\s*\.github/(actions|workflows)/([A-Za-z0-9_./@-]+)"),
    )
    for entry in entries:
        if not entry.path.startswith(".github/workflows/") or entry.size_bytes is None:
            continue
        text = _tracked_file_text(root, entry, max_bytes=1_000_000)
        if text is None:
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            for pattern in patterns:
                match = pattern.search(line)
                if not match:
                    continue
                raw = match.group(1) if len(match.groups()) == 1 else match.group(0).split("uses:", 1)[1].strip()
                raw = raw.split("@", 1)[0].strip()
                path = raw if raw.startswith(".github/") else ".github/" + raw.removeprefix("./")
                path = path.lstrip("/")
                if path in known:
                    results.append({
                        "workflow_path": entry.path,
                        "line": line_number,
                        "target_path": path,
                        "evidence": "EXACT_LOCAL_REUSABLE_WORKFLOW_REFERENCE",
                    })
    results.sort(key=lambda item: (item["workflow_path"], item["line"], item["target_path"]))
    return results
            "fingerprint": str(snapshot.fingerprint),
    }, {
        "status": "AVAILABLE",
        "schema_version": str(snapshot.schema_version),
        "snapshot_count": 1,
        "files_classified": len(metadata),
        "modules_observed": len(module_records),
        "t16_fingerprint": str(snapshot.fingerprint),
    }


def _static_imports_from_one_t16_snapshot(
    root: Path,
    t16_snapshot: Mapping[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[str], dict[str, int]]:
    """Use T16's parsers against the single snapshot; do not rescan the tree."""
    if not t16_snapshot:
        return [], [], {"python_files_attempted": 0, "web_files_attempted": 0}
    base = (
        "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
        "T16_Repository_Intelligence_File_Discovery.source_intelligence"
    )
    try:
        python_parser = importlib.import_module(base + ".source_parser")
        web_parser = importlib.import_module(base + ".web_source_parser")
    except Exception as exc:
        return [], [f"T16 parser module unavailable: {type(exc).__name__}"], {
            "python_files_attempted": 0,
            "web_files_attempted": 0,
        }

    source_meta = t16_snapshot.get("metadata", {})
    edges: list[dict[str, Any]] = []
    failures: list[str] = []
    attempted = {"python_files_attempted": 0, "web_files_attempted": 0}
    for path, item in sorted(source_meta.items(), key=lambda pair: pair[0].casefold()):
        if item.get("is_symlink") or _is_sensitive_path(path):
            continue
        suffix = PurePosixPath(path).suffix.casefold()
        if suffix in {".py", ".pyi"}:
            attempted["python_files_attempted"] += 1
            try:
                imports = python_parser.parse_imports(root, path)
                for evidence in imports:
                    edges.append({
                        "source_path": evidence.source_path,
                        "imported_name": evidence.imported_name,
                        "import_kind": evidence.import_kind,
                        "line_number": int(evidence.line_number),
                        "resolved_path": None,
                        "resolution": "SYMBOLIC_IMPORT_ONLY",
                        "confidence": "STATIC_PARSE_CONFIRMED",
                    })
            except Exception as exc:
                failures.append(f"{path}:{type(exc).__name__}")
        elif suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".scss", ".sass", ".less"}:
            attempted["web_files_attempted"] += 1
            try:
                imports = web_parser.parse_web_imports(root, path)
                for evidence in imports:
                    edges.append({
                        "source_path": evidence.source_path,
                        "imported_name": evidence.imported_name,
                        "import_kind": evidence.import_kind,
                        "line_number": int(evidence.line_number),
                        "resolved_path": evidence.resolved_path,
                        "resolution": "RESOLVED_LOCAL" if evidence.resolved_path else "UNRESOLVED_OR_EXTERNAL",
                        "confidence": "STATIC_PARSE_CONFIRMED",
                    })
            except Exception as exc:
                failures.append(f"{path}:{type(exc).__name__}")
    edges.sort(key=lambda item: (
        item["source_path"].casefold(),
        item["line_number"],
        item["import_kind"],
        item["imported_name"],
    ))
    return edges, sorted(failures, key=str.casefold), attempted


def _documentation_references(
    root: Path,
    entries: Iterable[GitEntry],
    known_paths: set[str],
    max_bytes: int = 1_000_000,
) -> tuple[list[dict[str, str]], list[str]]:
    refs: list[dict[str, str]] = []
    skipped: list[str] = []
    for entry in entries:
        if _path_category(entry) != "DOCUMENTATION" or entry.is_symlink or entry.is_submodule:
            continue
        if _is_sensitive_path(entry.path) or (entry.size_bytes or 0) > max_bytes:
            skipped.append(entry.path)
            continue
        try:
            content = (root / entry.path).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            skipped.append(entry.path)
            continue
        targets: set[str] = set()
        for candidate in PATH_IN_CODE_RE.findall(content):
            normalized = candidate.strip().replace("\\", "/")
            if normalized in known_paths and normalized != entry.path:
                targets.add(normalized)
        refs.extend(
            {"source_path": entry.path, "target_path": target, "evidence": "EXACT_BACKTICK_PATH"}
            for target in sorted(targets, key=str.casefold)
        )
    refs.sort(key=lambda item: (item["source_path"].casefold(), item["target_path"].casefold()))
    return refs, sorted(skipped, key=str.casefold)


def _workflow_jobs(root: Path, entries: Iterable[GitEntry]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for entry in entries:
        if not (entry.path.startswith(".github/workflows/") or "/.github/workflows/" in entry.path):
            continue
        record: dict[str, Any] = {
            "path": entry.path,
            "object_sha": entry.object_sha,
            "job_names": [],
            "job_parser": "INDENTATION_BASED_STATIC_HINT_ONLY",
        }
        if not entry.is_symlink and not entry.is_submodule and not _is_sensitive_path(entry.path):
            try:
                content = (root / entry.path).read_text(encoding="utf-8-sig")
                in_jobs = False
                for line in content.splitlines():
                    if re.match(r"^jobs:\s*(?:#.*)?$", line):
                        in_jobs = True
                        continue
                    if in_jobs and line and not line[0].isspace() and not line.startswith("#"):
                        break
                    if in_jobs:
                        match = re.match(r"^  ([A-Za-z0-9_-]+):\s*(?:#.*)?$", line)
                        if match:
                            record["job_names"].append(match.group(1))
            except (OSError, UnicodeError):
                record["job_parser"] = "UNREADABLE"
        result.append(record)
    return sorted(result, key=lambda item: item["path"].casefold())


def _git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()


def _entry_registry_provenance(
    literals: Mapping[str, Any],
    registry_name: str,
    key: str,
) -> dict[str, Any] | None:
    extraction = literals.get("extraction", {})
    if not isinstance(extraction, Mapping):
        return None
    for item in extraction.get("resolved_entries", []):
        if not (
            isinstance(item, Mapping)
            and item.get("registry") == registry_name
            and item.get("key_path") == [key]
        ):
            continue
        source_path = item.get("source_path")
        source_blob_sha = item.get("source_blob_sha")
        source_line = item.get("source_line")
        if (
            source_path != ENTRYPOINT_RELATIVE_PATH
            or not isinstance(source_blob_sha, str)
            or not SHA_RE.fullmatch(source_blob_sha)
            or not isinstance(source_line, int)
            or isinstance(source_line, bool)
            or source_line < 1
        ):
            return None
        return {
            "source_path": source_path,
            "source_blob_sha": source_blob_sha,
            "source_symbol": registry_name,
            "entry_key": key,
            "source_line": source_line,
            "value_source_line": item.get("value_source_line"),
            "evidence": "SAFE_STATIC_AST_REGISTRY_EXTRACTION",
        }
    return None


def _read_verified_tracked_bytes(root: Path, entry: GitEntry) -> bytes:
    if entry.object_type != "blob" or entry.is_symlink or entry.is_submodule:
        raise AtlasGenerationError(f"Refusing to read non-regular tracked source: {entry.path}")
    safe_path = _safe_repo_path(entry.path)
    candidate = root / safe_path
    try:
        resolved_root = root.resolve()
        resolved_candidate = candidate.resolve(strict=True)
        if resolved_root not in resolved_candidate.parents:
            raise AtlasGenerationError(f"Tracked source escapes repository root: {entry.path}")
        if not resolved_candidate.is_file():
            raise AtlasGenerationError(f"Tracked source is not a regular file: {entry.path}")
        raw = resolved_candidate.read_bytes()
    except (OSError, RuntimeError) as exc:
        raise AtlasGenerationError(f"Unable to read tracked source safely: {entry.path}") from exc
    if _git_blob_sha(raw) != entry.object_sha:
        raise AtlasGenerationError(f"Worktree bytes do not match the tracked Git blob: {entry.path}")
    return raw


def _contract_format(payload: Any) -> str:
    if not isinstance(payload, Mapping):
        return "UNKNOWN"
    if T16_MICROMODULE_REQUIRED_FIELDS.issubset(payload.keys()):
        return "T16_MICROMODULE_CONTRACT"
    if isinstance(payload.get("system_id"), str) and payload.get("system_id").strip():
        return "ACRL_SYSTEM_CONTRACT"
    if (
        isinstance(payload.get("contract_id"), str) and payload.get("contract_id").strip()
    ) or (
        isinstance(payload.get("schema_version"), (str, int))
        and isinstance(payload.get("layer"), str)
    ):
        return "ACRL_MODULE_CONTRACT"
    return "UNKNOWN"


def _is_contract_path(path: str) -> bool:
    name = PurePosixPath(path).name.casefold()
    return name.endswith(".contract.json") or name == "contract.json" or ("contract" in name and name.endswith(".json"))


def _acrl_owner_records(
    root: Path,
    entries: list[GitEntry],
    literals: Mapping[str, Any],
) -> dict[str, Any]:
    """Reconcile the fixed ACRL owner set with tracked files and EntryPoint evidence.

    This is a read-only reconciliation layer. It never creates missing registry
    keys, route owners, contracts, or task authorities. EntryPoint may point to
    an owner directory or to a tracked file inside it (as T07 currently does).
    """
    registry = literals.get("document_registry", {})
    routing = literals.get("acrl_owner_routing", {})
    if not isinstance(registry, Mapping):
        registry = {}
    if not isinstance(routing, Mapping):
        routing = {}

    tree_by_path = {item.path: item for item in entries}
    root_prefix = ACRL_ROOT_RELATIVE_PATH.rstrip("/") + "/"
    expected_directories = {
        directory for _, directory, _ in _REQUIRED_ACRL_OWNER_SPECS
    }
    owners: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for owner_code, owner_directory, expected_owner_key in _REQUIRED_ACRL_OWNER_SPECS:
        owner_path = root_prefix + owner_directory
        owner_prefix = owner_path + "/"
        owner_entries = [
            item for item in entries if item.path.startswith(owner_prefix)
        ]
        regular_entries = [
            item for item in owner_entries
            if item.object_type == "blob"
            and not item.is_symlink
            and not item.is_submodule
        ]
        evidence_entry = next(
            (
                item for item in regular_entries
                if PurePosixPath(item.path).name == "__init__.py"
            ),
            None,
        )
        if evidence_entry is None and regular_entries:
            evidence_entry = min(
                regular_entries,
                key=lambda item: (len(item.path), item.path.casefold()),
            )
        if evidence_entry is None and owner_entries:
            evidence_entry = min(
                owner_entries,
                key=lambda item: (len(item.path), item.path.casefold()),
            )

        directory_exists = bool(owner_entries)
        if not directory_exists:
            unresolved.append({
                "owner_code": owner_code,
                "owner_directory": owner_directory,
                "owner_path": owner_path,
                "reason": "ACRL_OWNER_DIRECTORY_NOT_TRACKED",
            })

        directory_evidence = None
        if evidence_entry is not None:
            directory_evidence = {
                "path": evidence_entry.path,
                "blob_sha": evidence_entry.object_sha,
                "file_mode": evidence_entry.mode,
                "object_type": evidence_entry.object_type,
                "evidence": "TRACKED_DESCENDANT_PROVES_DIRECTORY_BOUNDARY",
            }

        source_files = [
            {
                "path": item.path,
                "blob_sha": item.object_sha,
                "file_mode": item.mode,
                "object_type": item.object_type,
                "byte_size": item.size_bytes,
                "is_symlink": item.is_symlink,
                "is_submodule": item.is_submodule,
            }
            for item in sorted(owner_entries, key=lambda value: value.path.casefold())
        ]

        contracts: list[dict[str, Any]] = []
        for item in owner_entries:
            if (
                not _is_contract_path(item.path)
                or item.object_type != "blob"
                or item.is_symlink
                or item.is_submodule
            ):
                continue
            contract_record: dict[str, Any] = {
                "path": item.path,
                "blob_sha": item.object_sha,
                "file_mode": item.mode,
                "contract_format": "UNKNOWN",
                "parse_status": "NOT_READ",
                "evidence": "TRACKED_GIT_BLOB_SHA_VERIFIED_BEFORE_PARSE",
            }
            try:
                raw_contract = _read_verified_tracked_bytes(root, item)
                payload = json.loads(raw_contract.decode("utf-8-sig"))
                contract_record["contract_format"] = _contract_format(payload)
                contract_record["parse_status"] = (
                    "VALID_JSON_OBJECT"
                    if isinstance(payload, Mapping)
                    else "INVALID_ROOT_TYPE"
                )
                if isinstance(payload, Mapping):
                    contract_record["identity"] = {
                        key: payload[key]
                        for key in (
                            "module_id", "module_path", "contract_id",
                            "contract_version", "schema_version", "system_id",
                            "name", "layer", "status",
                        )
                        if isinstance(payload.get(key), (str, int, bool))
                    }
                    if contract_record["contract_format"] == "UNKNOWN":
                        unresolved.append({
                            "owner_code": owner_code,
                            "owner_directory": owner_directory,
                            "path": item.path,
                            "reason": "ACRL_OWNER_CONTRACT_FORMAT_UNSUPPORTED",
                        })
                else:
                    unresolved.append({
                        "owner_code": owner_code,
                        "owner_directory": owner_directory,
                        "path": item.path,
                        "reason": "ACRL_OWNER_CONTRACT_ROOT_NOT_OBJECT",
                    })
            except (AtlasGenerationError, UnicodeError, json.JSONDecodeError) as exc:
                contract_record["parse_status"] = (
                    "SOURCE_IDENTITY_MISMATCH"
                    if isinstance(exc, AtlasGenerationError)
                    else "INVALID_OR_UNREADABLE_JSON"
                )
                unresolved.append({
                    "owner_code": owner_code,
                    "owner_directory": owner_directory,
                    "path": item.path,
                    "reason": "ACRL_OWNER_CONTRACT_UNREADABLE_OR_UNVERIFIED",
                    "failure_type": type(exc).__name__,
                })
            contracts.append(contract_record)

        # Accept only an exact owner directory or a tracked descendant path.
        # This is necessary for the existing T07 bootstrap-module registration.
        registered_matches: list[tuple[str, Mapping[str, Any], str]] = []
        for registry_key, registry_value in registry.items():
            if not isinstance(registry_value, Mapping):
                continue
            raw_registered_path = registry_value.get("path")
            if not isinstance(raw_registered_path, str) or not raw_registered_path.strip():
                continue
            try:
                registered_path = _safe_repo_path(raw_registered_path)
            except AtlasGenerationError:
                continue
            if (
                registered_path == owner_path
                or registered_path.startswith(owner_prefix)
            ):
                registered_matches.append(
                    (str(registry_key), registry_value, registered_path)
                )

        document_registration: dict[str, Any]
        if len(registered_matches) == 1:
            registered_key, _, registered_path = registered_matches[0]
            provenance = _entry_registry_provenance(
                literals, "DOCUMENT_REGISTRY", registered_key
            )
            target_entry = tree_by_path.get(registered_path)
            target_is_directory = (
                registered_path == owner_path
                and any(item.path.startswith(owner_prefix) for item in owner_entries)
            )
            target_is_regular_file = (
                target_entry is not None
                and target_entry.object_type == "blob"
                and not target_entry.is_symlink
                and not target_entry.is_submodule
            )
            target_valid = target_is_directory or target_is_regular_file
            if target_valid and provenance is not None:
                registration_status = "REGISTERED_AND_PATH_MATCHES"
            elif target_valid:
                registration_status = "REGISTERED_WITHOUT_SOURCE_PROVENANCE"
            else:
                registration_status = "REGISTERED_PATH_NOT_TRACKED"

            document_registration = {
                "status": registration_status,
                "registered_owner_key": registered_key,
                "registered_path": registered_path,
                "registered_target_status": (
                    "TRACKED_DIRECTORY"
                    if target_is_directory
                    else "TRACKED_REGULAR_FILE"
                    if target_is_regular_file
                    else "NOT_TRACKED"
                ),
                "registered_target_blob_sha": (
                    target_entry.object_sha if target_is_regular_file else None
                ),
                "source_provenance": provenance,
            }
            if not target_valid or provenance is None:
                unresolved.append({
                    "owner_code": owner_code,
                    "owner_directory": owner_directory,
                    "reason": (
                        "ENTRYPOINT_REGISTRY_TARGET_NOT_TRACKED"
                        if not target_valid
                        else "ENTRYPOINT_REGISTRY_SOURCE_PROVENANCE_MISSING"
                    ),
                    "registry_key": registered_key,
                    "registered_path": registered_path,
                })
        elif len(registered_matches) > 1:
            document_registration = {
                "status": "MULTIPLE_REGISTRATIONS",
                "registered_owner_key": None,
                "registered_path": None,
                "registered_bindings": [
                    {
                        "registry_key": key,
                        "registered_path": registered_path,
                        "source_provenance": _entry_registry_provenance(
                            literals, "DOCUMENT_REGISTRY", key
                        ),
                    }
                    for key, _, registered_path in registered_matches
                ],
                "source_provenance": None,
            }
            unresolved.append({
                "owner_code": owner_code,
                "owner_directory": owner_directory,
                "reason": "MULTIPLE_ENTRYPOINT_REGISTRATIONS_FOR_ONE_ACRL_OWNER",
                "registry_keys": sorted(
                    (item[0] for item in registered_matches),
                    key=str.casefold,
                ),
            })
        else:
            expected_registration = registry.get(expected_owner_key)
            if (
                isinstance(expected_registration, Mapping)
                and isinstance(expected_registration.get("path"), str)
            ):
                document_registration = {
                    "status": "PATH_MISMATCH",
                    "registered_owner_key": expected_owner_key,
                    "registered_path": expected_registration.get("path"),
                    "source_provenance": _entry_registry_provenance(
                        literals, "DOCUMENT_REGISTRY", expected_owner_key
                    ),
                }
                unresolved.append({
                    "owner_code": owner_code,
                    "owner_directory": owner_directory,
                    "reason": "ENTRYPOINT_DOCUMENT_REGISTRY_PATH_MISMATCH",
                    "registry_key": expected_owner_key,
                    "registered_path": expected_registration.get("path"),
                    "expected_path": owner_path,
                })
            else:
                document_registration = {
                    "status": "NOT_REGISTERED",
                    "registered_owner_key": None,
                    "registered_path": None,
                    "source_provenance": None,
                }
                unresolved.append({
                    "owner_code": owner_code,
                    "owner_directory": owner_directory,
                    "owner_path": owner_path,
                    "reason": "ENTRYPOINT_DOCUMENT_REGISTRY_NOT_REGISTERED",
                    "expected_owner_key": expected_owner_key,
                })

        matching_routes = [
            (str(route_key), route_owner_key)
            for route_key, route_owner_key in routing.items()
            if route_owner_key == expected_owner_key
        ]
        route_records: list[dict[str, Any]] = []
        for route_key, route_owner_key in sorted(
            matching_routes, key=lambda pair: pair[0].casefold()
        ):
            route_provenance = _entry_registry_provenance(
                literals, "ACRL_OWNER_ROUTING", route_key
            )
            provenance_status = (
                "VERIFIED" if route_provenance is not None else "MISSING_OR_UNVERIFIED"
            )
            route_records.append({
                "route_key": route_key,
                "owner_key": route_owner_key,
                "source_provenance": route_provenance,
                "provenance_status": provenance_status,
            })
            if provenance_status != "VERIFIED":
                unresolved.append({
                    "owner_code": owner_code,
                    "owner_directory": owner_directory,
                    "reason": "ACRL_OWNER_ROUTING_SOURCE_PROVENANCE_MISSING",
                    "route_key": route_key,
                })

        if not route_records:
            routing_status = "NOT_ROUTED"
            unresolved.append({
                "owner_code": owner_code,
                "owner_directory": owner_directory,
                "owner_path": owner_path,
                "reason": "ACRL_OWNER_ROUTING_NOT_REGISTERED",
                "expected_owner_key": expected_owner_key,
            })
        elif all(item["provenance_status"] == "VERIFIED" for item in route_records):
            routing_status = "ROUTED_AND_PROVENANCE_VERIFIED"
        else:
            routing_status = "ROUTED_WITH_MISSING_PROVENANCE"

        owners.append({
            "owner_code": owner_code,
            "owner_directory": owner_directory,
            "owner_key": expected_owner_key,
            "owner_path": owner_path,
            "directory_status": "TRACKED" if directory_exists else "NOT_TRACKED",
            "directory_evidence": directory_evidence,
            "source_files": source_files,
            "source_file_count": len(source_files),
            "contracts": contracts,
            "contract_count": len(contracts),
            "entrypoint_document_registry": document_registration,
            "acrl_owner_routing": {
                "status": routing_status,
                "routes": route_records,
            },
        })

    # Surface other Txx directories without creating guessed owner keys.
    unsupported_directories: dict[str, list[GitEntry]] = {}
    root_parts = PurePosixPath(ACRL_ROOT_RELATIVE_PATH).parts
    for entry in entries:
        parts = PurePosixPath(entry.path).parts
        if len(parts) <= len(root_parts) or parts[:len(root_parts)] != root_parts:
            continue
        directory = parts[len(root_parts)]
        if (
            re.fullmatch(r"T\d{2}_.+", directory)
            and directory not in expected_directories
        ):
            unsupported_directories.setdefault(directory, []).append(entry)

    unsupported_owner_directories = [
        {
            "owner_code": directory.split("_", 1)[0],
            "owner_directory": directory,
            "owner_key": None,
            "owner_path": root_prefix + directory,
            "status": "OUTSIDE_TASK2_REGISTER_NO_OWNER_KEY_INFERRED",
            "source_files": [
                {
                    "path": entry.path,
                    "blob_sha": entry.object_sha,
                    "file_mode": entry.mode,
                    "object_type": entry.object_type,
                }
                for entry in sorted(
                    directory_entries,
                    key=lambda value: value.path.casefold(),
                )
            ],
        }
        for directory, directory_entries in sorted(
            unsupported_directories.items(),
            key=lambda pair: pair[0].casefold(),
        )
    ]

    unresolved.sort(key=lambda item: (
        str(item.get("owner_code", "")).casefold(),
        str(item.get("reason", "")).casefold(),
        str(item.get("path", "")).casefold(),
    ))
    return {
        "status": "COMPLETE" if not unresolved else "PARTIAL",
        "source": "EXISTING_ACRL_OWNER_DIRECTORIES_AND_ENTRYPOINT_REGISTRIES",
        "owner_root": ACRL_ROOT_RELATIVE_PATH,
        "required_owner_codes": sorted({
            item[0] for item in _REQUIRED_ACRL_OWNER_SPECS
        }),
        "owner_record_count": len(owners),
        "owners": owners,
        "unsupported_owner_directories": unsupported_owner_directories,
        "unresolved": unresolved,
        "no_owner_or_registry_was_created": True,
        "no_inferred_owner_key_for_unregistered_directory": True,
    }


def _t16_owner_integration(
    root: Path,
    entries: list[GitEntry],
    acrl_owners: Mapping[str, Any],
    imports: list[dict[str, Any]],
    t16_snapshot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Reuse T16 graph types and single-file symbol extraction without a second repository scan."""
    tree_by_path = {item.path: item for item in entries}
    components: list[dict[str, Any]] = []
    component_entries: dict[str, GitEntry] = {}
    for name, suffix, role in T16_COMPONENT_SPECS:
        path = T16_ROOT_RELATIVE_PATH + "/" + suffix
        entry = tree_by_path.get(path)
        if entry is not None:
            # Fail closed if a T16 owner module in the worktree no longer
            # matches the exact tracked Git object used as the architecture baseline.
            _read_verified_tracked_bytes(root, entry)
            component_entries[name] = entry
            components.append({
                "component": name, "path": entry.path, "blob_sha": entry.object_sha,
                "file_mode": entry.mode, "object_type": entry.object_type, "role": role,
                "evidence": "EXACT_TRACKED_GIT_BLOB_SHA_VERIFIED",
            })

    owner_records = acrl_owners.get("owners", []) if isinstance(acrl_owners, Mapping) else []
    source_paths: set[str] = set()
    for owner in owner_records:
        for source in owner.get("source_files", []):
            path = source.get("path")
            if (
                isinstance(path, str)
                and PurePosixPath(path).suffix.casefold() in {".py", ".pyi"}
                and source.get("object_type") == "blob"
                and source.get("is_symlink") is not True
                and source.get("is_submodule") is not True
                and not _is_sensitive_path(path)
                and path in tree_by_path
            ):
                source_paths.add(path)

    dependency_graph: dict[str, Any] = {
        "status": "PARTIAL", "owner": "EXISTING_T16_DEPENDENCY_GRAPH_TYPES",
        "nodes": [], "edges": [], "edge_count": 0, "fingerprint": None, "limitations": [],
    }
    dependency_component = component_entries.get("dependency_graph")
    if dependency_component is not None:
        try:
            module_name = (
                "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
                "T16_Repository_Intelligence_File_Discovery.source_intelligence.dependency_graph"
            )
            dependency_module = importlib.import_module(module_name)
            node_paths: set[str] = set()
            if isinstance(t16_snapshot, Mapping):
                for path, metadata in t16_snapshot.get("metadata", {}).items():
                    if not metadata.get("is_symlink") and PurePosixPath(path).suffix.casefold() in {
                        ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
                        ".css", ".scss", ".sass", ".less",
                    }:
                        node_paths.add(path)
            else:
                node_paths.update(source_paths)
            edge_objects = []
            edge_records: list[dict[str, Any]] = []
            for item in imports:
                source_path = item.get("source_path")
                imported_name = item.get("imported_name")
                import_kind = item.get("import_kind")
                line_number = item.get("line_number")
                if not (
                    isinstance(source_path, str) and isinstance(imported_name, str)
                    and isinstance(import_kind, str) and isinstance(line_number, int)
                ):
                    dependency_graph["limitations"].append("Import record does not match the T16 DependencyEdge contract.")
                    continue
                resolved_path = item.get("resolved_path")
                edge_objects.append(dependency_module.DependencyEdge(
                    source_path=source_path, imported_name=imported_name,
                    import_kind=import_kind, line_number=line_number,
                    resolved_path=resolved_path if isinstance(resolved_path, str) else None,
                ))
                source_entry = tree_by_path.get(source_path)
                target_entry = tree_by_path.get(resolved_path) if isinstance(resolved_path, str) else None
                edge_records.append({
                    "source_path": source_path,
                    "source_blob_sha": source_entry.object_sha if source_entry else None,
                    "imported_name": imported_name, "import_kind": import_kind,
                    "line_number": line_number, "resolved_path": resolved_path,
                    "target_blob_sha": target_entry.object_sha if target_entry else None,
                    "resolution": item.get("resolution"), "confidence": item.get("confidence"),
                })
            graph = dependency_module.DependencyGraph(
                nodes=tuple(sorted(node_paths, key=str.casefold)),
                edges=tuple(edge_objects),
            )
            payload = {"nodes": list(graph.nodes), "edges": edge_records}
            dependency_graph.update({
                "status": "AVAILABLE" if not dependency_graph["limitations"] else "PARTIAL",
                "nodes": list(graph.nodes), "edges": edge_records, "edge_count": len(edge_records),
                "fingerprint": hashlib.sha256(json.dumps(
                    payload, sort_keys=True, separators=(",", ":")
                ).encode("utf-8")).hexdigest(),
                "graph_type": "T16.DependencyGraph",
                "topology_source": (
                    "REUSED_EXISTING_T16_DISCOVERY_SNAPSHOT"
                    if isinstance(t16_snapshot, Mapping)
                    else "TRACKED_OWNER_PATHS_ONLY_FOR_DIRECT_OWNER_INTEGRATION"
                ),
            })
        except Exception as exc:
            dependency_graph["limitations"].append(
                "Existing T16 dependency graph types unavailable or incompatible: " + type(exc).__name__
            )
            dependency_graph["failure_type"] = type(exc).__name__
    else:
        dependency_graph["limitations"].append(
            "Existing T16 dependency graph component is absent from the supplied Git tree."
        )

    symbol_records: list[dict[str, Any]] = []
    symbol_failures: list[dict[str, str]] = []
    symbol_skipped: list[dict[str, str]] = []
    symbol_component = component_entries.get("symbol_extractor")
    if symbol_component is not None:
        try:
            module_name = (
                "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
                "T16_Repository_Intelligence_File_Discovery.symbol_intelligence.symbols"
            )
            extractor = importlib.import_module(module_name).extract_symbols
            for source_path in sorted(source_paths, key=str.casefold):
                entry = tree_by_path[source_path]
                if (entry.size_bytes or 0) > T16_SYMBOL_MAX_FILE_BYTES:
                    symbol_skipped.append({"source_path": source_path, "reason": "SOURCE_EXCEEDS_PER_FILE_SYMBOL_BUDGET"})
                    continue
                try:
                    _read_verified_tracked_bytes(root, entry)
                    extracted = extractor(root, source_path)
                    _read_verified_tracked_bytes(root, entry)
                    for symbol in extracted:
                        symbol_records.append({
                            "source_path": symbol.source_path, "source_blob_sha": entry.object_sha,
                            "qualified_name": symbol.qualified_name, "symbol_name": symbol.symbol_name,
                            "kind": symbol.kind, "line_number": int(symbol.line_number),
                            "end_line_number": int(symbol.end_line_number),
                            "evidence": "EXISTING_T16_SINGLE_FILE_AST_EXTRACTOR",
                        })
                except Exception as exc:
                    symbol_failures.append({"source_path": source_path, "failure_type": type(exc).__name__})
        except Exception as exc:
            symbol_failures.append({"source_path": symbol_component.path, "failure_type": type(exc).__name__})
    else:
        symbol_failures.append({
            "source_path": T16_ROOT_RELATIVE_PATH + "/symbol_intelligence/symbols.py",
            "failure_type": "EXISTING_T16_SYMBOL_EXTRACTOR_NOT_TRACKED",
        })
    symbol_records.sort(key=lambda item: (
        item["source_path"].casefold(), item["line_number"], item["qualified_name"].casefold()
    ))
    symbol_intelligence = {
        "status": "AVAILABLE" if source_paths and not symbol_failures and not symbol_skipped else "PARTIAL",
        "owner": "EXISTING_ACRL_T16_SYMBOL_INTELLIGENCE",
        "symbol_snapshot_policy": "REUSE_T16_SINGLE_FILE_SYMBOL_EXTRACTOR; DO_NOT_CALL_FULL_REPOSITORY_SYMBOL_SNAPSHOT",
        "source_file_count": len(source_paths),
        "source_files": [
            {"path": path, "blob_sha": tree_by_path[path].object_sha}
            for path in sorted(source_paths, key=str.casefold)
        ],
        "symbol_count": len(symbol_records), "records": symbol_records,
        "failures": symbol_failures, "skipped": symbol_skipped,
    }

    contract_graph: dict[str, Any] = {
        "status": "NO_COMPATIBLE_MICROMODULE_CONTRACTS",
        "owner": "EXISTING_T16_CONTRACT_GRAPH_TYPES",
        "contracts": [], "unsupported_contracts": [], "fingerprint": None, "failures": [],
    }
    compatible_contracts = []
    for owner in owner_records:
        for contract in owner.get("contracts", []):
            path = contract.get("path")
            entry = tree_by_path.get(path) if isinstance(path, str) else None
            if entry is None:
                continue
            if contract.get("contract_format") != "T16_MICROMODULE_CONTRACT":
                contract_graph["unsupported_contracts"].append({
                    "path": entry.path, "blob_sha": entry.object_sha,
                    "contract_format": contract.get("contract_format", "UNKNOWN"),
                    "owner_code": owner.get("owner_code"), "owner_directory": owner.get("owner_directory"),
                })
                continue
            try:
                raw = _read_verified_tracked_bytes(root, entry)
                compatible_contracts.append((entry, json.loads(raw.decode("utf-8-sig"))))
            except Exception as exc:
                contract_graph["failures"].append({"path": entry.path, "failure_type": type(exc).__name__})

    contract_component = component_entries.get("contract_graph")
    if compatible_contracts and contract_component is not None:
        try:
            module_name = (
                "REOS_CONTROL_CENTER.AUTONOMY_ENGINE.continuity.acrl."
                "T16_Repository_Intelligence_File_Discovery.contract_graph"
            )
            contract_module = importlib.import_module(module_name)
            parsed = tuple(
                contract_module.MicroModuleContract.from_dict(payload)
                for _, payload in compatible_contracts
            )
            contract_module.ContractGraphReader._validate(list(parsed))
            graph = contract_module.ContractGraph(contracts=parsed)
            contract_records = [
                {
                    "path": entry.path, "blob_sha": entry.object_sha,
                    "module_id": item.module_id, "module_path": item.module_path,
                    "status": item.status, "owner": item.owner, "layer": item.layer,
                    "derived_from": list(item.derived_from), "depends_on": list(item.depends_on),
                    "consumes": list(item.consumes), "produces": list(item.produces),
                    "supersedes": list(item.supersedes), "replaces": list(item.replaces),
                }
                for (entry, _), item in zip(compatible_contracts, parsed)
            ]
            contract_graph.update({
                "status": "PARTIAL" if contract_graph["unsupported_contracts"] or contract_graph["failures"] else "AVAILABLE",
                "contracts": contract_records, "fingerprint": graph.fingerprint(),
                "graph_type": "T16.ContractGraph",
            })
        except Exception as exc:
            contract_graph["status"] = "INVALID_OR_UNAVAILABLE"
            contract_graph["failures"].append({"path": contract_component.path, "failure_type": type(exc).__name__})
    elif compatible_contracts and contract_component is None:
        contract_graph["status"] = "INVALID_OR_UNAVAILABLE"
        contract_graph["failures"].append({
            "path": T16_ROOT_RELATIVE_PATH + "/contract_graph.py",
            "failure_type": "EXISTING_T16_CONTRACT_GRAPH_COMPONENT_NOT_TRACKED",
        })
    if not compatible_contracts and contract_graph["failures"]:
        contract_graph["status"] = "INVALID_OR_UNAVAILABLE"

    # Build the ACRL-only dependency view by filtering the existing T16
    # static-import records. This does not launch a second topology scan.
    owner_nodes_by_path: dict[str, dict[str, Any]] = {}
    owner_binding_by_source: dict[str, tuple[str, str]] = {}
    owner_extensions = {
        ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx",
        ".mjs", ".cjs", ".css", ".scss", ".sass", ".less",
    }
    for owner in owner_records:
        for source in owner.get("source_files", []):
            source_path = source.get("path")
            entry = tree_by_path.get(source_path) if isinstance(source_path, str) else None
            if (
                entry is None
                or entry.object_type != "blob"
                or entry.is_symlink
                or entry.is_submodule
                or _is_sensitive_path(source_path)
                or PurePosixPath(source_path).suffix.casefold() not in owner_extensions
            ):
                continue
            owner_nodes_by_path[source_path] = {
                "path": source_path,
                "blob_sha": entry.object_sha,
                "file_mode": entry.mode,
                "owner_code": owner.get("owner_code"),
                "owner_key": owner.get("owner_key"),
                "owner_directory": owner.get("owner_directory"),
            }
            owner_binding_by_source[source_path] = (
                str(owner.get("owner_code", "UNKNOWN")),
                str(owner.get("owner_key", "")),
            )

    owner_edges: list[dict[str, Any]] = []
    for item in imports:
        source_path = item.get("source_path")
        binding = (
            owner_binding_by_source.get(source_path)
            if isinstance(source_path, str)
            else None
        )
        if binding is None:
            continue
        source_entry = tree_by_path.get(source_path)
        if (
            source_entry is None
            or source_entry.object_type != "blob"
            or source_entry.is_symlink
            or source_entry.is_submodule
        ):
            continue
        target_path = item.get("resolved_path")
        target_entry = (
            tree_by_path.get(target_path)
            if isinstance(target_path, str)
            else None
        )
        target_is_regular = (
            target_entry is not None
            and target_entry.object_type == "blob"
            and not target_entry.is_symlink
            and not target_entry.is_submodule
        )
        owner_edges.append({
            "owner_code": binding[0],
            "owner_key": binding[1],
            "source_path": source_path,
            "source_blob_sha": source_entry.object_sha,
            "imported_name": item.get("imported_name"),
            "import_kind": item.get("import_kind"),
            "line_number": item.get("line_number"),
            "target_path": target_path,
            "target_blob_sha": target_entry.object_sha if target_is_regular else None,
            "target_evidence": (
                "TRACKED_LOCAL_TARGET_SHA_VERIFIED"
                if target_is_regular
                else "RESOLVED_TARGET_NOT_A_TRACKED_REGULAR_FILE"
                if isinstance(target_path, str)
                else "SYMBOLIC_OR_EXTERNAL_TARGET_NO_LOCAL_BLOB_CLAIM"
            ),
            "resolution": item.get("resolution"),
            "confidence": item.get("confidence"),
        })
    owner_edges.sort(key=lambda item: (
        str(item["source_path"]).casefold(),
        int(item["line_number"] or 0),
        str(item["import_kind"]),
        str(item["imported_name"]),
    ))
    owner_graph_payload = {
        "nodes": [
            owner_nodes_by_path[path]
            for path in sorted(owner_nodes_by_path, key=str.casefold)
        ],
        "edges": owner_edges,
    }
    dependency_graph["acrl_owner_subgraph"] = {
        "status": "AVAILABLE",
        "node_count": len(owner_nodes_by_path),
        "edge_count": len(owner_edges),
        **owner_graph_payload,
        "fingerprint": hashlib.sha256(json.dumps(
            owner_graph_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")).hexdigest(),
        "evidence_policy": (
            "FILTER_EXISTING_T16_IMPORT_EVIDENCE; SOURCE_BLOB_SHA_REQUIRED; "
            "TARGET_BLOB_SHA_ONLY_WHEN_EXACT_TRACKED_REGULAR_FILE"
        ),
        "second_repository_topology_scan_performed": False,
    }

    missing_components = sorted(
        {name for name, _, _ in T16_COMPONENT_SPECS}.difference(component_entries),
        key=str.casefold,
    )

    return {
        "owner": "EXISTING_ACRL_T16",
        "status": "AVAILABLE" if (
            dependency_graph["status"] == "AVAILABLE"
            and symbol_intelligence["status"] == "AVAILABLE"
            and contract_graph["status"] in {"AVAILABLE", "NO_COMPATIBLE_MICROMODULE_CONTRACTS"}
            and not missing_components
        ) else "PARTIAL",
        "components": components,
        "missing_components": missing_components,
        "dependency_graph": dependency_graph,
        "symbol_intelligence": symbol_intelligence,
        "contract_graph": contract_graph,
        "second_repository_topology_scan_performed": False,
        "symbol_snapshot_policy": "REUSE_T16_SINGLE_FILE_SYMBOL_EXTRACTOR; DO_NOT_CALL_FULL_REPOSITORY_SYMBOL_SNAPSHOT",
        "no_duplicate_t16_engine_created": True,
        "no_full_repository_dependency_or_symbol_scan_invoked": True,
    }



def _entrypoint_owner_records(literals: Mapping[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    registry = literals.get("document_registry", {})
    extraction = literals.get("extraction", {})
    source_path = extraction.get("source_path") if isinstance(extraction, Mapping) else None
    source_blob_sha = extraction.get("source_blob_sha") if isinstance(extraction, Mapping) else None

    resolved_by_key = {
        item["key_path"][0]: item
        for item in extraction.get("resolved_entries", [])
        if (
            isinstance(item, Mapping)
            and item.get("registry") == "DOCUMENT_REGISTRY"
            and len(item.get("key_path", [])) == 1
        )
    } if isinstance(extraction, Mapping) else {}

    seen_paths: dict[str, str] = {}
    if isinstance(registry, Mapping):
        for key, value in sorted(registry.items(), key=lambda pair: str(pair[0]).casefold()):
            if not isinstance(value, Mapping):
                continue

            owner_path = value.get("path")
            if not isinstance(owner_path, str) or not owner_path.strip():
                # A pathless or dynamically-derived registry fragment is not
                # sufficient evidence to publish a document owner.
                continue

            previous_owner = seen_paths.get(owner_path)
            if previous_owner is not None:
                raise AtlasGenerationError(
                    "Duplicate document registry owner path "
                    f"{owner_path!r}: {previous_owner!r} and {str(key)!r}."
                )
            seen_paths[owner_path] = str(key)

            source_record = resolved_by_key.get(str(key))
            if (
                source_record is None
                or not isinstance(source_path, str)
                or not isinstance(source_blob_sha, str)
                or not SHA_RE.fullmatch(source_blob_sha)
            ):
                raise AtlasGenerationError(
                    f"Document registry owner {str(key)!r} has no exact EntryPoint source provenance."
                )

            records.append({
                "owner_key": str(key),
                "path": owner_path,
                "role": value.get("role"),
                "authority": value.get("authority"),
                "evidence": "AI_AGENT_ENTRYPOINT_DOCUMENT_REGISTRY",
                "source_provenance": {
                    "source_path": source_path,
                    "source_blob_sha": source_blob_sha,
                    "source_symbol": "DOCUMENT_REGISTRY",
                    "entry_key": str(key),
                    "source_line": source_record.get("source_line"),
                },
            })
    return records


def _index_records(entries: list[GitEntry], t16_snapshot: Mapping[str, Any] | None,
                   entrypoint_literals: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    registry = entrypoint_literals.get("document_registry", {})
    t16_meta = t16_snapshot.get("metadata", {}) if t16_snapshot else {}
    inventory: list[dict[str, Any]] = []
    for entry in entries:
        info = t16_meta.get(entry.path, {})
        category = _path_category(entry)
        if info:
            source_kind = info.get("source_kind", "UNKNOWN")
            authority = info.get("authority", "UNKNOWN")
            risk = info.get("risk", "UNKNOWN")
            classification_evidence = "T16_EXISTING_CLASSIFIER"
        else:
            source_kind = category
            authority = "UNKNOWN"
            risk = "SENSITIVE" if _is_sensitive_path(entry.path) else "UNKNOWN"
            classification_evidence = "GIT_TREE_PATH_ONLY"
        inventory.append({
            "path": entry.path,
            "mode": entry.mode,
            "object_type": entry.object_type,
            "object_sha": entry.object_sha,
            "byte_size": entry.size_bytes,
            "is_symlink": entry.is_symlink,
            "is_submodule": entry.is_submodule,
            "category": category,
            "source_kind": source_kind,
            "authority_classification": authority,
            "risk_classification": risk,
            "classification_evidence": classification_evidence,
            "owner": _infer_owner(entry.path, registry),
            "domains": _path_domains(entry.path),
        })
    indexes: dict[str, list[dict[str, Any]]] = {
        "api_and_contracts": [],
        "database_and_persistence": [],
        "events_and_workflows": [],
        "tests": [],
        "dependency_manifests": [],
        "documentation": [],
        "ci_workflows": [],
        "sensitive_or_secret_paths": [],
        "submodules": [],
        "symlinks": [],
        "unclassified": [],
    }
    for item in inventory:
        path = item["path"]
        domains = set(item["domains"])
        category = item["category"]
        target_indices = []
        if "API_OR_CONTRACT" in domains:
            target_indices.append("api_and_contracts")
        if "DATABASE_AND_PERSISTENCE" in domains:
            target_indices.append("database_and_persistence")
        if "EVENTS_AND_WORKFLOWS" in domains:
            target_indices.append("events_and_workflows")
        if category == "TEST":
            target_indices.append("tests")
        if "DEPENDENCY_MANAGEMENT" in domains:
            target_indices.append("dependency_manifests")
        if category == "DOCUMENTATION":
            target_indices.append("documentation")
        if "CI_CD_AND_AUTOMATION" in domains:
            target_indices.append("ci_workflows")
        if category == "SENSITIVE_OR_SECRET_MATERIAL":
            target_indices.append("sensitive_or_secret_paths")
        if item["is_submodule"]:
            target_indices.append("submodules")
        if item["is_symlink"]:
            target_indices.append("symlinks")
        if category == "UNKNOWN" or item["source_kind"] == "UNKNOWN":
            target_indices.append("unclassified")
        for key in target_indices:
            indexes[key].append({"path": path, "object_sha": item["object_sha"]})
    return inventory, indexes


def _canonical_fingerprint(payload: Mapping[str, Any]) -> str:
    body = dict(payload)
    body.pop("integrity", None)
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_schema_contract(schema: Mapping[str, Any]) -> None:
    """Validate the checked-in JSON Schema contract without extra dependencies."""
    required = {
        "atlas_schema_version", "status", "repository", "source_baseline",
        "authority_model", "coverage", "inventory", "architecture",
        "relationships", "provenance", "known_limitations", "integrity",
    }
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        raise AtlasGenerationError("Atlas schema must use JSON Schema draft 2020-12.")
    schema_required = set(schema.get("required", []))
    if schema_required != required:
        raise AtlasGenerationError("Atlas schema top-level required fields do not match the generator contract.")
    properties = schema.get("properties")
    if not isinstance(properties, Mapping) or not required.issubset(properties):
        raise AtlasGenerationError("Atlas schema is missing one or more required top-level property definitions.")
    status_enum = set(properties.get("status", {}).get("enum", []))
    if status_enum != {"CURRENT", "INVENTORY_CURRENT_SEMANTICS_PARTIAL"}:
        raise AtlasGenerationError("Atlas schema status enum does not match generated status states.")
    if properties.get("atlas_schema_version", {}).get("const") != "1.0.0":
        raise AtlasGenerationError("Atlas schema version does not match the generator version contract.")


def _atlas_status(
    *,
    t16_available: bool,
    parser_failures: Iterable[str],
    invalid_t16_modules: Iterable[str],
) -> str:
    """Never label semantic enrichment current when any parser failed."""
    if t16_available and not tuple(parser_failures) and not tuple(invalid_t16_modules):
        return "CURRENT"
    return "INVENTORY_CURRENT_SEMANTICS_PARTIAL"


def validate_atlas(atlas: Mapping[str, Any]) -> None:
    required = {
        "atlas_schema_version", "status", "repository", "source_baseline",
        "authority_model", "coverage", "inventory", "architecture",
        "relationships", "provenance", "known_limitations", "integrity",
    }
    missing = required.difference(atlas)
    if missing:
        raise AtlasGenerationError(f"Atlas missing required sections: {sorted(missing)}")
    if atlas.get("atlas_schema_version") != "1.0.0":
        raise AtlasGenerationError("Atlas schema version is unsupported.")
    if atlas.get("status") not in {"CURRENT", "INVENTORY_CURRENT_SEMANTICS_PARTIAL"}:
        raise AtlasGenerationError("Atlas status is missing or unsupported.")
    if atlas.get("repository") != REPOSITORY_FULL_NAME:
        raise AtlasGenerationError("Atlas repository identity does not match HOMIO.")

    baseline = atlas.get("source_baseline")
    if not isinstance(baseline, Mapping):
        raise AtlasGenerationError("Atlas source baseline is not an object.")
    exact_baseline = {
        "repository": REPOSITORY_FULL_NAME,
        "source_branch": SOURCE_BRANCH,
        "state_json_path": STATE_RELATIVE_PATH,
        "entrypoint_path": ENTRYPOINT_RELATIVE_PATH,
        "reference_branch": REFERENCE_BRANCH,
        "reference_path": ATLAS_RELATIVE_PATH,
    }
    for key, value in exact_baseline.items():
        if baseline.get(key) != value:
            raise AtlasGenerationError(f"Atlas source baseline has an invalid {key}.")
    for key in ("source_commit_sha", "source_tree_sha", "state_json_blob_sha", "entrypoint_blob_sha"):
        if not SHA_RE.fullmatch(str(baseline.get(key, ""))):
            raise AtlasGenerationError(f"Atlas source baseline has an invalid {key}.")

    inventory = atlas.get("inventory")
    if not isinstance(inventory, Mapping) or inventory.get("source") != "git ls-tree -r -z --full-tree HEAD":
        raise AtlasGenerationError("Atlas inventory source is not the complete Git tracked tree.")
    entries = inventory.get("entries")
    if not isinstance(entries, list) or not entries:
        raise AtlasGenerationError("Atlas tracked inventory is empty or malformed.")
    paths = [item.get("path") if isinstance(item, Mapping) else None for item in entries]
    if any(not isinstance(path, str) for path in paths):
        raise AtlasGenerationError("Atlas inventory contains an invalid path record.")
    if len(paths) != len(set(paths)):
        raise AtlasGenerationError("Atlas inventory contains duplicate paths.")
    for item in entries:
        path = _safe_repo_path(str(item["path"]))
        if path != item["path"] or not SHA_RE.fullmatch(str(item.get("object_sha", ""))):
            raise AtlasGenerationError("Atlas inventory contains an invalid tracked object.")
        if item.get("object_type") not in {"blob", "commit"}:
            raise AtlasGenerationError(f"Atlas inventory has an invalid object type at {path!r}.")

    coverage = atlas.get("coverage")
    if not isinstance(coverage, Mapping):
        raise AtlasGenerationError("Atlas coverage section is not an object.")
    tracked_count = coverage.get("tracked_entry_count")
    inventory_count = coverage.get("inventory_entry_count")
    if (
        coverage.get("inventory_complete") is not True
        or not isinstance(tracked_count, int)
        or isinstance(tracked_count, bool)
        or not isinstance(inventory_count, int)
        or isinstance(inventory_count, bool)
        or tracked_count != len(entries)
        or inventory_count != len(entries)
    ):
        raise AtlasGenerationError("Atlas inventory completeness claim does not match exact tracked entry count.")
    if coverage.get("runtime_relationships_proven") is not False:
        raise AtlasGenerationError("Atlas must not claim runtime relationships are proven.")
    if coverage.get("all_repository_code_semantics_proven") is not False:
        raise AtlasGenerationError("Atlas must not claim complete repository semantic coverage.")

    architecture = atlas.get("architecture")
    inventory_by_path = {item["path"]: item for item in entries}
    entrypoint_blob_sha = baseline.get("entrypoint_blob_sha")
    if isinstance(architecture, Mapping):
        acrl = architecture.get("acrl_owner_integration")
        if acrl is not None:
            if not isinstance(acrl, Mapping):
                raise AtlasGenerationError("ACRL owner integration is malformed.")
            owners = acrl.get("owners")
            if not isinstance(owners, list) or acrl.get("owner_record_count") != len(owners):
                raise AtlasGenerationError("ACRL owner record count is inconsistent.")
            owner_paths: set[str] = set()
            owner_keys: set[str] = set()
            for owner in owners:
                if not isinstance(owner, Mapping):
                    raise AtlasGenerationError("ACRL owner evidence contains a non-object record.")
                owner_path = owner.get("owner_path")
                owner_key = owner.get("owner_key")
                if not isinstance(owner_path, str) or _safe_repo_path(owner_path) != owner_path:
                    raise AtlasGenerationError("ACRL owner path is unsafe.")
                if owner_path in owner_paths or owner_key in owner_keys:
                    raise AtlasGenerationError("Duplicate ACRL owner directory or owner key.")
                owner_paths.add(owner_path)
                owner_keys.add(owner_key)
                source_files = owner.get("source_files")
                if not isinstance(source_files, list) or owner.get("source_file_count") != len(source_files):
                    raise AtlasGenerationError("ACRL owner source-file count is inconsistent.")
                for source_file in source_files:
                    if (
                        not isinstance(source_file, Mapping)
                        or not isinstance(source_file.get("path"), str)
                        or not SHA_RE.fullmatch(str(source_file.get("blob_sha", "")))
                    ):
                        raise AtlasGenerationError("ACRL owner source file lacks exact Git blob identity.")
                    tracked = inventory_by_path.get(source_file["path"])
                    if (
                        tracked is None
                        or tracked.get("object_sha") != source_file["blob_sha"]
                        or not source_file["path"].startswith(owner_path + "/")
                    ):
                        raise AtlasGenerationError("ACRL owner source-file evidence does not match inventory.")
                contracts = owner.get("contracts")
                if not isinstance(contracts, list) or owner.get("contract_count") != len(contracts):
                    raise AtlasGenerationError("ACRL owner contract count is inconsistent.")
                for contract in contracts:
                    if (
                        not isinstance(contract, Mapping)
                        or not isinstance(contract.get("path"), str)
                        or not SHA_RE.fullmatch(str(contract.get("blob_sha", "")))
                    ):
                        raise AtlasGenerationError("ACRL contract evidence lacks exact Git blob identity.")
                    tracked = inventory_by_path.get(contract["path"])
                    if tracked is None or tracked.get("object_sha") != contract["blob_sha"]:
                        raise AtlasGenerationError("ACRL contract evidence does not match inventory.")
                registration = owner.get("entrypoint_document_registry", {})
                if isinstance(registration, Mapping):
                    provenance = registration.get("source_provenance")
                    if registration.get("status") == "REGISTERED_AND_PATH_MATCHES":
                        if (
                            not isinstance(provenance, Mapping)
                            or provenance.get("source_path") != ENTRYPOINT_RELATIVE_PATH
                            or provenance.get("source_blob_sha") != entrypoint_blob_sha
                        ):
                            raise AtlasGenerationError("ACRL document registration lacks exact EntryPoint provenance.")
                    target_path = registration.get("registered_path")
                    target_sha = registration.get("registered_target_blob_sha")
                    if target_sha is not None and (
                        target_path not in inventory_by_path
                        or inventory_by_path[target_path].get("object_sha") != target_sha
                    ):
                        raise AtlasGenerationError("ACRL registry target SHA does not match inventory.")
                route_state = owner.get("acrl_owner_routing", {})
                if isinstance(route_state, Mapping):
                    for route in route_state.get("routes", []):
                        if isinstance(route, Mapping) and route.get("provenance_status") == "VERIFIED":
                            provenance = route.get("source_provenance")
                            if (
                                not isinstance(provenance, Mapping)
                                or provenance.get("source_path") != ENTRYPOINT_RELATIVE_PATH
                                or provenance.get("source_blob_sha") != entrypoint_blob_sha
                            ):
                                raise AtlasGenerationError("ACRL route claims invalid EntryPoint provenance.")
            t14_directories = {
                owner.get("owner_directory")
                for owner in owners
                if isinstance(owner, Mapping) and owner.get("owner_code") == "T14"
            }
            if t14_directories != {
                "T14_Repository_Intelligence_Context",
                "T14_Full_Regression",
            }:
                raise AtlasGenerationError("T14 Context and T14 Full Regression must remain separate owners.")
            if (
                acrl.get("no_owner_or_registry_was_created") is not True
                or acrl.get("no_inferred_owner_key_for_unregistered_directory") is not True
            ):
                raise AtlasGenerationError("ACRL discovery must never create owners or guess owner keys.")

        t16 = architecture.get("t16_owner_integration")
        if t16 is not None:
            if not isinstance(t16, Mapping) or t16.get("owner") != "EXISTING_ACRL_T16":
                raise AtlasGenerationError("T16 integration does not use the existing T16 owner.")
            if (
                t16.get("second_repository_topology_scan_performed") is not False
                or t16.get("no_duplicate_t16_engine_created") is not True
                or t16.get("no_full_repository_dependency_or_symbol_scan_invoked") is not True
            ):
                raise AtlasGenerationError("T16 integration violates the existing single-owner boundary.")
            for component in t16.get("components", []):
                if not isinstance(component, Mapping) or not SHA_RE.fullmatch(str(component.get("blob_sha", ""))):
                    raise AtlasGenerationError("T16 component lacks exact tracked blob SHA.")
                tracked = inventory_by_path.get(component.get("path"))
                if tracked is None or tracked.get("object_sha") != component.get("blob_sha"):
                    raise AtlasGenerationError("T16 component SHA does not match exact inventory.")
            dependency = t16.get("dependency_graph", {})
            subgraph = dependency.get("acrl_owner_subgraph") if isinstance(dependency, Mapping) else None
            if not isinstance(subgraph, Mapping):
                raise AtlasGenerationError("T16 ACRL dependency subgraph is missing.")
            nodes, edges = subgraph.get("nodes"), subgraph.get("edges")
            if (
                not isinstance(nodes, list)
                or not isinstance(edges, list)
                or subgraph.get("node_count") != len(nodes)
                or subgraph.get("edge_count") != len(edges)
            ):
                raise AtlasGenerationError("T16 ACRL subgraph counts are inconsistent.")
            node_shas: dict[str, str] = {}
            for node in nodes:
                if (
                    not isinstance(node, Mapping)
                    or not isinstance(node.get("path"), str)
                    or not SHA_RE.fullmatch(str(node.get("blob_sha", "")))
                ):
                    raise AtlasGenerationError("T16 ACRL graph node lacks exact source SHA.")
                tracked = inventory_by_path.get(node["path"])
                if tracked is None or tracked.get("object_sha") != node["blob_sha"]:
                    raise AtlasGenerationError("T16 ACRL graph node does not match repository inventory.")
                node_shas[node["path"]] = node["blob_sha"]
            for edge in edges:
                if (
                    not isinstance(edge, Mapping)
                    or edge.get("source_path") not in node_shas
                    or edge.get("source_blob_sha") != node_shas.get(edge.get("source_path"))
                ):
                    raise AtlasGenerationError("T16 ACRL graph edge source provenance is inconsistent.")
                target_path = edge.get("target_path")
                target_sha = edge.get("target_blob_sha")
                if target_sha is not None and (
                    target_path not in inventory_by_path
                    or inventory_by_path[target_path].get("object_sha") != target_sha
                ):
                    raise AtlasGenerationError("T16 ACRL graph edge target SHA does not match inventory.")
            graph_payload = {"nodes": nodes, "edges": edges}
            expected_fingerprint = hashlib.sha256(json.dumps(
                graph_payload,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")).hexdigest()
            if (
                subgraph.get("fingerprint") != expected_fingerprint
                or subgraph.get("second_repository_topology_scan_performed") is not False
            ):
                raise AtlasGenerationError("T16 ACRL subgraph fingerprint or single-scan boundary is invalid.")

    integrity = atlas.get("integrity")
    if not isinstance(integrity, Mapping) or integrity.get("algorithm") != "sha256":
        raise AtlasGenerationError("Atlas integrity algorithm is invalid.")
    expected = _canonical_fingerprint(atlas)
    if integrity.get("sha256") != expected:
        raise AtlasGenerationError("Atlas integrity fingerprint does not match its content.")
def build_atlas(root: Path, *, require_t16: bool = True,
                require_live_tip: bool = False) -> dict[str, Any]:
    root = root.resolve()
    start_identity = _identity(root, SOURCE_BRANCH, require_live_tip)
    entries = _git_entries(root)
    if not entries:
        raise AtlasGenerationError("Git source tree is empty; refusing to publish an empty atlas.")
    known_paths = {item.path for item in entries}

    entrypoint_tree_entry = next(
        (item for item in entries if item.path == ENTRYPOINT_RELATIVE_PATH),
        None,
    )
    if entrypoint_tree_entry is None:
        raise AtlasGenerationError("Canonical AI_AGENT_ENTRYPOINT.py is missing from the tracked Git tree.")

    literals = _load_entrypoint_literals(
        root,
        source_blob_sha=entrypoint_tree_entry.object_sha,
    )
    t16_snapshot, t16_status = _load_t16(root, required=require_t16)
    imports, import_failures, attempted = _static_imports_from_one_t16_snapshot(root, t16_snapshot)
    acrl_integration = _acrl_owner_records(root, entries, literals)
    t16_owner_integration = _t16_owner_integration(
        root, entries, acrl_integration, imports, t16_snapshot
    )
    documentation_refs, skipped_docs = _documentation_references(root, entries, known_paths)
    inventory, indexes = _index_records(entries, t16_snapshot, literals)
    workflow_records = _workflow_jobs(root, entries)

    reverse_imports: dict[str, list[str]] = {}
    for edge in imports:
        target = edge.get("resolved_path")
        if target:
            reverse_imports.setdefault(target, []).append(edge["source_path"])
    test_to_source: list[dict[str, str]] = []
    for edge in imports:
        if _path_category(next((item for item in entries if item.path == edge["source_path"]), GitEntry(edge["source_path"], "100644", "blob", "0" * 40, None))) == "TEST" and edge.get("resolved_path"):
            test_to_source.append({"test_path": edge["source_path"], "source_path": edge["resolved_path"], "evidence": "T16_STATIC_LOCAL_IMPORT"})

    state_entry = next((item for item in inventory if item["path"] == STATE_RELATIVE_PATH), None)
    entrypoint_entry = next((item for item in inventory if item["path"] == ENTRYPOINT_RELATIVE_PATH), None)
    schema_entry = next((item for item in inventory if item["path"] == SCHEMA_RELATIVE_PATH), None)
    if state_entry is None:
        raise AtlasGenerationError("Canonical state.json is missing from the tracked Git tree.")
    if entrypoint_entry is None:
        raise AtlasGenerationError("Canonical AI_AGENT_ENTRYPOINT.py is missing from the tracked Git tree.")
    if schema_entry is None:
        raise AtlasGenerationError("The Atlas JSON Schema is missing from the tracked Git tree.")
    try:
        schema_payload = json.loads((root / SCHEMA_RELATIVE_PATH).read_text(encoding="utf-8"))
       except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AtlasGenerationError("The Atlas JSON Schema cannot be read as valid JSON.") from exc
    validate_schema_contract(schema_payload)

    tracked_count = len(entries)
    t16_classified = len(t16_snapshot.get("metadata", {})) if t16_snapshot else 0
    t16_modules = t16_snapshot.get("modules", []) if t16_snapshot else []
    parse_invalid = [item["path"] for item in t16_modules if not item["parse_valid"]]
    inventory_complete = len(inventory) == tracked_count and len({x["path"] for x in inventory}) == tracked_count
    if not inventory_complete:
        raise AtlasGenerationError("Git tracked inventory coverage failed exact-set integrity check.")

    registry_unresolved = literals.get("extraction", {}).get("unresolved", [])
    registry_parse_failures = [
        "ENTRYPOINT_REGISTRY:"
        + str(item.get("registry", "UNKNOWN"))
        + ":"
        + "/".join(item.get("key_path", []))
        + ":"
        + str(item.get("reason", "UNRESOLVED"))
        for item in registry_unresolved
    ]

    atlas: dict[str, Any] = {
        "atlas_schema_version": "1.0.0",
        "status": _atlas_status(
            t16_available=t16_snapshot is not None,
            parser_failures=[*import_failures, *registry_parse_failures],
            invalid_t16_modules=parse_invalid,
        ),
        "repository": REPOSITORY_FULL_NAME,
        "source_baseline": {
            **start_identity,
            "state_json_path": STATE_RELATIVE_PATH,
            "state_json_blob_sha": state_entry["object_sha"],
            "entrypoint_path": ENTRYPOINT_RELATIVE_PATH,
            "entrypoint_blob_sha": entrypoint_entry["object_sha"],
            "reference_branch": REFERENCE_BRANCH,
            "reference_path": ATLAS_RELATIVE_PATH,
            "source_commit_time_is_not_generation_time": True,
        },
        "authority_model": {
            "execution_state": {"path": STATE_RELATIVE_PATH, "authority": "SOLE_CANONICAL_EXECUTION_STATE", "atlas_role": "PATH_AND_BLOB_IDENTITY_ONLY"},
            "code_and_history": {"branch": SOURCE_BRANCH, "authority": "CANONICAL_GIT_HISTORY"},
            "agent_policy": {"path": ENTRYPOINT_RELATIVE_PATH, "authority": "STABLE_AGENT_OPERATING_POLICY"},
            "technical_reference": {"branch": REFERENCE_BRANCH, "path": ATLAS_RELATIVE_PATH, "authority": "DERIVED_NON_AUTHORITATIVE_TECHNICAL_MAP"},
            "task_authorization": "EXISTING_CONTROL_CENTER_AND_ACRL_BOUNDARIES_ONLY",
            "acrl_boundary": "CONTINUITY_AND_RECOVERY_ONLY_NOT_PRODUCTION_SECURITY_RUNTIME",
            "chat_history": "NON_AUTHORITATIVE_CONTEXT_ONLY",
        },
        "coverage": {
            "tracked_entry_count": tracked_count,
            "inventory_entry_count": len(inventory),
            "inventory_complete": inventory_complete,
            "t16_classified_entry_count": t16_classified,
            "t16_coverage_is_not_used_as_git_inventory_coverage": True,
            "static_import_edges": len(imports),
            "documentation_reference_edges": len(documentation_refs),
            "workflow_files": len(workflow_records),
            "test_files": len(indexes["tests"]),
            "acrl_required_owner_record_count": acrl_integration["owner_record_count"],
            "acrl_owner_integration_status": acrl_integration["status"],
            "acrl_unresolved_owner_finding_count": len(acrl_integration["unresolved"]),
            "acrl_unregistered_directory_count": len(acrl_integration["unsupported_owner_directories"]),
            "t16_component_count": len(t16_owner_integration["components"]),
            "t16_missing_component_count": len(t16_owner_integration["missing_components"]),
            "t16_acrl_dependency_node_count": t16_owner_integration["dependency_graph"]["acrl_owner_subgraph"]["node_count"],
            "t16_acrl_dependency_edge_count": t16_owner_integration["dependency_graph"]["acrl_owner_subgraph"]["edge_count"],
            "semantic_coverage": "PARTIAL_BY_DESIGN",
            "runtime_relationships_proven": False,
            "all_repository_code_semantics_proven": False,
        },
        "inventory": {
            "source": "git ls-tree -r -z --full-tree HEAD",
            "entries": inventory,
            "indexes": indexes,
        },
        "architecture": {
            "document_registry_owners": _entrypoint_owner_records(literals),
            "acrl_owner_integration": acrl_integration,
            "t16_owner_integration": t16_owner_integration,
            "workstream_routing": literals.get("workstream_routing", {}),
            "acrl_owner_routing": literals.get("acrl_owner_routing", {}),
            "registry_extraction": literals.get("extraction", {}),
            "ci_workflows": workflow_records,
            "api_and_contracts": indexes["api_and_contracts"],
            "database_and_persistence": indexes["database_and_persistence"],
            "events_and_workflows": indexes["events_and_workflows"],
            "dependency_manifests": indexes["dependency_manifests"],
        },
        "relationships": {
            "static_imports": imports,
            "reverse_static_imports": [
                {"target_path": path, "imported_by": sorted(set(sources), key=str.casefold)}
                for path, sources in sorted(reverse_imports.items(), key=lambda pair: pair[0].casefold())
            ],
            "documentation_references": documentation_refs,
            "test_to_source_links": test_to_source,
            "test_link_confidence": "STATIC_LINKS_ONLY; ABSENCE_OF_A_LINK_IS_NOT_PROOF_OF_NO_COVERAGE",
        },
        "provenance": {
            "generator_version": GENERATOR_VERSION,
            "generator_path": GENERATOR_RELATIVE_PATH,
            "generator_blob_sha": next((item["object_sha"] for item in inventory if item["path"] == GENERATOR_RELATIVE_PATH), None),
            "schema_path": SCHEMA_RELATIVE_PATH,
            "schema_blob_sha": schema_entry["object_sha"],
            "t16": t16_status,
            "t16_excluded_paths": t16_snapshot.get("excluded_paths", []) if t16_snapshot else [],
            "parser_attempts": attempted,
            "source_parse_failures": import_failures,
            "t16_invalid_python_module_paths": sorted(parse_invalid, key=str.casefold),
            "entrypoint_registry_extraction": {
                "source_path": literals.get("extraction", {}).get("source_path"),
                "source_blob_sha": literals.get("extraction", {}).get("source_blob_sha"),
                "status": literals.get("extraction", {}).get("status"),
                "unresolved_count": len(registry_unresolved),
            },
            "documentation_files_skipped": skipped_docs,
            "no_repository_source_is_copied_into_atlas": True,
            "secrets_and_secret_values_are_not_copied": True,
        },
        "known_limitations": [
            "The inventory is complete for Git-tracked leaf entries at source_tree_sha; untracked runner files are intentionally excluded.",
            "T16 exclusions affect semantic enrichment only; they do not remove Git-tracked entries from inventory.",
            "Static import evidence is not a runtime call graph, dynamic plugin graph, or proof of reachable execution.",
            "Python imports are recorded symbolically; package-relative resolution is not asserted unless an exact local path was separately resolved.",
            "Workflow job names are indentation-based static hints; expressions, reusable-workflow expansion, matrices, and runtime job execution are not inferred.",
            "Database, API, event, and dependency indexes are path-based discovery indexes, not validated semantic contracts or proof of production wiring.",
            "Test-to-source links are only emitted when a local static import resolves; absence does not prove missing tests.",
            "Owner labels are emitted only from the existing EntryPoint registry, explicit ACRL folder boundaries, or explicit backend/.github paths; other ownership remains unresolved.",
            "ACRL owner records are reconciled from exact tracked owner-directory descendants; Git does not store directory objects.",
            "T14 Repository Intelligence Context and T14 Full Regression remain distinct owner directories.",
            "Missing EntryPoint registration or ACRL routing is explicit and is never silently created.",
            "T16 dependency relationships reuse the existing single discovery snapshot and static import records.",
            "T16 symbol intelligence uses only the existing per-file AST extractor; the full repository symbol snapshot is not invoked.",
            "Only contracts matching the complete T16 MicroModuleContract field shape enter that graph; incompatible ACRL contracts remain explicit unsupported records.",
            "ACRL owner registration accepts exact owner-directory or tracked descendant paths; T07 file-level registration is reconciled to its containing owner directory.",
            "Verified ACRL document and routing bindings retain EntryPoint source path, blob SHA and line provenance.",
            "Unregistered ACRL Txx directories remain unmapped; no owner key is guessed from a directory name.",
            "The ACRL dependency subgraph filters the existing T16 static-import records and does not trigger a second repository topology scan.",
            "Every imported T16 component is verified against its exact tracked Git blob SHA before use.",
            "EntryPoint static AST extraction uses bounded source-byte, AST-node and nesting-depth budgets.",

            "Unsupported or unresolved EntryPoint registry expressions are never executed; they are omitted only at the affected key and retained in architecture.registry_extraction with exact source provenance.",
            "state.json values and current task position are not duplicated; fetch live state.json separately for every task decision.",
            "External services, runtime environment variables, secrets, cloud resources, production topology, and dynamically loaded code are not inspected.",
        ],
    }
    atlas["integrity"] = {"algorithm": "sha256", "sha256": _canonical_fingerprint(atlas)}
    validate_atlas(atlas)

    end_identity = _identity(root, SOURCE_BRANCH, require_live_tip)
    if end_identity != start_identity:
        raise AtlasGenerationError("Source branch identity changed during atlas generation; refusing publication.")
    return atlas


def write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-branch", default=SOURCE_BRANCH)
    parser.add_argument("--require-live-tip", action="store_true")
    parser.add_argument("--allow-t16-unavailable", action="store_true")
    args = parser.parse_args(argv)
    if args.expected_branch != SOURCE_BRANCH:
        raise SystemExit(f"Refusing unexpected branch argument: {args.expected_branch}")
    atlas = build_atlas(
        args.repo_root,
        require_t16=not args.allow_t16_unavailable,
        require_live_tip=args.require_live_tip,
    )
    write_json_atomic(args.output, atlas)
    print(json.dumps({
        "status": atlas["status"],
        "source_commit_sha": atlas["source_baseline"]["source_commit_sha"],
        "source_tree_sha": atlas["source_baseline"]["source_tree_sha"],
        "tracked_entry_count": atlas["coverage"]["tracked_entry_count"],
        "inventory_complete": atlas["coverage"]["inventory_complete"],
        "static_import_edges": atlas["coverage"]["static_import_edges"],
        "integrity_sha256": atlas["integrity"]["sha256"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())     
    
            
                
