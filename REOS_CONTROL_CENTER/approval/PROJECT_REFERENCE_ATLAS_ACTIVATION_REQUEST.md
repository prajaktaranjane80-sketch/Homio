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

### Canonical branch and publisher result

- Latest branch HEAD after publication: `16747864d8196ec21819bd0db8fa7944b31eb02d`.
- HEAD purpose: `chore(atlas): refresh source-bound project reference`.
- HEAD parent / Atlas source commit: `6e9a6a26edade067e58b21eb2c65cd19cb5bebc8`.
- Publisher commit changes only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`.
- Branch: `reos-development`.

### Atlas publisher run #116

- Run ID: `47997005548`
- Tested source commit: `6e9a6a26edade067e58b21eb2c65cd19cb5bebc8`
- Workflow conclusion: SUCCESS.
- Complete modular Atlas test command in the publisher job: PASS.
- Deterministic generation and schema/integrity validation: PASS.
- Canonical publication: PASS.
- Independent GitHub readback: PASS.
- EntryPoint replacement candidate generation and canonical-updater validation: PASS.
- Separate `Validate modular Atlas and updater contracts` job: SKIPPED.
- Stale-upstream-CI rejection step: SKIPPED because this was a push event, not a workflow_run event.

The skipped separate job is not a pass and must remain separately reported.

Published Atlas JSON:

- Blob SHA: `42cf9747bce7fa0d8623dd57ccfec25efc535984`
- Schema: `2.0.0`
- Overall Atlas status: `PARTIAL`
- Pretty JSON readback: 17,032,288 characters.
- Inventory: 2,423 tracked entries; 2,424 T16-classified entries including the Atlas self-exclusion.
- Existing owners reconciled: 18/18.
- Architecture: 32 documents; 10/19 requirements matched; 1,052 unresolved document references.
- Dependency: 1,255 modules; 46 resolved import edges; 2,481 unresolved imports; 10,161 symbols; 47 symbol errors.
- Contract graph: UNKNOWN; graph reader not invoked; zero graph contracts.
- Test intelligence: PARTIAL; 437 test files; T19 selection not invoked; adapter test execution not performed.
- CI intelligence: PARTIAL; 27 workflows discovered; zero validated run observations.
- Research: UNKNOWN; ResearchCache and ResearchGate not invoked.
- Change impact: PARTIAL; T17 not invoked; zero changed paths supplied to the Atlas module.
- Evidence: UNKNOWN; T23 not invoked; zero evidence references.
- Continuity: UNKNOWN; zero validated T07/T14/T24 results supplied.
- Delivery verification: UNKNOWN; zero verified readbacks.
- Quality: UNKNOWN; 0/19 behavior keys present and true; managed wrapper compatibility false; external ChatGPT acceptance false.
- Session Pack: AVAILABLE, but remains at top-level key index 24 of 31.

The following existing owner integrations and acceptance results remain incomplete:

- Contract graph relationships.
- T19 test selection and diagnosis.
- T17 change-impact result integration.
- T23 evidence resolution.
- ResearchCache and ResearchGate invocation/freshness.
- T07/T14/T24 validated continuity results.
- Delivery verification.
- Saved EntryPoint managed Atlas integration.
- `PROACTIVE_ENGINEERING_QUALITY_CONTRACT` with all 19 required behavior keys.
- Practical Session Pack retrieval/context benchmark.
- Actual ChatGPT fresh-chat acceptance.

The successful publisher run proves generation, validation, publication and readback for its tested source. It does not prove those missing owner integrations or Atlas completion.

### EntryPoint integration

Existing saved EntryPoint:

`REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`

Current blob SHA:

`f21a5d993fb2692838c77acc442f7059b9861958`

The saved file still does not contain the required valid managed Atlas integration and `PROACTIVE_ENGINEERING_QUALITY_CONTRACT`.

Run #116 generated a candidate and validated it through the canonical updater. The candidate was not saved to GitHub; workflow permissions and the human GitHub Web Editor boundary remain unchanged.

Candidate status:

`PENDING_OWNER_GITHUB_WEB_EDITOR_SAVE`

The Atlas quality module independently confirms:

- `constant_assignment_count = 0`
- `contract_present = false`
- `managed_block_validated = false`
- `startup_instructions_exposure_validated = false`
- all 19 behavior keys are missing or not true.

Do not treat candidate generation or updater validation as saved-file integration. Workflow must not write the EntryPoint.

### Guarded activation run #4

- Run ID: `47997005551`
- Triggering source commit: `6e9a6a26edade067e58b21eb2c65cd19cb5bebc8`
- Validation job: SUCCESS.
- Compilation: PASS.
- Required module-level activation-owner checks: PASS.
- Existing transition and phase-projection regression tests: PASS.
- Owner-authorized activation job: SKIPPED.

Exact reason: the triggering commit message was `Update PROJECT_REFERENCE_ATLAS_ACTIVATION_REQUEST.md`. The activation job condition requires a push to `reos-development` whose commit message starts with:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]`

The required prefix was absent. This was a condition skip, not a failed authorization attempt.

Run #4 did not execute the T15/T17/T18 activation chain, did not invoke the guarded state writer, did not mutate `state.json`, and did not activate `ATLAS-001`.

The live task therefore remains:

`BACKEND-001-B4: PostgreSQL integration`

No Atlas task is authorized until the existing owner-approved guarded activation workflow executes successfully.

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
