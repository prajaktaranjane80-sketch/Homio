
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
WORKFLOWS = ROOT / ".github" / "workflows"
ACTIONS = ROOT / ".github" / "actions" / "homio-backend-ci"
FINANCIAL = (
    ROOT
    / "REOS_CONTROL_CENTER/AUTONOMY_ENGINE/core/commission_financial"
)


def read(path: Path) -> str:
    assert path.is_file(), (
        f"Required CI module is missing: {path.relative_to(ROOT)}"
    )
    return path.read_text(encoding="utf-8")


def test_orchestrator_calls_verification_and_existing_transitions():
    main = read(WORKFLOWS / "backend-ci.yml")

    assert (
        "uses: ./.github/workflows/reusable-backend-verification.yml"
        in main
    )

    for task in ("t06", "t07", "t08", "t09"):
        assert (
            f"uses: ./.github/workflows/reusable-core008-{task}-transition.yml"
            in main
        )
        assert (
            f"[CONTROL-CENTER-COMPLETE-CORE-008-{task.upper()}]"
            in main
        )

    assert "needs: verification" in main
    assert (
        "uses: ./.github/workflows/"
        "reusable-core008-acceptance-validation.yml"
    ) in main
    assert "[CONTROL-CENTER-VALIDATE-CORE-008-ACCEPTANCE]" in main
    assert "control_center_acceptance_validation:" in main

    assert (
        "uses: ./.github/workflows/reusable-ai001-t01-transition.yml"
        in main
    )
    assert "control_center_transition_ai001_t01:" in main
    assert "[CONTROL-CENTER-COMPLETE-AI-001-T01]" in main
    assert "control_center_approve_ai001:" in main
    assert "[CONTROL-CENTER-APPROVE-AI-001]" in main
    assert "uses: ./.github/workflows/reusable-ai001-t10-approval.yml" in main


def test_all_reusable_workflows_are_in_push_and_pr_filters():
    main = read(WORKFLOWS / "backend-ci.yml")

    for path in (
        '".github/workflows/backend-ci.yml"',
        '".github/workflows/reusable-backend-verification.yml"',
        '".github/workflows/reusable-ai001-t01-transition.yml"',
        '".github/workflows/reusable-ai001-t10-approval.yml"',
        '".github/workflows/reusable-core008-t06-transition.yml"',
        '".github/workflows/reusable-core008-t07-transition.yml"',
        '".github/workflows/reusable-core008-t08-transition.yml"',
        '".github/workflows/reusable-core008-t09-transition.yml"',
        '".github/workflows/reusable-core008-acceptance-validation.yml"',
        '".github/actions/homio-backend-ci/**"',
    ):
        assert main.count(path) == 2, (
            f"Missing push/PR trigger path: {path}"
        )


def test_atlas_t01_owner_instruction_file_triggers_guarded_completion():
    main = read(WORKFLOWS / "backend-ci.yml")
    push_trigger = main.split("\n  pull_request:", 1)[0]

    assert (
        '"REOS_CONTROL_CENTER/final sync work"' in push_trigger
    ), "T01 owner instructions must trigger Backend/ACRL CI on push."

    transition = main.split(
        "  control_center_complete_atlas_t01:",
        1,
    )[1]

    for required in (
        "Guarded Control Center completion (ATLAS-001-T01)",
        "github.event_name == 'push'",
        "github.ref == 'refs/heads/reos-development'",
        "github.actor == 'prajaktaranjane80-sketch'",
        "'[CONTROL-CENTER-COMPLETE-ATLAS-001-T01]'",
        "needs: verification",
        "python REOS_CONTROL_CENTER/context/project_reference_atlas_t01_completion.py",
    ):
        assert required in transition, (
            f"T01 guarded completion wiring is missing: {required}"
        )


