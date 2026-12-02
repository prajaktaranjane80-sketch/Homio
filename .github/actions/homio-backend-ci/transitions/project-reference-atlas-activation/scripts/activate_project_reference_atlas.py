from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[6]
CONTROL = ROOT / "REOS_CONTROL_CENTER"
STATE_PATH = CONTROL / "data" / "state.json"
PACKET_PATH = CONTROL / "packets" / "NEW_CHAT_PACKET.txt"
HANDOFF_PATH = CONTROL / "REOS_NEXT_CHAT.txt"
REQUEST_PATH = (
    CONTROL / "approval" /
    "PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md"
)

BASELINE_HEAD = "18d12f4dcdcdee614ffa8efcb0292d3c527ec6b8"
BASELINE_STATE_BLOB_SHA = "df35b7a4888e17110d8e04dad76d3e278053ce41"
MASTER_PLAN_BLOB_SHA = "f059db3295263e3bc7828e797f0cfbfe77fc8bf8"
WORK_PLAN_BLOB_SHA = "4c5e83f3817d7f34d1d6625e7763214e042b6b44"

OWNER = "prajaktaranjane80-sketch"
REPOSITORY = "prajaktaranjane80-sketch/Homio"
BRANCH = "reos-development"
BRANCH_REF = f"refs/heads/{BRANCH}"
OWNER_ID = "320960487"
REPOSITORY_ID = "1346051793"
OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_SUBJECT = (
    f"repo:{OWNER}@{OWNER_ID}/Homio@{REPOSITORY_ID}:ref:{BRANCH_REF}"
)
OIDC_AUDIENCE = "homio-control-center-project-reference-atlas-activation"
OIDC_JWKS_URL = (
    "https://token.actions.githubusercontent.com/.well-known/jwks"
)
APPROVAL_PREFIX = (
    "[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]"
)
ATLAS_GENERATED_PATH = (
    "REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json"
)

EXPECTED_SOURCE_PATHS = {
    "REOS_CONTROL_CENTER/context/project_reference_atlas_transition.py",
    "REOS_CONTROL_CENTER/context/test_project_reference_atlas_transition.py",
    "REOS_CONTROL_CENTER/context/phase_projection.py",
    "REOS_CONTROL_CENTER/context/test_phase_projection.py",
    ".github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/action.yml",
    ".github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/scripts/activate_project_reference_atlas.py",
    ".github/workflows/project-reference-atlas-activation.yml",
    "REOS_CONTROL_CENTER/approval/PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md",
}

ACTIVATION_EVIDENCE_PATH = (
    "REOS_CONTROL_CENTER/evidence/PROJECT-REFERENCE-ATLAS/"
    "atlas-workstream-activation-ci-evidence.md"
)

# The existing ACRL package is imported from the canonical Control Center.
for import_root in (ROOT, CONTROL):
    value = str(import_root)
    if value in sys.path:
        sys.path.remove(value)
    sys.path.insert(0, value)

os.chdir(ROOT)
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

from REOS_CONTROL_CENTER import reos_control_center as controller  # noqa: E402
from REOS_CONTROL_CENTER.context.github_actions_identity import (  # noqa: E402
    validate_github_actions_identity_claims,
)
from REOS_CONTROL_CENTER.context.phase_projection import (  # noqa: E402
    is_phase_coherent,
)
from REOS_CONTROL_CENTER.context.project_reference_atlas_transition import (  # noqa: E402
    ATLAS_CHANGE_REQUEST_ID,
    ATLAS_GATE_ID,
    activate_project_reference_atlas_state,
)
from AUTONOMY_ENGINE.continuity.acrl.T15_AI_Operator_Autonomy.operator_autonomy import (  # noqa: E402
    OperatorAutonomyEngine,
    OperatorRequest,
)
from AUTONOMY_ENGINE.continuity.acrl.T15_AI_Operator_Autonomy.operator_policy import (  # noqa: E402
    OperatorActionType,
    OperatorRisk,
)
from AUTONOMY_ENGINE.continuity.acrl.T15_AI_Operator_Autonomy.operator_validation import (  # noqa: E402
    OperatorContext,
)
from AUTONOMY_ENGINE.continuity.acrl.T17_Change_Impact_Dependency_Analysis.change_impact_analysis import (  # noqa: E402
    ChangeImpactAnalyzer,
)
from AUTONOMY_ENGINE.continuity.acrl.T18_Safe_Execution_Authorization_Guard.authorization_identity import (  # noqa: E402
    approval_scope_fingerprint,
)
from AUTONOMY_ENGINE.continuity.acrl.T18_Safe_Execution_Authorization_Guard.authorization_models import (  # noqa: E402
    AuthorizationRequest,
    HumanApproval,
)
from AUTONOMY_ENGINE.continuity.acrl.T18_Safe_Execution_Authorization_Guard.authorization_policy import (  # noqa: E402
    SafeAuthorizationPolicy,
)
from AUTONOMY_ENGINE.continuity.acrl.T18_Safe_Execution_Authorization_Guard.execution_authorization import (  # noqa: E402
    ExecutionAuthorizationGuard,
)
from AUTONOMY_ENGINE.security.authentication.oidc_config import (  # noqa: E402
    OIDCSettings,
)
from AUTONOMY_ENGINE.security.authentication.oidc_verifier import (  # noqa: E402
    AuthenticatedIdentityPrincipal,
    OIDCVerifier,
)
from AUTONOMY_ENGINE.continuity.acrl.T16_Repository_Intelligence_File_Discovery.project_reference_atlas.intelligence.integrity_validation import (  # noqa: E402
    atlas_fingerprint,
)


