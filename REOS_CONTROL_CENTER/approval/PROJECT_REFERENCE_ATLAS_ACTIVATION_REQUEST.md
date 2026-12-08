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

## 8. Attempt #5 forensic result and exact next owner action — 2026-12-08

This section supersedes the older "latest pre-activation evidence" descriptions above for the current handoff. It does not change the pinned activation baseline, the eight-path source allowlist, or any task acceptance criteria.

### 8.1 Current canonical branch and publisher evidence

- Current `reos-development` HEAD: `f795839d994b2c60f670c456e196cc2f65f08d4e`.
- The HEAD commit is an empty owner-authorized activation-attempt commit. Its parent is the Atlas publisher commit `0f38bf3b9f18e4fa2dff9afc956ef167d4f63adc`; the empty commit itself changes no repository path.
- Atlas publisher workflow #117:
  - Run ID: `47998455184`
  - Tested source commit: `23094bfbcaab04ab955192e75510db3b50048fa0`
  - Main job: `147247482906` — SUCCESS.
  - Complete modular Atlas test command: 43 tests passed; `Ran 43 tests in 1.471s`; `OK`.
  - Deterministic generation, schema validation, integrity validation, canonical publication and independent remote readback: PASS.
  - Separate `Validate modular Atlas and updater contracts` job: SKIPPED; it is not a pass.
  - Stale-upstream-CI rejection step: SKIPPED for this push-triggered run; this does not establish upstream run evidence.
  - Run URL: https://github.com/prajaktaranjane80-sketch/Homio/actions/runs/47998455184
- Publisher commit: `0f38bf3b9f18e4fa2dff9afc956ef167d4f63adc`; it changes only the canonical generated Atlas JSON.
- Latest published Atlas blob: `051102743aee3fb2af5a138e890d4bea64cabe33`.
- Latest Atlas source identity: `23094bfbcaab04ab955192e75510db3b50048fa0`; source tree: `94ba703c0899156900962af3dea8eb34c0a81d6f`.
- Atlas schema: `2.0.0`; Atlas status: `PARTIAL`, correctly reflecting incomplete owner integration and external acceptance.
- The generated EntryPoint candidate passed canonical-updater validation, but its manifest still reports `PENDING_OWNER_SAVE`. The saved EntryPoint remains blob `f21a5d993fb2692838c77acc442f7059b9861958`; no EntryPoint save is claimed.

### 8.2 Exact guarded activation #5 result

- Guarded activation workflow run #5: `47998455234`.
- Triggering source commit: `23094bfbcaab04ab955192e75510db3b50048fa0`.
- Trigger commit message: `Revise Atlas activation request details and conditions`; it did not begin with the required activation prefix.
- Validation job `147247482629`: SUCCESS. Compilation, activation-owner binding checks and the existing transition/phase-projection regression tests passed; the test command reported 32 passed.
- Owner-authorized activation job `147247603519`: SKIPPED because the triggering commit message did not satisfy the workflow's required prefix condition.
- Run URL: https://github.com/prajaktaranjane80-sketch/Homio/actions/runs/47998455234
- A later commit `f795839d994b2c60f670c456e196cc2f65f08d4e` used the required prefix but was empty. The activation workflow is path-filtered and this empty commit changed none of its watched files, so it did not execute the activation job.
- Consequently, run #5 did not execute the T15/T17/T18 activation chain, did not invoke the guarded Control Center state writer, did not write activation evidence, and did not change `state.json`.

### 8.3 Live authority and pinned baseline recheck

The following live identities still match the executor's pinned baseline:

- `REOS_CONTROL_CENTER/data/state.json`: `df35b7a4888e17110d8e04dad76d3e278053ce41`.
- Master Plan v2.4: `f059db3295263e3bc7828e797f0cfbfe77fc8bf8`.
- Operational Work Plan v2.4.1: `4c5e83f3817d7f34d1d6625e7763214e042b6b44`.
- Pinned activation baseline commit: `18d12f4dcdcdee614ffa8efcb0292d3c527ec6b8`.

The live task is still `BACKEND-001-B4: PostgreSQL integration`; `current_gate=BACKEND-001` and `current_subtask=BACKEND-001-B4`. The live state contains no `ATLAS-001` gate. B4's eight acceptance criteria remain unchanged.

The source comparison from the pinned baseline to the current branch contains the eight approved activation source paths plus the generated Atlas JSON. The existing executor explicitly excludes only the generated Atlas JSON when enforcing the eight-path allowlist. Do not add another source path or change the pinned baseline values.

### 8.4 Exact next owner action — activation attempt #6

Make a NON-EMPTY edit to this same approval-request file and save it on `reos-development` through the GitHub Web Editor. This file is already included in both the activation workflow's `push.paths` filter and the executor's exact eight-path allowlist.

Use this exact commit-message prefix on the commit that contains the file change:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]`

Recommended complete commit message:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS] Owner-authorized activation attempt #6 — trigger guarded ATLAS-001 transition`

Do not create another empty commit. Do not edit `state.json`, the Master Plan, the Operational Work Plan, the EntryPoint, the activation executor, or any other file for this attempt. Keeping the pinned state/master/work-plan blobs unchanged is a required executor precondition.

The non-empty approval-file commit must cause the existing Atlas publisher workflow and guarded activation workflow to observe the same triggering source SHA. The activation job must then execute—not skip—and must independently satisfy all existing guards: owner OIDC identity, exact source baseline and allowlist, successful same-commit Atlas publisher, T15 proposal, T17 changed-path impact report, T18 authorization, state-integrity validation, B4 preservation and guarded state-writer readback.

A successful activation must be proved from the resulting canonical GitHub readback, not inferred from a green validation job. Verify all of the following before beginning Atlas implementation:

1. The actual owner-authorized activation job concludes SUCCESS rather than SKIPPED.
2. The guarded executor reports `ATLAS_GUARDED_ACTIVATION=COMMITTED_AND_READ_BACK`.
3. Live `state.json` contains `ATLAS-001` as the current gate and `ATLAS-001-T01` as the current subtask.
4. `BACKEND-001` is safely paused for later resumption, and `BACKEND-001-B4` is PENDING with its original eight acceptance criteria byte-for-byte/semantically preserved.
5. The existing activation evidence file is present and identifies the triggering commit, owner approval, T15/T17/T18 evidence, post-transition state blob and readback.
6. A fresh Atlas publication/readback is linked to the post-transition state identity; the Atlas remains PARTIAL while its ten implementation work packages are incomplete.

If any guard fails, leave state unchanged and report the exact failure. Do not manually create the gate, directly write state, bypass the executor, or begin the ten Atlas work packages early.

### 8.5 Boundary after activation

After the live guarded transition proves `ATLAS-001-T01` current, execute the ten existing work packages in the order already defined by Master Plan v2.4 and Operational Work Plan v2.4.1. The plan is already detailed; do not replace it with a generic roadmap or repeat completed audits.

Keep the two-reference model, existing Atlas module owners, existing T16/T17/T19/T23 and T07/T14/T24 owners, existing updater, schema, tests and workflows. Do not create duplicate engines, registries, stores, APIs, branches or orchestration layers. Do not modify application UI or unrelated backend code.

The Atlas may be reported accepted only after all ten work packages and the Master Plan's repository, CI, actual GitHub retrieval, real new-chat continuity, quality-behavior, requirement-traceability and final guarded completion criteria have reproducible evidence. Publisher success or activation success alone is not Atlas completion.