def test_reusable_workflows_are_declared_with_workflow_call():
    for filename in (
        "reusable-backend-verification.yml",
        "reusable-ai001-t01-transition.yml",
        "reusable-ai001-t10-approval.yml",
        "reusable-core008-t06-transition.yml",
        "reusable-core008-t07-transition.yml",
        "reusable-core008-t08-transition.yml",
        "reusable-core008-t09-transition.yml",
        "reusable-core008-acceptance-validation.yml",
    ):
        assert "workflow_call:" in read(WORKFLOWS / filename)


def test_verification_workflow_invokes_owned_verification_action():
    content = read(WORKFLOWS / "reusable-backend-verification.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/verification"
    ) in content


def test_verification_action_references_existing_scripts():
    action = read(ACTIONS / "verification" / "action.yml")

    scripts = (
        "wiring_tests.sh",
        "compile_and_contracts.sh",
        "acrl_runtime_resume.sh",
        "acrl_security_git_evidence.sh",
        "financial_context_tenant.sh",
        "acrl_full_suite.sh",
    )

    for script in scripts:
        assert script in action
        assert (
            ACTIONS / "verification" / "scripts" / script
        ).is_file()


def test_ai001_t01_reusable_and_composite_actions_are_connected():
    content = read(WORKFLOWS / "reusable-ai001-t01-transition.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/transitions/ai001-t01"
    ) in content

    action = read(ACTIONS / "transitions/ai001-t01" / "action.yml")
    assert "guarded_transition.py" in action

    script = ACTIONS / (
        "transitions/ai001-t01/scripts/guarded_transition.py"
    )
    assert script.is_file()

    body = read(script)
    assert '"AI-001-T01"' in body
    assert '"complete-subtask"' in body
    assert "APPROVAL: AUTHORIZE AI-001-T01 COMPLETION" in body
    assert "AI-001-AC01" in body
    assert "AI-001-AC06" in body
    assert "AI-001-T01 TRANSITION AND CANONICAL READBACK: PASS" in body
    assert "STATE.write_text" not in body
    assert "--force" not in body


def test_ai001_t01_transition_requires_exact_owner_commit_prefix():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(WORKFLOWS / "reusable-ai001-t01-transition.yml")

    expected_guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-COMPLETE-AI-001-T01]') }}"
    )

    assert expected_guard in main
    assert expected_guard in reusable


def test_t06_reusable_and_composite_actions_are_connected():
    content = read(WORKFLOWS / "reusable-core008-t06-transition.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/transitions/core008-t06"
    ) in content

    action = read(ACTIONS / "transitions/core008-t06" / "action.yml")

    for script in (
        "preflight.py",
        "run_regressions.sh",
        "complete_and_evidence.py",
        "publish_and_readback.sh",
    ):
        assert script in action
        assert (
            ACTIONS / "transitions/core008-t06" / "scripts" / script
        ).is_file()


def test_t07_reusable_and_composite_actions_are_connected():
    content = read(WORKFLOWS / "reusable-core008-t07-transition.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/transitions/core008-t07"
    ) in content

    action = read(ACTIONS / "transitions/core008-t07" / "action.yml")
    assert "guarded_transition.py" in action
    assert (
        ACTIONS / "transitions/core008-t07/scripts/guarded_transition.py"
    ).is_file()


def test_t08_reusable_and_composite_actions_are_connected():
    content = read(WORKFLOWS / "reusable-core008-t08-transition.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/transitions/core008-t08"
    ) in content

    action = read(ACTIONS / "transitions/core008-t08" / "action.yml")
    assert "guarded_transition.py" in action
    assert (
        ACTIONS / "transitions/core008-t08/scripts/guarded_transition.py"
    ).is_file()


def test_t09_reusable_and_composite_actions_are_connected():
    content = read(WORKFLOWS / "reusable-core008-t09-transition.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/transitions/core008-t09"
    ) in content

    action = read(ACTIONS / "transitions/core008-t09" / "action.yml")
    assert "guarded_transition.py" in action
    assert (
        ACTIONS / "transitions/core008-t09/scripts/guarded_transition.py"
    ).is_file()