def fail(message: str) -> None:
    raise SystemExit(
        f"PROJECT REFERENCE ATLAS ACTIVATION BLOCKED: {message}"
    )


def run(
    command: list[str],
    *,
    capture: bool = True,
    check: bool = True,
) -> str:
    result = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        check=False,
    )
    output = result.stdout or "" if capture else ""
    if output:
        print(
            output,
            end="" if output.endswith("\n") else "\n",
        )
    if check and result.returncode != 0:
        fail(
            f"command failed ({result.returncode}): "
            f"{' '.join(command)}"
        )
    return output.strip()


def blob_sha(path: str, ref: str) -> str:
    return run(["git", "rev-parse", f"{ref}:{path}"])


def verify_owner_push(trigger_sha: str) -> dict:
    required = (
        "GITHUB_ACTOR",
        "GITHUB_EVENT_NAME",
        "GITHUB_EVENT_PATH",
        "GITHUB_REF",
        "GITHUB_REPOSITORY",
        "GITHUB_SHA",
        "ACTIONS_RUN_ID",
        "ACTIONS_RUN_ATTEMPT",
        "ACTIONS_SERVER_URL",
    )
    missing = [
        name for name in required
        if not os.environ.get(name)
    ]
    if missing:
        fail(
            f"required GitHub Actions environment is missing: {missing}"
        )

    if os.environ["GITHUB_ACTOR"] != OWNER:
        fail("only the pinned repository owner can activate ATLAS-001")
    if os.environ["GITHUB_EVENT_NAME"] != "push":
        fail("activation is permitted only from an owner push event")
    if os.environ["GITHUB_REF"] != BRANCH_REF:
        fail("activation is restricted to reos-development")
    if os.environ["GITHUB_REPOSITORY"] != REPOSITORY:
        fail("unexpected GitHub repository identity")
    if os.environ["GITHUB_SHA"] != trigger_sha:
        fail("trigger SHA differs from GITHUB_SHA")
    if not re.fullmatch(r"[0-9a-f]{40}", trigger_sha):
        fail("trigger SHA is invalid")

    event_path = Path(os.environ["GITHUB_EVENT_PATH"])
    try:
        event = json.loads(
            event_path.read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        fail(f"GitHub push event payload cannot be read: {exc}")

    if (
        event.get("ref") != BRANCH_REF
        or event.get("after") != trigger_sha
    ):
        fail(
            "push event ref/SHA does not match the exact triggering commit"
        )
    if event.get("repository", {}).get("full_name") != REPOSITORY:
        fail("push event belongs to another repository")
    if event.get("sender", {}).get("login") != OWNER:
        fail("push event sender is not the repository owner")

    head_commit = event.get("head_commit")
    if not isinstance(head_commit, dict):
        fail("push event has no head commit")

    message = head_commit.get("message", "")
    if (
        not isinstance(message, str)
        or not message.startswith(APPROVAL_PREFIX)
    ):
        fail(
            "owner commit is missing the required Atlas activation prefix"
        )
    return event
