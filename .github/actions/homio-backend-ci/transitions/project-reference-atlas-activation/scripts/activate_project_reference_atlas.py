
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


def verify_request_file() -> None:
    if not REQUEST_PATH.is_file():
        fail("the explicit Atlas activation request file is missing")
    text = REQUEST_PATH.read_text(encoding="utf-8")
    required = (
        "ATLAS-001",
        BASELINE_HEAD,
        BASELINE_STATE_BLOB_SHA,
        MASTER_PLAN_BLOB_SHA,
        WORK_PLAN_BLOB_SHA,
        "BACKEND-001-B4",
        "B4 acceptance criteria remain unchanged",
    )
    for marker in required:
        if marker not in text:
            fail(f"activation request is missing required marker: {marker}")


def wait_for_atlas_publisher(trigger_sha: str) -> None:
    """Require the same-push canonical Atlas publisher before state mutation."""
    api_token = os.environ.get("GITHUB_TOKEN", "")
    if not api_token:
        fail(
            "GITHUB_TOKEN is unavailable for required Atlas publisher "
            "dependency verification"
        )

    endpoint = (
        "https://api.github.com/repos/"
        f"{REPOSITORY}/actions/workflows/homio-project-reference-atlas.yml/runs"
        "?branch=reos-development&per_page=50"
    )
    deadline = time.monotonic() + 45 * 60
    matching_run: dict[str, object] | None = None

    while time.monotonic() < deadline:
        request = Request(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            fail(
                "could not verify the required HOMIO Project Reference "
                "Atlas publisher run"
            )

        runs = payload.get("workflow_runs", [])
        matches = [
            item for item in runs
            if isinstance(item, dict)
            and item.get("head_sha") == trigger_sha
            and item.get("event") == "push"
            and item.get("head_branch") == BRANCH
            and item.get("head_repository", {}).get("full_name") == REPOSITORY
        ]
        if matches:
            matching_run = max(
                matches,
                key=lambda item: (
                    int(item.get("run_number", 0)),
                    int(item.get("run_attempt", 0)),
                ),
            )
            if matching_run.get("status") == "completed":
                if matching_run.get("conclusion") != "success":
                    fail(
                        "same-commit Atlas generator/publisher did not succeed: "
                        f"run={matching_run.get('html_url')} "
                        f"conclusion={matching_run.get('conclusion')}"
                    )
                print(
                    "REQUIRED_ATLAS_PUBLISHER=PASS "
                    f"run={matching_run.get('html_url')}"
                )
                return

        time.sleep(10)

    run_url = matching_run.get("html_url") if matching_run else "not found"
    fail(
        "required same-commit Atlas publisher did not complete successfully: "
        f"{run_url}"
    )


def verify_baseline_and_source_scope(
    trigger_sha: str,
) -> tuple[str, list[str], dict[str, str]]:
    run(["git", "fetch", "--no-tags", "origin", BRANCH_REF], capture=False)
    source_head = run(["git", "rev-parse", "FETCH_HEAD"])

    if not re.fullmatch(r"[0-9a-f]{40}", source_head):
        fail("live canonical branch HEAD is invalid")

    baseline_to_trigger = subprocess.run(
        ["git", "merge-base", "--is-ancestor", BASELINE_HEAD, trigger_sha],
        cwd=ROOT,
        check=False,
    )
    if baseline_to_trigger.returncode != 0:
        fail(
            "the owner-approved activation commit is not descended "
            "from the pinned source baseline"
        )

    ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", BASELINE_HEAD, source_head],
        cwd=ROOT,
        check=False,
    )
    if ancestry.returncode != 0:
        fail(
            "the recorded source baseline is not an ancestor "
            "of the live branch"
        )

    trigger_ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", trigger_sha, source_head],
        cwd=ROOT,
        check=False,
    )
    if trigger_ancestry.returncode != 0:
        fail(
            "live branch does not contain the owner-approved triggering commit"
        )

    post_trigger = set(
        run(
            ["git", "diff", "--name-only", trigger_sha, source_head]
        ).splitlines()
    )
    if post_trigger - {ATLAS_GENERATED_PATH}:
        fail(
            "unexpected source changes appeared after the owner approval commit: "
            f"{sorted(post_trigger - {ATLAS_GENERATED_PATH})}"
        )

    expected_blobs = {
        "REOS_CONTROL_CENTER/data/state.json": BASELINE_STATE_BLOB_SHA,
        "REOS_CONTROL_CENTER/architecture/PROJECT_REFERENCE_ATLAS_IMPLEMENTATION_PLAN.md": MASTER_PLAN_BLOB_SHA,
        "REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan": WORK_PLAN_BLOB_SHA,
    }
    for path, expected in expected_blobs.items():
        baseline_actual = blob_sha(path, BASELINE_HEAD)
        live_actual = blob_sha(path, source_head)
        if baseline_actual != expected or live_actual != expected:
            fail(
                f"authoritative baseline changed for {path}; "
                f"expected {expected}, baseline {baseline_actual}, "
                f"live {live_actual}"
            )

    changed = set(
        run(
            ["git", "diff", "--name-only", BASELINE_HEAD, source_head]
        ).splitlines()
    )
    changed.discard(ATLAS_GENERATED_PATH)
    if changed != EXPECTED_SOURCE_PATHS:
        fail(
            "Atlas activation source allowlist mismatch; "
            f"missing={sorted(EXPECTED_SOURCE_PATHS - changed)}; "
            f"unexpected={sorted(changed - EXPECTED_SOURCE_PATHS)}"
        )

    tree_sha = run(["git", "rev-parse", f"{source_head}^{{tree}}"])
    state_sha = blob_sha(
        "REOS_CONTROL_CENTER/data/state.json",
        source_head,
    )
    if state_sha != BASELINE_STATE_BLOB_SHA:
        fail("canonical task state changed before the guarded activation")

    return source_head, sorted(changed), {
        "repository_head": BASELINE_HEAD,
        "source_head": source_head,
        "source_tree_sha": tree_sha,
        "state_blob_sha": state_sha,
        "master_plan_blob_sha": MASTER_PLAN_BLOB_SHA,
        "work_plan_blob_sha": WORK_PLAN_BLOB_SHA,
    }