def test_acceptance_validation_reusable_and_composite_actions_are_connected():
    workflow = read(
        WORKFLOWS / "reusable-core008-acceptance-validation.yml"
    )
    assert (
        "uses: ./.github/actions/homio-backend-ci/"
        "transitions/core008-acceptance-validation"
    ) in workflow

    action = read(
        ACTIONS / "transitions/core008-acceptance-validation/action.yml"
    )
    assert "guarded_validation.py" in action

    script = ACTIONS / (
        "transitions/core008-acceptance-validation/scripts/"
        "guarded_validation.py"
    )
    assert script.is_file()


def test_shared_transition_contract_remains_canonical():
    shared = read(ACTIONS / "shared" / "transition_contract.py")
    assert "require_core008_criteria_baseline" in shared

    t06_preflight = read(
        ACTIONS / "transitions/core008-t06/scripts/preflight.py"
    )
    t06_complete = read(
        ACTIONS / "transitions/core008-t06/scripts/complete_and_evidence.py"
    )
    t07_script = read(
        ACTIONS / "transitions/core008-t07/scripts/guarded_transition.py"
    )
    t08_script = read(
        ACTIONS / "transitions/core008-t08/scripts/guarded_transition.py"
    )
    t09_script = read(
        ACTIONS / "transitions/core008-t09/scripts/guarded_transition.py"
    )
    acceptance_script = read(
        ACTIONS / "transitions/core008-acceptance-validation/scripts/"
        "guarded_validation.py"
    )

    assert "from transition_contract import" in t06_preflight
    assert "from transition_contract import" in t06_complete

    for script in (t07_script, t08_script, t09_script):
        assert "require_core008_criteria_baseline" in script

    assert "require_core008_criteria_baseline" in acceptance_script
    assert "validate-gate" in acceptance_script


def test_t06_completion_uses_controller_not_manual_state_edit():
    complete = read(
        ACTIONS / "transitions/core008-t06/scripts/complete_and_evidence.py"
    )

    assert '"complete-subtask"' in complete
    assert '"CORE-008-T06"' in complete
    assert "STATE_PATH.write_text" not in complete


def test_t06_publisher_has_allowlist_and_readback_guards():
    publish = read(
        ACTIONS / "transitions/core008-t06/scripts/publish_and_readback.sh"
    )

    assert "EXPECTED_TRACKED" in publish
    assert "git push origin HEAD:refs/heads/reos-development" in publish
    assert "--force" not in publish
    assert "CANONICAL READBACK PASS" in publish


def test_t07_completion_uses_controller_and_preserves_pending_criteria():
    script = read(
        ACTIONS / "transitions/core008-t07/scripts/guarded_transition.py"
    )

    assert '"complete-subtask"' in script
    assert '"CORE-008-T07"' in script
    assert "require_core008_criteria_baseline" in script
    assert "T07 TRANSITION AND CANONICAL READBACK: PASS" in script
    assert "STATE.write_text" not in script
    assert "--force" not in script


def test_t08_precision_concurrency_suite_reuses_existing_test_files():
    script = read(
        ACTIONS / "transitions/core008-t08/scripts/guarded_transition.py"
    )

    for name in (
        "test_core008_t01_financial_domain.py",
        "test_core008_t01_financial_ledger_boundary.py",
        "test_core008_t03_allocation_participants.py",
        "test_core008_t04_optimistic_concurrency.py",
        "test_core008_t04_reconciliation_replay.py",
        "test_core008_t13_concurrency_security_reos.py",
        "test_core008_t13_financial_regression.py",
    ):
        assert name in script
        assert (FINANCIAL / name).is_file()


def test_t08_completion_uses_controller_and_preserves_pending_criteria():
    script = read(
        ACTIONS / "transitions/core008-t08/scripts/guarded_transition.py"
    )

    assert '"complete-subtask"' in script
    assert '"CORE-008-T08"' in script
    assert "require_core008_criteria_baseline" in script
    assert "T08 TRANSITION AND CANONICAL READBACK: PASS" in script
    assert "STATE.write_text" not in script
    assert "STATE_PATH.write_text" not in script
    assert "--force" not in script

    for criterion in (
        "CORE-008-AC01",
        "CORE-008-AC04",
        "CORE-008-AC05",
        "CORE-008-AC06",
    ):
        assert criterion in script


