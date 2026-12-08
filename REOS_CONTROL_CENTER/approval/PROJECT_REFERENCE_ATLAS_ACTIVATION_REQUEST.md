# Guarded activation request — Project Reference Atlas

Request ID: `CR-PROJECT-REFERENCE-ATLAS`
Target gate: `ATLAS-001`
Repository: `prajaktaranjane80-sketch/Homio`
Branch: `reos-development`

## Owner-approved scope

Activate the existing Project Reference Atlas completion workstream from the approved Master Plan v2.4 and operational Work Plan v2.4.1. Execute its ten existing work packages in their documented order. Reuse the current T16/T17/T19/T23 and continuity owners.

Do not create a second scanner, evidence registry, research cache, continuity database, task manager, orchestration layer, project-reference file or branch.

## Exact pre-implementation baseline

- Baseline commit: `18d12f4dcdcdee614ffa8efcb0292d3c527ec6b8`
- Baseline state.json blob: `df35b7a4888e17110d8e04dad76d3e278053ce41`
- Master Plan v2.4 blob: `f059db3295263e3bc7828e797f0cfbfe77fc8bf8`
- Operational Work Plan v2.4.1 blob: `4c5e83f3817d7f34d1d6625e7763214e042b6b44`

These exact source identities are guard inputs, not permanent truths. If any one differs on the live branch, activation must stop and the request must be reconciled before retrying.

## Latest pre-activation evidence — 2026-12-08

### Canonical branch identity

- Latest branch HEAD: `032e86f78fe51e77925eb4558a278b626fa43421`
- HEAD purpose: generated Atlas publication refresh.
- Publisher output changed only:
  `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`

### Atlas publisher run #114

- Run ID: `47994642928`
- Source commit: `07e8f9060104382e7a17904a965af17032ae862b`
- Workflow conclusion: SUCCESS
- Main publisher job: SUCCESS
- Complete modular Atlas test command: executed successfully
- Deterministic Atlas generation: PASS
- Schema validation: PASS
- Integrity validation: PASS
- Canonical GitHub publication and independent readback: PASS

Generated Atlas status: `PARTIAL`

Published artifact SHA-256:
`d8881731cb0985fcb07bbbc3fab5e4678b616b8f2557c7e16ee85df670f168c9`

Internal integrity fingerprint:
`ed45b74efe67fc36c2a23314259ff8eb74c19fa35f044682fc23269a2f216a3e`

Verified inventory:
- Git-tracked files: 2,423
- T16 classified entries: 2,424
- Existing owners reconciled: 18/18
- Architecture requirements matched: 10/19
- Unresolved architecture/document references: 1,043
- Dependency unresolved imports: 2,481
- Dependency symbol errors: 47

Remaining semantic statuses include UNKNOWN or PARTIAL for contract relationships, T19 selection, T17 integration, T23 evidence, research reuse, continuity, delivery verification, and quality behavior.

The publisher's separate pull-request-only validation job was skipped because this was a push event. It is not recorded as a pass. The main publisher job ran the complete modular test command.

### EntryPoint candidate status

- Existing saved EntryPoint blob: `f21a5d993fb2692838c77acc442f7059b9861958`
- Complete generated candidate size: 107,293 bytes
- Candidate SHA-256:
  `d3c4277d9aeb552f43b1ed4753808492598c85bbccace683923def09c58ba5dc`
- Candidate status: `PENDING_OWNER_GITHUB_WEB_EDITOR_SAVE`
- Candidate write by workflow: false

The current saved EntryPoint does not yet contain the managed Atlas integration or the required PROACTIVE_ENGINEERING_QUALITY_CONTRACT. Do not claim the candidate is saved or accepted.

### Guarded activation validation run #2

- Run ID: `47994643020`
- Source commit: `07e8f9060104382e7a17904a965af17032ae862b`
- Workflow conclusion: SUCCESS
- Compilation: PASS
- Module-level activation owner checks: PASS
- Transition and phase-projection regression tests: 32 passed

The owner-authorized activation job was SKIPPED because this validation commit did not contain the required owner commit-message prefix.

This run did not mutate state.json and did not activate ATLAS-001.

## Protected existing work

The live task before activation remains:

`BACKEND-001-B4: PostgreSQL integration`

Atlas is being prioritized ahead of B4 through this explicit owner-approved workstream transition.

BACKEND-001-B4 must become `PENDING` only while ATLAS-001 is current. Its complete task definition, evidence, and B4 acceptance criteria remain unchanged.

After Atlas has passed its own complete acceptance and guarded approval, the existing Control Center sequence resumes BACKEND-001-B4.

This request does not complete or alter B4.

## Exact activation source set

The existing guarded executor expects exactly these eight source paths relative to the pinned baseline:

1. `REOS_CONTROL_CENTER/context/project_reference_atlas_transition.py`
2. `REOS_CONTROL_CENTER/context/test_project_reference_atlas_transition.py`
3. `REOS_CONTROL_CENTER/context/phase_projection.py`
4. `REOS_CONTROL_CENTER/context/test_phase_projection.py`
5. `.github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/action.yml`
6. `.github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/scripts/activate_project_reference_atlas.py`
7. `.github/workflows/project-reference-atlas-activation.yml`
8. `REOS_CONTROL_CENTER/approval/PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md`

The generated Atlas JSON is the only permitted post-trigger publisher output.

Do not add EntryPoint, Work Plan, Master Plan, state.json or unrelated files to this pre-activation source set.

## Activation rules

1. Verify owner identity through the signed GitHub Actions OIDC identity token against immutable repository owner and repository IDs, canonical branch, push event and exact triggering commit.
2. Require a successful same-commit Atlas publisher run.
3. Reuse existing T15 to propose the operation.
4. Reuse existing T17 to analyze the exact implementation source paths.
5. Reuse existing T18 to authorize the bounded state transition.
6. Block activation if T15, T17, T18, source baseline, Atlas publication, state integrity or post-transition readback fails.
7. Keep `REOS_CONTROL_CENTER/reos_control_center.py` as the sole state writer.
8. Keep `REOS_CONTROL_CENTER/data/state.json` as the sole task/status authority.
9. Insert ATLAS-001 immediately after AI-001 and immediately before BACKEND-001.
10. Preserve every B4 acceptance criterion without modification.
11. Do not mark any Atlas work package complete during activation.
12. Do not claim Atlas completion from publisher or activation success alone.

## Owner action

This updated request remains the final file in the activation source set.

The owner must save this exact replacement using this commit-message prefix:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]`

The guarded workflow then verifies the same-commit Atlas publisher result and runs the existing T15/T17/T18 authorization chain.

Using this prefix is an explicit owner-authorized attempt to activate ATLAS-001. The workflow may update canonical state.json only after all guards pass.

No manual edit to state.json is authorized by this request.