def request_github_oidc_token() -> str:
    request_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", "")
    request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
    if not request_url or not request_token:
        fail(
            "GitHub OIDC token endpoint unavailable; "
            "id-token: write is required"
        )

    parts = urlsplit(request_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["audience"] = OIDC_AUDIENCE
    url = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(query),
            parts.fragment,
        )
    )
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {request_token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        fail("GitHub OIDC identity token request failed")

    token = payload.get("value")
    if not isinstance(token, str) or not token:
        fail("GitHub OIDC endpoint returned no identity token")
    return token


class GitHubIdentityPrincipalVerifier:
    """Adapts the existing OIDC identity-token owner to T18's principal port."""

    def __init__(self, trigger_sha: str) -> None:
        self.trigger_sha = trigger_sha
        self.verifier = OIDCVerifier(
            OIDCSettings(
                issuer=OIDC_ISSUER,
                audience=OIDC_AUDIENCE,
                jwks_url=OIDC_JWKS_URL,
            )
        )
        self.claims: dict[str, object] = {}

    def verify_access_token(
        self,
        token: str,
    ) -> AuthenticatedIdentityPrincipal:
        # T18's existing principal port is retained. GitHub OIDC is an
        # identity JWT, so use its strict identity-token profile.
        claims = self.verifier.verify_identity_token(token)
        validate_github_actions_identity_claims(
            claims,
            expected_sha=self.trigger_sha,
        )
        if claims.get("event_name") != "push":
            fail("verified GitHub OIDC event_name is not push")

        raw_audience = claims.get("aud")
        audiences = (
            (raw_audience,)
            if isinstance(raw_audience, str)
            else tuple(raw_audience or ())
        )
        if OIDC_AUDIENCE not in audiences:
            fail(
                "verified GitHub OIDC audience does not match "
                "Atlas activation"
            )

        self.claims = claims
        return AuthenticatedIdentityPrincipal(
            issuer=str(claims["iss"]),
            subject=str(claims["sub"]),
            audiences=tuple(str(item) for item in audiences),
        )


def build_authorization_reports(
    *,
    trigger_sha: str,
    source_head: str,
    changed_paths: list[str],
    state: dict,
    event: dict,
) -> tuple[dict, dict, dict, dict]:
    token = request_github_oidc_token()
    principal_verifier = GitHubIdentityPrincipalVerifier(trigger_sha)
    principal = principal_verifier.verify_access_token(token)
    claims = principal_verifier.claims

    operator_request = OperatorRequest(
        context=OperatorContext(
            gate="BACKEND-001",
            subtask="BACKEND-001-B4",
            task=(
                "Owner-approved insertion of the Project Reference Atlas "
                "workstream before resuming the existing PostgreSQL B4 task."
            ),
            state_available=True,
            state_valid=True,
            architecture_stable=True,
            authority_valid=True,
            integrity_valid=True,
            evidence_available=True,
            metadata={
                "baseline_head": BASELINE_HEAD,
                "source_head": source_head,
                "state_blob_sha": BASELINE_STATE_BLOB_SHA,
                "master_plan_blob_sha": MASTER_PLAN_BLOB_SHA,
                "work_plan_blob_sha": WORK_PLAN_BLOB_SHA,
                "trigger_commit": trigger_sha,
                "repository_id": REPOSITORY_ID,
                "owner_id": OWNER_ID,
            },
        ),
        requested_action=OperatorActionType.PROPOSE_CHANGE,
        objective=(
            "Activate ATLAS-001 from the approved Master Plan v2.4 "
            "and Work Plan v2.4.1, preserve all B4 acceptance criteria, "
            "and resume B4 after Atlas freeze."
        ),
        evidence=(
            f"baseline_head={BASELINE_HEAD}",
            f"source_head={source_head}",
            f"state_blob_sha={BASELINE_STATE_BLOB_SHA}",
            f"master_plan_blob_sha={MASTER_PLAN_BLOB_SHA}",
            f"work_plan_blob_sha={WORK_PLAN_BLOB_SHA}",
            f"trigger_commit={trigger_sha}",
            f"owner_id={OWNER_ID}",
            f"repository_id={REPOSITORY_ID}",
            f"oidc_subject={OIDC_SUBJECT}",
        ),
        metadata={
            "gate": ATLAS_GATE_ID,
            "preserved_gate": "BACKEND-001",
            "preserved_subtask": "BACKEND-001-B4",
        },
    )

    operator_report = OperatorAutonomyEngine.operate(operator_request)
    if operator_report.decision.value != "PROPOSE":
        fail(
            f"T15 did not produce PROPOSE: "
            f"{operator_report.decision.value}"
        )

    analyzer = ChangeImpactAnalyzer(ROOT)
    impact_report = analyzer.analyze(changed_paths)
    analyzer.validate_report(impact_report)

    if (
        not impact_report.ready_for_handoff
        or impact_report.protected_paths
        or impact_report.unknown_paths
    ):
        fail(
            "T17 impact analysis is not clear for guarded handoff; "
            f"decision={impact_report.decision.value}, "
            f"protected={list(impact_report.protected_paths)}, "
            f"unknown={list(impact_report.unknown_paths)}"
        )

    nonce = (
        f"{os.environ['ACTIONS_RUN_ID']}:"
        f"{os.environ['ACTIONS_RUN_ATTEMPT']}:"
        f"{trigger_sha}"
    )
    base_request = AuthorizationRequest(
        operator_report=operator_report,
        impact_report=impact_report,
        approval=None,
        nonce=nonce,
    )

    approval = HumanApproval(
        approval_id=f"GH-OWNER-PUSH:{trigger_sha}",
        authority="GITHUB_REPOSITORY_OWNER",
        approved=True,
        scope_fingerprint=approval_scope_fingerprint(base_request),
        evidence=(
            f"GitHub repository owner: {OWNER}",
            f"Owner ID: {OWNER_ID}",
            f"Repository: {REPOSITORY}",
            f"Repository ID: {REPOSITORY_ID}",
            f"Branch: {BRANCH}",
            f"Owner-approved source commit: {trigger_sha}",
            f"Required commit prefix: {APPROVAL_PREFIX}",
            f"GitHub OIDC subject: {OIDC_SUBJECT}",
            f"Actions run ID: {os.environ['ACTIONS_RUN_ID']}",
        ),
        principal_issuer=principal.issuer,
        principal_subject=principal.subject,
        authentication_token=token,
    )

    authorization_request = AuthorizationRequest(
        operator_report=operator_report,
        impact_report=impact_report,
        approval=approval,
        nonce=nonce,
    )
    policy = SafeAuthorizationPolicy(
        maximum_risk=OperatorRisk.MEDIUM,
        trusted_approver_principals=((OIDC_ISSUER, OIDC_SUBJECT),),
    )
    authorization = ExecutionAuthorizationGuard(
        policy,
        principal_verifier=principal_verifier,
    ).authorize(authorization_request)

    if (
        authorization.decision.value != "AUTHORIZE"
        or authorization.execution_authorized is not True
        or authorization.state_mutated is not False
        or authorization.requires_external_executor is not True
    ):
        fail(
            "T18 blocked Atlas activation: "
            f"{authorization.decision.value}/{authorization.reason.value}"
        )

    approval_record = {
        "actor": claims["actor"],
        "actor_id": str(claims["actor_id"]),
        "owner_id": OWNER_ID,
        "repository_id": REPOSITORY_ID,
        "source_commit": trigger_sha,
        "oidc_issuer": principal.issuer,
        "oidc_subject": principal.subject,
        "actions_run_id": os.environ["ACTIONS_RUN_ID"],
    }
    baseline = {
        "repository_head": BASELINE_HEAD,
        "state_blob_sha": BASELINE_STATE_BLOB_SHA,
        "master_plan_blob_sha": MASTER_PLAN_BLOB_SHA,
        "work_plan_blob_sha": WORK_PLAN_BLOB_SHA,
        "validated_source_head": source_head,
    }
    return (
        operator_report.to_dict(),
        impact_report.to_dict(),
        authorization.to_dict(),
        {
            "approval_record": approval_record,
            "source_baseline": baseline,
        },
    )

def preserve_line_endings(path: Path) -> None:
    relative = path.relative_to(ROOT).as_posix()
    original = subprocess.check_output(
        ["git", "show", f"HEAD:{relative}"],
        cwd=ROOT,
    )
    if (
        original.count(b"\n") > 0
        and original.count(b"\n") == original.count(b"\r\n")
    ):
        path.write_bytes(
            path.read_bytes().replace(b"\n", b"\r\n")
        )


def verify_transition_state(
    state: dict,
    expected_b4_criteria: list[str],
) -> None:
    execution = state.get("execution", {})
    if execution.get("current_gate") != ATLAS_GATE_ID:
        fail("Control Center did not select ATLAS-001")
    if execution.get("current_subtask") != f"{ATLAS_GATE_ID}-T01":
        fail("Control Center did not select ATLAS-001-T01")
    if execution.get("status") != "CONTROL_CENTER_DRIVEN":
        fail("Atlas execution status is not CONTROL_CENTER_DRIVEN")
    if not is_phase_coherent(state):
        fail("Atlas gate and canonical phase projection are incoherent")

    backend = state.get("gate_plans", {}).get("BACKEND-001", {})
    if backend.get("status") != "FUTURE":
        fail("BACKEND-001 was not safely paused as FUTURE")

    b4 = [
        item
        for item in backend.get("subtasks", [])
        if item.get("id") == "BACKEND-001-B4"
    ]
    if len(b4) != 1 or b4[0].get("status") != "PENDING":
        fail("B4 was not preserved as the next pending backend subtask")
    if b4[0].get("acceptance_criteria") != expected_b4_criteria:
        fail("B4 acceptance criteria changed during Atlas activation")

    if not any(
        item.get("id") == ATLAS_CHANGE_REQUEST_ID
        and item.get("status") == "APPROVED"
        for item in state.get("change_requests", [])
    ):
        fail("approved Atlas change request is missing")

    sequence = state.get("execution_plan", {}).get(
        "authoritative_sequence",
        [],
    )
    gates = [
        item.get("gate")
        for item in sequence
        if isinstance(item, dict)
    ]
    if len(gates) != len(sequence) or len(gates) != len(set(gates)):
        fail("authoritative sequence is malformed or contains duplicate gates")
    if (
        ATLAS_GATE_ID not in gates
        or "AI-001" not in gates
        or "BACKEND-001" not in gates
    ):
        fail(
            "required Atlas, AI or backend gate is missing "
            "from the authoritative sequence"
        )
    if gates.index(ATLAS_GATE_ID) != gates.index("AI-001") + 1:
        fail("ATLAS-001 is not immediately after AI-001")
    if gates.index("BACKEND-001") != gates.index(ATLAS_GATE_ID) + 1:
        fail("BACKEND-001 is not immediately after ATLAS-001")

    if state.get("integrity", {}).get("sha256") != controller.calculate_hash(state):
        fail("post-transition canonical state integrity check failed")


def write_activation_evidence(
    *,
    trigger_sha: str,
    source_head: str,
    source_baseline: dict,
    operator_report: dict,
    impact_report: dict,
    authorization: dict,
    approval_record: dict,
    state_blob_sha: str,
) -> None:
    path = ROOT / ACTIVATION_EVIDENCE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    run_id = os.environ["ACTIONS_RUN_ID"]
    run_url = (
        f"{os.environ['ACTIONS_SERVER_URL']}/"
        f"{REPOSITORY}/actions/runs/{run_id}"
    )
    lines = [
        "# Project Reference Atlas — Guarded Workstream Activation Evidence",
        "",
        f"- Repository: `{REPOSITORY}`",
        f"- Branch: `{BRANCH}`",
        f"- Owner actor: `{approval_record['actor']}` / `{approval_record['actor_id']}`",
        f"- Owner-approved trigger commit: `{trigger_sha}`",
        f"- Live source head analyzed: `{source_head}`",
        f"- GitHub Actions run: [{run_id}]({run_url})",
        f"- Baseline commit: `{source_baseline['repository_head']}`",
        f"- State blob baseline: `{source_baseline['state_blob_sha']}`",
        f"- Master Plan blob: `{source_baseline['master_plan_blob_sha']}`",
        f"- Operational Work Plan blob: `{source_baseline['work_plan_blob_sha']}`",
        f"- Post-transition state blob: `{state_blob_sha}`",
        "",
        "## Existing owner authorization chain",
        f"- T15 decision: `{operator_report['decision']}`",
        f"- T15 request fingerprint: `{operator_report['request_fingerprint']}`",
        f"- T17 decision: `{impact_report['decision']}`",
        f"- T17 fingerprint: `{impact_report['fingerprint']}`",
        f"- T17 changed source paths: `{len(impact_report['changed_paths'])}`",
        f"- T17 unknown paths: `{len(impact_report['unknown_paths'])}`",
        f"- T17 protected paths: `{len(impact_report['protected_paths'])}`",
        f"- T18 decision: `{authorization['decision']}`",
        f"- T18 authorization fingerprint: `{authorization['authorization_fingerprint']}`",
        f"- OIDC subject: `{approval_record['oidc_subject']}`",
        "- OIDC identity token persisted: `false`",
        "",
        "## Control Center transition",
        "- ATLAS-001: `CURRENT`",
        "- ATLAS-001-T01: `CURRENT`",
        "- BACKEND-001: `FUTURE` until Atlas gate approval",
        "- BACKEND-001-B4: `PENDING` and resumable after Atlas",
        "- B4's eight acceptance criteria: preserved unchanged",
        "- This evidence does not claim Atlas implementation or Atlas completion.",
        "",
    ]
    path.write_text(
        "\n".join(lines),
        encoding="utf-8",
        newline="\n",
    )


def dispatch_atlas_refresh(
    committed_sha: str,
    state_blob_sha: str,
) -> datetime:
    """Trigger the existing Atlas publisher through its existing dispatch event."""
    api_token = os.environ.get("GITHUB_TOKEN", "")
    if not api_token:
        fail(
            "GITHUB_TOKEN is unavailable to dispatch "
            "the existing Atlas publisher"
        )

    # Allow for small runner/API clock skew while still requiring a fresh run.
    requested_at = datetime.now(timezone.utc) - timedelta(seconds=90)
    body = json.dumps(
        {
            "event_type": "homio_reference_atlas_refresh",
            "client_payload": {
                "source_commit": committed_sha,
                "state_blob_sha": state_blob_sha,
                "reason": "guarded_project_reference_atlas_activation",
            },
        }
    ).encode("utf-8")

    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/dispatches",
        data=body,
        headers={
            "Authorization": f"Bearer {api_token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            if response.status not in (200, 201, 204):
                fail(
                    "Atlas publisher repository_dispatch returned "
                    f"HTTP {response.status}"
                )
    except Exception as exc:
        fail(
            "could not dispatch the existing Atlas publisher: "
            f"{type(exc).__name__}"
        )

    print("ATLAS_REFRESH_DISPATCH=REQUESTED")
    return requested_at


def wait_for_dispatched_atlas_publisher(
    requested_at: datetime,
) -> None:
    """Require the repository_dispatch refresh to finish successfully."""
    api_token = os.environ.get("GITHUB_TOKEN", "")
    endpoint = (
        "https://api.github.com/repos/"
        f"{REPOSITORY}/actions/workflows/homio-project-reference-atlas.yml/runs"
        "?event=repository_dispatch&per_page=50"
    )
    deadline = time.monotonic() + 45 * 60
    matched: dict[str, object] | None = None

    while time.monotonic() < deadline:
        request = Request(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            method="GET",
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception:
            fail(
                "could not verify the dispatched canonical "
                "Atlas publisher run"
            )

        runs = payload.get("workflow_runs", [])
        candidates = []
        for item in runs:
            if (
                not isinstance(item, dict)
                or item.get("event") != "repository_dispatch"
            ):
                continue
            if (
                item.get("head_repository", {}).get("full_name")
                != REPOSITORY
            ):
                continue

            created_text = item.get("created_at")
            try:
                created_at = datetime.fromisoformat(
                    str(created_text).replace("Z", "+00:00")
                )
            except ValueError:
                continue

            if created_at >= requested_at:
                candidates.append(item)

        if candidates:
            matched = max(
                candidates,
                key=lambda item: int(item.get("run_number", 0)),
            )
            if matched.get("status") == "completed":
                if matched.get("conclusion") != "success":
                    fail(
                        "dispatched canonical Atlas publisher did not succeed: "
                        f"run={matched.get('html_url')} "
                        f"conclusion={matched.get('conclusion')}"
                    )
                print(
                    "DISPATCHED_ATLAS_PUBLISHER=PASS "
                    f"run={matched.get('html_url')}"
                )
                return

        time.sleep(10)

    run_url = matched.get("html_url") if matched else "not found"
    fail(
        "dispatched canonical Atlas publisher did not complete successfully: "
        f"{run_url}"
    )


def verify_published_readback(
    *,
    committed_sha: str,
    state_blob_sha: str,
    expected_b4_criteria: list[str],
    readback_paths: set[str],
) -> None:
    """Refresh through the existing publisher and verify canonical remote bytes."""
    dispatch_time = dispatch_atlas_refresh(
        committed_sha,
        state_blob_sha,
    )
    wait_for_dispatched_atlas_publisher(dispatch_time)

    run(
        ["git", "fetch", "--no-tags", "origin", BRANCH_REF],
        capture=False,
    )
    published_head = run(["git", "rev-parse", "FETCH_HEAD"])
    if not re.fullmatch(r"[0-9a-f]{40}", published_head):
        fail("published canonical branch HEAD is invalid")

    descendant = subprocess.run(
        [
            "git",
            "merge-base",
            "--is-ancestor",
            committed_sha,
            published_head,
        ],
        cwd=ROOT,
        check=False,
    )
    if descendant.returncode != 0:
        fail(
            "published branch does not contain the guarded activation commit"
        )

    post_activation_paths = set(
        run(
            [
                "git",
                "diff",
                "--name-only",
                committed_sha,
                published_head,
            ]
        ).splitlines()
    )
    if post_activation_paths - {ATLAS_GENERATED_PATH}:
        fail(
            "unexpected repository source changes appeared after guarded "
            f"activation: {sorted(post_activation_paths - {ATLAS_GENERATED_PATH})}"
        )

    for relative_path in sorted(readback_paths):
        local_path = ROOT / relative_path
        try:
            remote_bytes = subprocess.check_output(
                ["git", "show", f"{published_head}:{relative_path}"],
                cwd=ROOT,
            )
        except subprocess.CalledProcessError:
            fail(
                f"canonical GitHub readback is missing {relative_path}"
            )

        if remote_bytes != local_path.read_bytes():
            fail(
                f"canonical GitHub byte-for-byte readback mismatch: "
                f"{relative_path}"
            )

    remote_state_raw = subprocess.check_output(
        [
            "git",
            "show",
            f"{published_head}:REOS_CONTROL_CENTER/data/state.json",
        ],
        cwd=ROOT,
    )
    try:
        remote_state = json.loads(remote_state_raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        fail(f"canonical state readback is invalid JSON: {exc}")

    verify_transition_state(remote_state, expected_b4_criteria)

    remote_state_sha = run(
        [
            "git",
            "rev-parse",
            f"{published_head}:REOS_CONTROL_CENTER/data/state.json",
        ]
    )
    if remote_state_sha != state_blob_sha:
        fail(
            "canonical state blob SHA differs from "
            "the guarded transition readback"
        )

    atlas_raw = subprocess.check_output(
        ["git", "show", f"{published_head}:{ATLAS_GENERATED_PATH}"],
        cwd=ROOT,
    )
    try:
        atlas = json.loads(atlas_raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        fail(f"published canonical Atlas is invalid JSON: {exc}")

    baseline = atlas.get("source_baseline", {})
    if baseline.get("source_commit_sha") != committed_sha:
        fail(
            "published Atlas is not generated from "
            "the exact guarded activation commit"
        )
    if baseline.get("state_json_blob_sha") != remote_state_sha:
        fail(
            "published Atlas state provenance does not match "
            "canonical state readback"
        )
    if baseline.get("publication_branch") != BRANCH:
        fail("published Atlas publication branch is not canonical")
    if atlas.get("status") not in {"CURRENT", "PARTIAL"}:
        fail(
            f"published canonical Atlas status is blocked or invalid: "
            f"{atlas.get('status')!r}"
        )
    if atlas_fingerprint(atlas) != atlas.get("integrity", {}).get("sha256"):
        fail(
            "published Atlas integrity fingerprint does not "
            "match canonical readback"
        )

    atlas_blob_sha = run(
        ["git", "rev-parse", f"{published_head}:{ATLAS_GENERATED_PATH}"]
    )
    print(f"ATLAS_STATE_TRIGGERED_REFRESH=PASS head={published_head}")
    print(f"ATLAS_CANONICAL_READBACK=PASS blob={atlas_blob_sha}")
    print(f"ATLAS_SOURCE_COMMIT={committed_sha}")

def main() -> None:
    trigger_sha = os.environ.get("GITHUB_SHA", "")
    if not re.fullmatch(r"[0-9a-f]{40}", trigger_sha):
        fail("GITHUB_SHA is missing or invalid")

    event = verify_owner_push(trigger_sha)
    verify_request_file()
    wait_for_atlas_publisher(trigger_sha)

    source_head, changed_paths, source_baseline = (
        verify_baseline_and_source_scope(trigger_sha)
    )

    if run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"]
    ):
        fail("checkout is not clean before guarded transition")

    # Work on the exact live canonical tip. Any later movement after the
    # owner trigger is restricted to the generated Atlas JSON path.
    run(
        ["git", "checkout", "--detach", source_head],
        capture=False,
    )

    baseline_state_raw = run(
        [
            "git",
            "show",
            f"{BASELINE_HEAD}:REOS_CONTROL_CENTER/data/state.json",
        ]
    )
    baseline_state = json.loads(baseline_state_raw)

    baseline_b4 = [
        item
        for item in baseline_state["gate_plans"]["BACKEND-001"]["subtasks"]
        if item.get("id") == "BACKEND-001-B4"
    ]
    if len(baseline_b4) != 1:
        fail("recorded baseline does not contain exactly one B4 task")

    expected_b4_criteria = baseline_b4[0].get("acceptance_criteria")
    if (
        not isinstance(expected_b4_criteria, list)
        or len(expected_b4_criteria) != 8
    ):
        fail(
            "recorded baseline does not contain the eight "
            "approved B4 acceptance criteria"
        )

    state = controller.load_state()

    (
        operator_report,
        impact_report,
        authorization,
        evidence_bundle,
    ) = build_authorization_reports(
        trigger_sha=trigger_sha,
        source_head=source_head,
        changed_paths=changed_paths,
        state=state,
        event=event,
    )

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    approval_record = evidence_bundle["approval_record"]
    source_baseline.update(evidence_bundle["source_baseline"])

    candidate = activate_project_reference_atlas_state(
        state,
        timestamp=timestamp,
        source_baseline=source_baseline,
        activation_source_commit=trigger_sha,
        approval_record=approval_record,
        t15_report=operator_report,
        t17_report=impact_report,
        authorization=authorization,
    )

    # The existing Control Center remains the one and only state writer.
    controller.build_handoff_packet(candidate)
    controller.save_state(candidate)

    for path in (STATE_PATH, PACKET_PATH, HANDOFF_PATH):
        preserve_line_endings(path)

    verified_state = controller.load_state()
    verify_transition_state(verified_state, expected_b4_criteria)

    state_blob_sha = run(
        ["git", "hash-object", str(STATE_PATH)]
    )

    write_activation_evidence(
        trigger_sha=trigger_sha,
        source_head=source_head,
        source_baseline=source_baseline,
        operator_report=operator_report,
        impact_report=impact_report,
        authorization=authorization,
        approval_record=approval_record,
        state_blob_sha=state_blob_sha,
    )

    untracked = set(
        run(
            ["git", "ls-files", "--others", "--exclude-standard"]
        ).splitlines()
    )
    snapshot_files = {
        path for path in untracked
        if re.fullmatch(
            r"REOS_CONTROL_CENTER/snapshots/"
            r"state_\d{8}_\d{6}_\d{6}\.json",
            path,
        )
    }
    if (
        len(snapshot_files) != 1
        or untracked != snapshot_files | {ACTIVATION_EVIDENCE_PATH}
    ):
        fail(
            "unexpected untracked files after guarded state transition: "
            f"{sorted(untracked)}"
        )

    expected_tracked = {
        "REOS_CONTROL_CENTER/data/state.json",
        "REOS_CONTROL_CENTER/packets/NEW_CHAT_PACKET.txt",
        "REOS_CONTROL_CENTER/REOS_NEXT_CHAT.txt",
    }
    actual_tracked = set(
        run(["git", "diff", "--name-only"]).splitlines()
    )
    if actual_tracked != expected_tracked:
        fail(
            "unexpected tracked Control Center modifications: "
            f"{sorted(actual_tracked)}"
        )

    staged = sorted(
        expected_tracked
        | snapshot_files
        | {ACTIVATION_EVIDENCE_PATH}
    )
    run(["git", "add", "--", *staged])
    run(
        [
            "git",
            "-c",
            "core.whitespace=cr-at-eol",
            "diff",
            "--cached",
            "--check",
        ]
    )

    actual_staged = set(
        run(["git", "diff", "--cached", "--name-only"]).splitlines()
    )
    if actual_staged != set(staged):
        fail(
            f"staged-path allowlist mismatch: {sorted(actual_staged)}"
        )

    live_before_push_output = run(
        ["git", "ls-remote", "origin", BRANCH_REF]
    )
    live_before_push_parts = live_before_push_output.split()
    if len(live_before_push_parts) != 2:
        fail(
            "could not read the canonical branch tip immediately "
            "before activation push"
        )

    live_before_push = live_before_push_parts[0]
    if live_before_push != source_head:
        fail(
            "canonical branch moved during activation; "
            "no state commit was pushed"
        )

    run(
        [
            "git",
            "-c",
            "user.name=github-actions[bot]",
            "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit",
            "-m",
            (
                "chore(control-center): activate ATLAS-001 "
                "through guarded owner approval"
            ),
        ],
        capture=False,
    )
    run(
        ["git", "push", "origin", f"HEAD:{BRANCH_REF}"],
        capture=False,
    )

    committed_sha = run(["git", "rev-parse", "HEAD"])
    readback_paths = set(staged)

    verify_published_readback(
        committed_sha=committed_sha,
        state_blob_sha=state_blob_sha,
        expected_b4_criteria=expected_b4_criteria,
        readback_paths=readback_paths,
    )

    print("ATLAS_GUARDED_ACTIVATION=COMMITTED_AND_READ_BACK")
    print(f"ATLAS_GATE={ATLAS_GATE_ID}")
    print(f"ATLAS_FIRST_SUBTASK={ATLAS_GATE_ID}-T01")
    print("BACKEND_B4=PAUSED_PENDING_ATLAS_RESUMPTION")


if __name__ == "__main__":
    main()