def test_t08_transition_requires_exact_control_center_commit_prefix():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(WORKFLOWS / "reusable-core008-t08-transition.yml")

    expected_guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-COMPLETE-CORE-008-T08]') }}"
    )

    assert expected_guard in main
    assert expected_guard in reusable


def test_t09_completion_uses_controller_and_preserves_pending_criteria():
    script = read(
        ACTIONS / "transitions/core008-t09/scripts/guarded_transition.py"
    )

    assert '"complete-subtask"' in script
    assert '"CORE-008-T09"' in script
    assert 'os.environ["GITHUB_ACTOR"] != "prajaktaranjane80-sketch"' in script
    assert 'os.environ["GITHUB_REF"] != "refs/heads/reos-development"' in script
    assert 'os.environ["EXPECTED_SHA"] != os.environ["VERIFIED_CODE_SHA"]' in script
    assert "require_core008_criteria_baseline" in script
    assert "T09 TRANSITION AND CANONICAL READBACK: PASS" in script
    assert "STATE.write_text" not in script
    assert "STATE_PATH.write_text" not in script
    assert "--force" not in script

    for criterion in (
        "CORE-008-AC01",
        "CORE-008-AC04",
        "CORE-008-AC05",
        "CORE-008-AC06",
    ):
        assert criterion in script


def test_t09_transition_requires_exact_control_center_commit_prefix():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(WORKFLOWS / "reusable-core008-t09-transition.yml")

    expected_guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-COMPLETE-CORE-008-T09]') }}"
    )

    assert expected_guard in main
    assert expected_guard in reusable


def test_acceptance_validation_uses_individual_evidence_and_never_approves():
    script = read(
        ACTIONS
        / "transitions/core008-acceptance-validation/scripts/"
        "guarded_validation.py"
    )

    for criterion in (
        "CORE-008-AC01",
        "CORE-008-AC04",
        "CORE-008-AC05",
        "CORE-008-AC06",
    ):
        assert criterion in script

    assert '"verify-criterion"' in script
    assert '"validate-gate"' in script
    assert "require_core008_criteria_baseline" in script
    assert "CORE-008 ACCEPTANCE VALIDATION AND CANONICAL READBACK: PASS" in script
    assert "STATE.write_text" not in script
    assert "STATE_PATH.write_text" not in script
    assert '"approve-gate"' not in script
    assert '"verify-all"' not in script
    assert "--force" not in script


def test_acceptance_validation_requires_exact_owner_commit_prefix():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(
        WORKFLOWS / "reusable-core008-acceptance-validation.yml"
    )

    expected_guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-VALIDATE-CORE-008-ACCEPTANCE]') }}"
    )

    assert expected_guard in main
    assert expected_guard in reusable


def test_t10_approval_route_is_wired_and_scoped_to_push_and_pr():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(WORKFLOWS / "reusable-core008-t10-approval.yml")

    assert (
        "uses: ./.github/workflows/reusable-core008-t10-approval.yml"
        in main
    )
    assert "control_center_approve_core008:" in main
    assert "[CONTROL-CENTER-APPROVE-CORE-008]" in main
    assert (
        '".github/workflows/reusable-core008-t10-approval.yml"'
        in main
    )
    assert (
        main.count(
            '".github/workflows/reusable-core008-t10-approval.yml"'
        )
        == 2
    )
    assert "workflow_call:" in reusable
    assert "needs: verification" in main


def test_t10_approval_reusable_and_composite_actions_are_connected():
    workflow = read(WORKFLOWS / "reusable-core008-t10-approval.yml")
    assert (
        "uses: ./.github/actions/homio-backend-ci/"
        "transitions/core008-t10-approval"
    ) in workflow

    action = read(
        ACTIONS / "transitions/core008-t10-approval/action.yml"
    )
    assert "guarded_approval.py" in action

    script = ACTIONS / (
        "transitions/core008-t10-approval/scripts/guarded_approval.py"
    )
    assert script.is_file()


