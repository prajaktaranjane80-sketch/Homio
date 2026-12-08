# Guarded activation request — Project Reference Atlas

Request ID: `CR-PROJECT-REFERENCE-ATLAS`

Target gate: `ATLAS-001`

Repository: `prajaktaranjane80-sketch/Homio`

Branch: `reos-development`

## 1. Owner-approved scope

Activate the existing Project Reference Atlas completion workstream from the approved Master Plan v2.4 and operational Work Plan v2.4.1.

Execute its ten existing work packages in their documented order. Reuse existing T16/T17/T19/T23 and continuity owners.

Do not create a second scanner, evidence registry, research cache, continuity database, task manager, orchestration layer, project-reference file or branch.

## 2. Pinned activation baseline

These values are pinned by the existing guarded activation executor and must not be changed without a separately reviewed executor update.

- Baseline commit: `18d12f4dcdcdee614ffa8efcb0292d3c527ec6b8`
- Baseline state.json blob: `df35b7a4888e17110d8e04dad76d3e278053ce41`
- Master Plan v2.4 blob: `f059db3295263e3bc7828e797f0cfbfe77fc8bf8`
- Operational Work Plan v2.4.1 blob: `4c5e83f3817d7f34d1d6625e7763214e042b6b44`

Repository identity and branch must remain unchanged.

If any pinned identity differs on the live branch, activation must fail closed.

## 3. Latest pre-activation evidence — 2026-12-08

### Canonical branch

- Latest branch HEAD: `344aeae1135c441498d2765389f4064becdefc5f`
- HEAD purpose: generated Atlas publication refresh.
- Publisher commit changes only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`.
- Branch: `reos-development`.

### Atlas publisher run #115

- Run ID: `47995591003`
- Tested source commit: `48b917ea1dd91eb9568b5fb0b86f84b44bd43294`
- Workflow conclusion: SUCCESS.
- Generation and validation: PASS.
- Canonical publication: PASS.
- Independent GitHub readback: PASS.
- Generated EntryPoint replacement candidate: generated and validated.
- Modular/updater-contract job: SKIPPED.

The skipped job must not be counted as a pass.

Published Atlas JSON:

- Blob SHA: `1d929a4161bd56593661f6eb68a6c6139b092a8f`
- Schema: `2.0.0`
- Overall Atlas status: `PARTIAL`
- Inventory: 2,423 tracked entries.
- T16 classification: 2,424 entries.
- Existing owners reconciled: 18/18.
- Architecture traceability: 10/19 matched.
- Unresolved document references: 1,050.
- Unresolved imports: 2,481.
- Symbol errors: 47.

The following existing owner integrations remain incomplete:

- Contract relationships.
- T19 test selection.
- T17 change-impact analysis.
- T23 evidence resolution.
- Research cache and research gate.
- T07/T14/T24 continuity results.
- Delivery verification.
- EntryPoint quality integration.
- Actual GPT and new-chat acceptance.

A successful publisher run does not establish these results.

### EntryPoint integration

Existing saved EntryPoint:

`REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`

Current blob SHA:

`f21a5d993fb2692838c77acc442f7059b9861958`

The saved file does not yet contain the validated managed Atlas integration and the required `PROACTIVE_ENGINEERING_QUALITY_CONTRACT`.

The generated candidate is not equivalent to an owner-saved replacement.

Candidate status:

`PENDING_OWNER_GITHUB_WEB_EDITOR_SAVE`

Workflow must not write the EntryPoint.

### Guarded activation run #3

- Run ID: `47995590987`
- Source commit: `48b917ea1dd91eb9568b5fb0b86f84b44bd43294`
- Validation job: SUCCESS.
- Compilation: PASS.
- Existing activation owner checks: PASS.
- Transition and phase-projection regression step: PASS.
- Owner-authorized activation job: SKIPPED.

Reason: the triggering commit did not contain the required owner-approval commit-message prefix.

This run did not mutate state.json and did not activate ATLAS-001.

## 4. Protected existing work

The live task before activation remains:

`BACKEND-001-B4: PostgreSQL integration`

The owner has approved prioritizing Atlas ahead of B4 through the existing guarded workstream transition.

During successful activation:

- ATLAS-001 becomes the current gate.
- BACKEND-001 is safely paused.
- BACKEND-001-B4 becomes PENDING.
- All eight B4 acceptance criteria remain unchanged.
- B4 evidence and implementation scope remain preserved.

After Atlas passes its complete acceptance and guarded approval, the existing Control Center sequence resumes B4.

This request does not complete or alter B4.

## 5. Exact activation source set

The existing guarded executor expects exactly these eight source paths relative to its pinned baseline:

1. `REOS_CONTROL_CENTER/context/project_reference_atlas_transition.py`
2. `REOS_CONTROL_CENTER/context/test_project_reference_atlas_transition.py`
3. `REOS_CONTROL_CENTER/context/phase_projection.py`
4. `REOS_CONTROL_CENTER/context/test_phase_projection.py`
5. `.github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/action.yml`
6. `.github/actions/homio-backend-ci/transitions/project-reference-atlas-activation/scripts/activate_project_reference_atlas.py`
7. `.github/workflows/project-reference-atlas-activation.yml`
8. `REOS_CONTROL_CENTER/approval/PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md`

The generated Atlas JSON is explicitly excluded from this source allowlist.

No additional source files or branches are authorized by this request.

## 6. Activation rules

1. Verify owner identity using the signed GitHub Actions OIDC identity token.
2. Verify immutable repository owner and repository IDs.
3. Verify the canonical branch and exact triggering commit.
4. Require successful same-commit Atlas publisher execution.
5. Reuse existing T15 for the bounded change proposal.
6. Reuse existing T17 for exact changed-path impact analysis.
7. Reuse existing T18 for execution authorization.
8. Block activation if any authorization, source-baseline, state-integrity or publication check fails.
9. Keep `REOS_CONTROL_CENTER/reos_control_center.py` as the sole state writer.
10. Keep `REOS_CONTROL_CENTER/data/state.json` as the sole task/status authority.
11. Insert ATLAS-001 immediately after AI-001 and immediately before BACKEND-001.
12. Preserve every B4 acceptance criterion.
13. Do not mark any Atlas work package complete during activation.
14. Do not claim Atlas completion from publisher or activation success alone.
15. Preserve the existing source allowlist and fail closed on unexpected changes.

## 7. Required owner action

Save this complete replacement at:

`REOS_CONTROL_CENTER/approval/PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md`

Use this exact GitHub commit-message prefix:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]`

This is the explicit owner-authorized attempt to activate ATLAS-001.

The existing guarded workflow must then:

1. Validate the exact triggering source.
2. Verify the successful Atlas publisher run for that same commit.
3. Validate the pinned source baseline and exact eight-path allowlist.
4. Run the existing T15/T17/T18 authorization chain.
5. Perform the guarded Control Center state transition.
6. Independently read back the resulting state.json.
7. Verify B4 is preserved with its original acceptance criteria.
8. Publish the activation evidence through the existing evidence owner.

If any guard fails, state must remain unchanged and the exact blocker must be reported.

No manual edit to state.json is authorized.

No Atlas completion claim is authorized until all ten work packages, required acceptance evidence and the final guarded completion transition have passed.