def test_t10_approval_uses_controller_and_canonical_readback_guards():
    script = read(
        ACTIONS / "transitions/core008-t10-approval/scripts/"
        "guarded_approval.py"
    )

    assert '"approve-gate"' in script
    assert '"CORE-008"' in script
    assert '"AI-001"' in script
    assert "READY_FOR_APPROVAL" in script
    assert "VALIDATED" in script
    assert "VERIFIED" in script
    assert "GITHUB_ACTOR" in script
    assert "EXPECTED_SHA" in script
    assert "git push origin HEAD:refs/heads/reos-development" in script
    assert "CORE-008 T10 APPROVAL AND CANONICAL READBACK: PASS" in script
    assert "STATE.write_text" not in script
    assert "STATE_PATH.write_text" not in script
    assert "--force" not in script


def test_t10_approval_requires_the_exact_owner_commit_prefix():
    main = read(WORKFLOWS / "backend-ci.yml")
    reusable = read(WORKFLOWS / "reusable-core008-t10-approval.yml")

    expected_guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-APPROVE-CORE-008]') }}"
    )

    assert expected_guard in main
    assert expected_guard in reusable


def test_ai001_t10_guarded_approval_and_freeze_wiring():
    import ast

    main = read(WORKFLOWS / "backend-ci.yml")
    reusable_path = WORKFLOWS / "reusable-ai001-t10-approval.yml"
    action_path = ACTIONS / "transitions/ai001-t10-approval/action.yml"
    script_path = ACTIONS / "transitions/ai001-t10-approval/scripts/guarded_approval.py"
    request_path = ROOT / "REOS_CONTROL_CENTER/evidence/AI-001/T10-freeze-approval-request.md"

    reusable = read(reusable_path)
    action = read(action_path)
    script = read(script_path)
    request = read(request_path)

    try:
        ast.parse(script, filename=str(script_path))
    except SyntaxError as exc:
        raise AssertionError(
            f"AI-001 T10 guarded approval Python is invalid: {exc}"
        ) from exc

    guard = (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/reos-development' && "
        "startsWith(github.event.head_commit.message, "
        "'[CONTROL-CENTER-APPROVE-AI-001]') }}"
    )
    assert guard in main
    assert guard in reusable
    assert "control_center_approve_ai001:" in main
    assert "needs: verification" in main
    assert "workflow_call:" in reusable
    assert (
        "uses: ./.github/actions/homio-backend-ci/"
        "transitions/ai001-t10-approval"
    ) in reusable
    assert "guarded_approval.py" in action

    for binding in (
        "EXPECTED_SHA: " + "${{ github.sha }}",
        "VERIFIED_CODE_SHA: " + "${{ github.sha }}",
        "ACTIONS_RUN_ID: " + "${{ github.run_id }}",
        "ACTIONS_SERVER_URL: " + "${{ github.server_url }}",
        "ACTIONS_REPOSITORY: " + "${{ github.repository }}",
    ):
        assert binding in reusable

    for safeguard in (
        "AI-001-T10",
        "READY_FOR_APPROVAL",
        "VALIDATED",
        "verify-state",
        "approve-gate",
        "AI-001-AC01",
        "AI-001-AC06",
        "APP-001-T01",
        "CANONICAL_BRANCH_HEAD",
        "AI-001-T10 APPROVAL AND CANONICAL READBACK: PASS",
    ):
        assert safeguard in script

    assert "STATE.write_text" not in script
    assert "STATE_PATH.write_text" not in script
    assert "--force" not in script
    assert (
        "APPROVAL: AUTHORIZE AI-001-T10 FINAL APPROVAL AND FREEZE"
        in request
    )
    assert "SCOPE: AI-001-T10 only" in request
