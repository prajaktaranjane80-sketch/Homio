# HOMIO / REOS — PROJECT REFERENCE ATLAS IMPLEMENTATION PLAN

## Consolidated Engineering Implementation Contract — Version 2.4 (Evidence-Aligned, Branch-Free)

**Repository:** `prajaktaranjane80-sketch/Homio`  
**Canonical source branch:** `reos-development`  
**Canonical publication branch:** `reos-development` (both primary project references live on this branch)  
**Stable operating reference:** `REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`  
**Generated project reference:** `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`  
**Design authority:** `REOS_CONTROL_CENTER/Project Foundation work`  
**Execution authority:** `REOS_CONTROL_CENTER/data/state.json`

**Document status:** Version 2.4 supersedes version 2.3 as the master implementation contract. It preserves the complete prior specification and adds evidence-backed corrections and acceptance requirements in Part 28. It does not claim that Atlas implementation or GPT operational acceptance is complete. **Scope remains frozen:** do not add further architecture, reference files, engines, registries, databases, branches, or speculative subsystems; implement and verify only the requirements already authorized by this plan.

**Audience:** HOMIO / REOS engineering agents and maintainers. The human project owner does not need to understand or manually implement the code described here. Complete file replacements, exact paths, and evidence must be provided for any later implementation work.

---

# PART 1 — PURPOSE AND NON-NEGOTIABLE OBJECTIVE

The purpose is to make GPT-assisted HOMIO / REOS engineering continuous, evidence-backed, efficient, and resistant to repeated research and context loss.

The system must reduce unnecessary repetition of:

- Repository discovery.
- Reading unchanged source files.
- Searching for already-known file paths.
- Reconstructing known ownership and dependency relationships.
- Repeating valid architecture research.
- Rechecking unchanged code when its previous evidence remains valid.
- Investigating an identical, previously diagnosed CI failure without new evidence.
- Asking the user to resend old repository links, work-plan links, or Actions links.
- Rebuilding the same project context every time a new chat starts.
- Repeating completed work because a chat or context window changed.

The objective is **not** to eliminate necessary engineering verification.

The objective is:

> Research once → verify → preserve the result and its provenance → detect actual changes → reuse unchanged findings → reverify only the affected scope.

A new chat should be able to locate the current project position without requiring the user to explain HOMIO / REOS again.

It must still inspect the actual source files required by the current task. An index is not a substitute for implementation code, tests, or authoritative documents.

## Success criteria

The system is successful only when it demonstrates that:

1. Exactly two primary repository project-reference files are maintained on the single canonical branch `reos-development`; no separate generated-reference branch is required, created, or used.
2. A new chat can retrieve and validate those references through the connected GitHub access available in that ChatGPT experience.
3. The live task and status are recovered from `state.json`, not guessed from old chat history.
4. Existing ACRL owners are reused rather than duplicated.
5. Previous research is reused only while its source identity and freshness remain valid.
6. A delivered file can be compared with the exact file saved in GitHub.
7. A source change invalidates the affected findings without invalidating unrelated findings.
8. CI failure diagnoses are reused only when their relevant inputs and failure identity still match.
9. Repository path and dependency relationships are updated automatically.
10. A stale, missing, incomplete, or unreadable Atlas is never presented as current.
11. The user is not asked to repeat information already available from the connected repository and valid project evidence.
12. No false claim of complete semantic understanding or zero-verification engineering is made.

---

# PART 2 — EXACTLY TWO PRIMARY PROJECT-REFERENCE FILES ON ONE CANONICAL BRANCH

HOMIO / REOS will have exactly two primary repository project-reference files.

The five supporting implementation files described later are not additional project references. Existing source files, architecture documents, task evidence, tests, and `state.json` remain in their existing roles.

## REFERENCE 01 — Stable operating and authority reference

**Exact path:**

`REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`

### Responsibility

This file defines how GPT and engineering agents must operate HOMIO / REOS.

It is the stable operating reference and must include or preserve:

1. Canonical repository identity.
2. Canonical source branch.
3. Project identity: `HOMIO / REOS`.
4. Authority hierarchy.
5. Stable operating rules.
6. Existing module and ACRL ownership.
7. Startup procedure.
8. New-chat recovery instructions.
9. Atlas retrieval and validation procedure.
10. Research reuse rules.
11. Code delivery and saved-file verification requirements.
12. Requirement-to-code-to-test compliance rules.
13. Change-impact and selective-reverification rules.
14. Evidence freshness and provenance requirements.
15. GitHub Web Editor and human write boundary.
16. Security, privacy, and secret-handling boundaries.
17. Prohibition on duplicate engines, registries, APIs, bridges, and task managers.
18. Full-file replacement and readback requirements.
19. Human approval boundaries.
20. Context-loss recovery instructions.
21. A permanent proactive professional engineering quality contract.
22. Work-mode selection, research deduplication, and prohibition on unnecessary repeated work.

### Stable-file policy

The EntryPoint must not be rewritten or regenerated on every ordinary source push.

It should change only when stable operating policy, authority, ownership, or startup integration changes.

Dynamic information belongs in the generated Atlas, including:

- Current file paths and SHAs.
- Current task and Session Pack.
- Dependency relationships.
- Test and workflow identities.
- Verification results.
- CI failure history.
- Research findings.
- Evidence freshness.
- Code delivery verification records.

The EntryPoint must preserve the existing project rules. It must expose one named `PROACTIVE_ENGINEERING_QUALITY_CONTRACT` through its existing `startup_instructions()` output. The user must not have to repeat the quality standard in every new chat. The existing large EntryPoint must not be replaced merely to insert Atlas support.

The existing updater must use one idempotent managed integration block, preserve the existing policy, reject partial or duplicate managed blocks, and validate the final complete output.

---

## REFERENCE 02 — Automatically generated project knowledge reference

**Exact path on the same canonical `reos-development` branch as the EntryPoint:**

`REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`

### Responsibility

The Atlas is the generated, SHA-backed technical map and durable repository-side knowledge reference.

It must contain or index:

1. Complete Git-tracked file inventory.
2. Exact Git blob SHAs and file modes.
3. File classification and ownership.
4. ACRL owner routing and owner contracts.
5. Architecture document relationships.
6. Master-reference and requirement relationships.
7. Workstream routing.
8. Source-code symbols and signatures where safely extractable.
9. Imports and local dependency edges.
10. API, schema, and contract relationships where supported.
11. Test relationships.
12. Workflow and reusable-action relationships.
13. Change history and impact records.
14. Requirement-to-code-to-test compliance traceability.
15. Previous verified research and its provenance.
16. Evidence identity and freshness.
17. CI results and failure memory.
18. Code delivery and saved-file verification evidence.
19. External dependency verification metadata.
20. Known limitations and unresolved relationships.
21. A compact current Session Pack.
22. Evidence-backed engineering quality profiles and residual-risk records.
23. Exact source, state, and EntryPoint baseline identities.

The Atlas is a derived knowledge and navigation reference. It is not a task authority, architecture approval authority, or production runtime security component. It records engineering-quality evidence and provenance; it does not itself authorize GPT to execute work.

### Atlas and Session Pack relationship

The Session Pack must be a section inside the Atlas JSON.

It must not become a third independent project-reference file.

The Session Pack is the short, task-focused portion of the Atlas used at the start of a new chat. Detailed records remain available in the same Atlas and are retrieved only when necessary.

The Session Pack must appear near the beginning of the serialized Atlas so that the most important current information is encountered first.

---

# PART 3 — AUTHORITY HIERARCHY

The system must preserve the existing HOMIO / REOS authority model.

| Information | Controlling authority |
|---|---|
| Current task and status | Live `REOS_CONTROL_CENTER/data/state.json` |
| Actual implementation | Live GitHub source branch |
| Task acceptance criteria | Authoritative task plan and state contract |
| Approved architecture | Designated architecture master |
| Stable operating rules | `AI_AGENT_ENTRYPOINT.py` |
| Existing module ownership | Existing owner contracts and source |
| Test and CI verification | Exact test and CI evidence |
| Repository inventory and derived relationships | Generated Atlas |
| Previously verified research | Atlas, only while fresh and valid |
| Cross-chat recovery | T07/T14/T24 validated evidence and Session Pack |
| Human approval decisions | Existing approval and decision boundaries |

When two sources conflict:

1. Detect the conflict.
2. Identify the exact source paths, sections, SHAs, and authority types.
3. Use the correct existing authority owner.
4. Resolve only the relevant conflict.
5. Preserve the resolution evidence.
6. Stop if the controlling authority cannot be established.

The Atlas cannot override `state.json`, task acceptance criteria, approved architecture, or human approval.

**Important task protection:** This reference system must not alter the current B4 task, its acceptance criteria, its work plan, or its guarded Control Center completion requirements.

---

# PART 4 — CHATGPT PROJECT WORKSPACE

The ChatGPT Project workspace is an external GPT session layer.

It is not a third repository reference file and is not a replacement for GitHub.

### Purpose

Use one dedicated ChatGPT Project for HOMIO / REOS when the feature is available in the user's ChatGPT account.

The Project can help keep together:

- HOMIO / REOS project instructions.
- Related engineering chats.
- Relevant conversation context.
- Project-specific working rules.

### Required operating rules

1. Project instructions must identify the project as HOMIO / REOS.
2. Project instructions must identify the canonical repository and branch.
3. Project instructions must require startup retrieval of EntryPoint, live state, and Atlas.
4. Project instructions must require reuse of existing ACRL owners.
5. Project instructions must forbid mixing Imperium AI with HOMIO / REOS.
6. Project instructions must require complete files and exact repository paths for user-facing code delivery.
7. Project instructions must preserve the user's GitHub Web Editor workflow.
8. Project instructions must prohibit unsupported claims that a file was saved, a workflow passed, or a task completed.
9. Project instructions must state that repository files and evidence, not chat memory, are the engineering authority.
10. Project instructions must require the proactive engineering quality contract and no-repeated-work rules from the stable EntryPoint.
11. Project instructions must instruct GPT to perform a clearly authorized implementation instead of returning generic advice or another audit by default.

### Dynamic Atlas policy

Do not rely on a manually uploaded copy of Atlas as the current project reference.

A manually uploaded copy can become stale as soon as GitHub changes.

Use the connected GitHub source to retrieve the live Atlas. If the connected GitHub feature cannot retrieve it in the current ChatGPT experience, report the limitation and do not pretend a stale uploaded copy is current.

Project memory and chat-history access depend on the Project memory setting, account, and product availability. The engineering system must not assume that every new chat can see every previous conversation.

### Platform boundary

The ChatGPT GitHub integration retrieves permitted repository content on demand. It does not provide a continuously synced GitHub repository index.

The GitHub app in ChatGPT is read-only for repository analysis and search. It must not be treated as a GitHub write mechanism.

The user continues to save source-code and policy changes through the GitHub Web Editor. The existing, explicitly scoped Atlas GitHub Actions workflow may publish **only** the generated `HOMIO_PROJECT_REFERENCE_ATLAS.json` file to `reos-development`; it must not write application source, `state.json`, or the EntryPoint. If repository branch rules prohibit this narrowly scoped publisher, the workflow must fail closed and report the exact blocker. It must not create or fall back to a second branch.

Official platform references:

- GitHub connection: https://help.openai.com/en/articles/11145903-connecting-github-to-chatgpt
- ChatGPT Projects: https://help.openai.com/en/articles/10169521-projects-in-chatgpt

These platform rules must be rechecked if OpenAI changes the product behavior.

---

# PART 5 — EXISTING FIVE ATLAS SUPPORTING FILES

The system must reuse the five existing Atlas implementation files.

No additional standalone scanner, research engine, resume database, symbol engine, failure engine, evidence registry, or task manager is authorized by this plan.

## File 1 — Atlas generator

**Path:**

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T16_Repository_Intelligence_File_Discovery/project_reference_atlas/project_reference_atlas.py`

**Existing blob SHA at plan inspection:**

`3c4c9417b113fc398266ea0fb5589f2051105c48`

Responsibilities:

- Read the exact Git-tracked repository inventory.
- Validate repository and branch identity.
- Extract supported source and document relationships safely.
- Reuse existing T16 functionality.
- Generate compact Atlas data.
- Attach exact source provenance.
- Calculate deterministic integrity metadata.
- Reject incomplete or stale publication.
- Report unsupported semantic relationships honestly.

### Existing observed limitation

The current registry extraction uses `ast.literal_eval` against whole registry assignments.

When a registry contains dynamic expressions or references to other dictionaries, the entire registry can become unavailable rather than preserving its resolvable entries.

This must be fixed through safe, per-entry static evaluation.

Unknown expressions must be recorded as unresolved. They must never be executed to obtain registry values.

## File 2 — EntryPoint updater

**Path:**

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T16_Repository_Intelligence_File_Discovery/project_reference_atlas/update_entrypoint_atlas_reference.py`

**Existing blob SHA at plan inspection:**

`c4d870fbd4d0309434df7f33a89ee71ed649227e`

Existing functions include:

- `project_reference_atlas_rules()`
- `project_reference_atlas_generation()`
- `repository_paths()`
- `startup_instructions()`
- `update_entrypoint(source)`

Responsibilities:

- Safely integrate Atlas instructions into the existing EntryPoint.
- Preserve the entire existing stable operating policy.
- Use one managed block.
- Validate existing registry and startup structures.
- Reject duplicate or partial managed blocks.
- Produce deterministic, idempotent output.
- Preserve existing function and variable ownership.
- Never replace the full EntryPoint with a newly invented smaller file.

## File 3 — Regression tests

**Path:**

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T16_Repository_Intelligence_File_Discovery/project_reference_atlas/test_project_reference_atlas.py`

**Existing blob SHA at plan inspection:**

`db000dd962999053f4692b9c52cbcfeabac915f7`

Responsibilities:

- Generator tests.
- Registry extraction tests.
- Atlas integrity tests.
- Schema compatibility tests.
- EntryPoint updater tests.
- Idempotency tests.
- Real repository integration tests.
- Regression tests for all new Atlas requirements.

Tests owned by existing ACRL modules should remain in those modules. Do not duplicate the entire ACRL regression suite inside this file.

## File 4 — Atlas schema

**Path:**

`REOS_CONTROL_CENTER/contracts/project_reference_atlas.schema.json`

**Existing blob SHA at plan inspection:**

`f8e74e673ccc935d137a5b82bb0b20d6db4d01b7`

Responsibilities:

- Validate all required Atlas sections.
- Validate data types and record identities.
- Reject missing required sections.
- Reject invalid source and evidence identities.
- Validate the Session Pack.
- Validate research, compliance, workflow, and failure records.
- Reject unsupported authority claims.
- Require an explicit partial or unknown status when evidence is incomplete.

## File 5 — Atlas workflow

**Path:**

`.github/workflows/homio-project-reference-atlas.yml`

**Existing blob SHA at plan inspection:**

`3e5cf8cab363dbbecdf3cc4a76d7accc86bf66e5`

Responsibilities:

- Generate Atlas from one exact source snapshot.
- Validate the generated data and schema.
- Publish only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json` to canonical `reos-development`.
- Never create, update, or depend on a separate generated-reference branch.
- Detect stale source inputs and reject concurrent source changes.
- Prevent publication races through one global concurrency group.
- Support explicit recovery and scheduled refresh.
- Keep pull-request validation separate from publication.
- Never modify application source, `state.json`, or `AI_AGENT_ENTRYPOINT.py` as a generation side effect.

The workflow may update `reos-development` only by an Atlas-only generated commit as defined in Part 17; it must never modify application source, `REOS_CONTROL_CENTER/data/state.json`, or `REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`.

---

# PART 6 — LIVE BASELINE AND VERIFIED GAPS AT VERSION 2.3

The following identities were read from the live GitHub repository during preparation of this version.

## Historical v2.2 source snapshot

| Item | Verified value |
|---|---|
| Source branch | `reos-development` |
| Source HEAD | `759c864e22117654e882f5b8d02c0e2699943be1` |
| Source tree SHA | `abdef8f764f5f8155ec9892875c650b6199eec8d` |
| EntryPoint blob SHA | `f21a5d993fb2692838c77acc442f7059b9861958` |
| State blob SHA | `df35b7a4888e17110d8e04dad76d3e278053ce41` |
| Plan v2.1 blob SHA | `23a2846b3aadc8ec133423e8b17efff3a445bc41` |
| Legacy generated-output commit | `21daa120415821e3090019ec576f43063980ae53` |

The former isolated-output commit `21daa120415821e3090019ec576f43063980ae53` was generated for source commit `759c864e22117654e882f5b8d02c0e2699943be1`. Atlas workflow run #13 (`46153462134`) completed successfully for that source commit. This is historical evidence only; it does not prove GPT retrieval or semantic completeness, and the isolated-output model is retired by this v2.3 plan.

## Historical v2.3 preparation baseline (superseded by Part 28)

The following values were freshly read before preparing this final plan revision. They are a pre-update baseline; refresh them after the owner saves this revised plan and before implementation:

| Item | Verified value |
|---|---|
| Canonical source branch | `reos-development` |
| Source HEAD | `4f30b178975afd90320960025de9849bcdf2b881` |
| Source tree SHA | `af9c771eb8041d104f4f26662eb520ee0a42d7ad` |
| EntryPoint blob SHA | `f21a5d993fb2692838c77acc442f7059b9861958` |
| State blob SHA | `df35b7a4888e17110d8e04dad76d3e278053ce41` |
| Current plan v2.2 blob SHA | `6a8f88b47f2f6202d9f6860e3580d222098b0b6f` |
| Existing workflow blob SHA | `3e5cf8cab363dbbecdf3cc4a76d7accc86bf66e5` |
| Existing generated Atlas blob SHA (legacy location) | `2ce3dfcb9fd0861c7ab7ba5d6d018ae85c69e9f5` |

The legacy generated-output branch still exists in the repository at preparation time. It is not part of the final design and must not be used by the updated workflow. After the first canonical-branch Atlas publication has passed validation and exact readback, retire/delete that legacy branch. Do not delete it before the canonical Atlas is safely present on `reos-development`.

These are historical inspection identities. Every actual implementation task must refresh the live identities before changing source.

## Current task authority

The live `state.json` reports:

- Current gate: `BACKEND-001`.
- Current task: `BACKEND-001-B4: PostgreSQL integration`.
- Current subtask: `BACKEND-001-B4`.

This project-reference plan does not change that task or its acceptance criteria.

## Actual generated Atlas state

The legacy generated Atlas snapshot inspected for v2.2 had:

| Item | Observed result |
|---|---|
| Serialized content size | Approximately 5.1 MB |
| Atlas schema version | `1.0.0` |
| Atlas status | `INVENTORY_CURRENT_SEMANTICS_PARTIAL` |
| Tracked inventory entries | 2,391 |
| Static import edges | 7,020 |
| Documentation reference edges | 444 |
| Test files | 468 |
| Workflow files | 26 |
| ACRL owner-routing entries | 18 |
| Document registry owners | 0 |
| Workstream routing records | 0 |

That historical v2.2 Atlas did not yet contain the proposed complete Session Pack, research-memory, and requirement-compliance sections.

That historical snapshot was not a fully complete GPT project knowledge system. Its successful generation workflow did not add the planned Session Pack or engineering-quality, research-memory, compliance, and delivery-verification records. The newer 2026-12-02 output is assessed separately in Part 28.

## Retrieval issue reproduced

The connected GitHub file-reading operation returned zero characters for the approximately 5.1 MB Atlas, including attempted limited line ranges.

A separate GitHub API content retrieval returned the full large JSON.

The result is not acceptable as proof that GPT can reliably retrieve and use the Atlas with a practical context budget.

The Atlas must be redesigned and tested against the actual connected GitHub reading path.

## Historical implementation gaps observed during v2.3 preparation (reassessed in Part 28)

1. Safe per-entry extraction of dynamic registries is not complete.
2. Semantic owner extraction and owner completeness are partial.
3. Document registry and workstream mapping are empty in the current generated Atlas.
4. The current schema is `1.0.0`, not the proposed target contract.
5. The current Atlas is too large for the tested file-reading route.
6. The current Atlas lacks the required Session Pack and research/compliance sections.
7. The current ResearchGate does not independently verify evidence freshness.
8. The current ResearchCache is not a durable, provenance-verified research authority.
9. The current workflow concurrency key is event-specific rather than the required single publisher key.
10. The current workflow event list must be re-audited against actual source-branch writers.
11. The live EntryPoint still requires the controlled Atlas startup integration.
12. The new-chat process has not yet passed the full live ChatGPT/GitHub acceptance test.
13. The EntryPoint already contains useful TDD, ACRL reuse, readback, evidence, and efficiency policies, but does not yet expose one explicit proactive engineering quality contract through `startup_instructions()`.
14. Existing efficiency rules are distributed across multiple sections. No complete behavior-level acceptance suite proves that GPT avoids generic replies, repeated research, redundant reads, repeated gap lists, and implementation deferral when the authorized task is clear.

These numbered observations are historical preparation findings. Their present status is reassessed with exact later evidence in Part 28. A successful Atlas generation workflow run does not prove the remaining gaps are fixed.

# PART 7 — EXISTING ACRL OWNER INTEGRATION

ACRL is an existing HOMIO / REOS engineering continuity and coordination system.

The Atlas must document and reuse the correct existing owners. It must not replace them.

The Atlas is a navigation, evidence, and relationship layer around those owners.

## Required owner map

| Existing owner | Responsibility to reuse |
|---|---|
| T02 Architecture Lock | Architecture authority, lock, and drift constraints |
| T05 Dependency Authority Map | Task and dependency authority reconstruction |
| T07 New Chat Bootstrap | Startup, restart payload, fast resume, and continuity validation |
| T09 State Fingerprint | State identity, fingerprint, integrity, and provenance |
| T10 Drift Detection | Detecting architecture or repository drift |
| T14 Repository Intelligence Context | Resume manifest, repository context, evidence freshness, and invalidation |
| T16 Repository Intelligence File Discovery | File discovery, source parsing, symbols, contracts, dependency graphs, and Atlas generation |
| T17 Change Impact Dependency Analysis | Changed-file impact closure and affected dependency identification |
| T19 Intelligent Test Selection and Failure Diagnosis | Test selection, failure classification, and diagnosis |
| T20 Autonomous Repair Patch Verification | Patch and repair verification, source identity, and proof |
| T21 Git Repository Read/Write Coordination | Git scope, commit, push, lock, provenance, and authorization boundaries |
| T23 Reference Evidence Resolution Engine | Evidence identity, source resolution, validation, and provenance |
| T24 Cross-Chat Continuity Recovery Engine | Cross-chat continuity evidence and recovery |
| T25 Context Token Work Budget Manager | Context and work-budget allocation |
| T28 Conflict Resolution Reconciliation Engine | Authority and evidence conflict resolution |
| T29 Human Decision Boundary Controller | Human approval and decision boundaries |
| T30 Autonomous Completion Handoff Engine | Completion proof, residual work, and handoff |

### Exact path corrections

The implementation must use the actual live paths, including:

- `T14_Repository_Intelligence_Context` for repository resume and context.
- `T14_Full_Regression` is a separate directory and must not be confused with the repository-context owner.
- `T20_Autonomous_Repair_Patch_Verification`.
- `T25_Context_Token_Work_Budget_Manager`.

### Owner integration rules

1. Read the actual owner contract and interfaces before integration.
2. Record the exact owner path, contract path, and source blob SHA.
3. Reuse the existing public interface rather than creating a competing interface.
4. Use the owner's tests where the existing test suite already covers the requirement.
5. Add new tests to the existing owner test suite when the responsibility belongs there.
6. Do not assume a directory or owner is fully integrated merely because it exists.
7. Mark unverified owner relationships as partial or unknown.
8. Recheck only owners affected by a real source or contract change.

### Persistence boundary

Some existing T23, T24, and T30 stores are in-memory stores.

They must not be treated as permanent cross-chat persistence.

The durable repository-side reference is the Atlas and the existing authoritative project evidence.

No second durable continuity database, evidence database, or research database may be created for this project without a separately approved architecture decision.

---

# PART 8 — GPT NEW-CHAT STARTUP HANDSHAKE

This is one of the main requirements of version 2.3.

A repository file cannot force ChatGPT to invoke a connected app. The startup procedure must therefore be explicit and tested in the actual ChatGPT experience.

## Startup sequence

At the beginning of every new HOMIO / REOS engineering chat:

### Step 1 — Establish project identity

- Confirm HOMIO / REOS project identity.
- Use the fixed repository `prajaktaranjane80-sketch/Homio`.
- Use the source branch `reos-development`.
- Never mix in Imperium AI.
- Use the dedicated ChatGPT Project when available.
- Do not ask the user to resend the old repository URL when the connected repository is available.

### Step 2 — Read the stable operating reference

Retrieve the live:

`REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`

Confirm its current blob SHA and use its authority, ownership, startup rules, `PROACTIVE_ENGINEERING_QUALITY_CONTRACT`, and `SESSION_EFFICIENCY_RULES`.

The quality contract is a standing default. The user must not need to repeat requests such as "no generic work", "root cause", "complete code", "professional", or "future-ready".

### Step 3 — Read the source branch and task authority

Retrieve the live `reos-development` branch HEAD and:

`REOS_CONTROL_CENTER/data/state.json`

Record:

- Source HEAD.
- Source tree SHA.
- State blob SHA.
- Current task.
- Current subtask.
- Authoritative acceptance criteria.
- Current work-plan identity where applicable.

Do not infer a new task from the Atlas or chat history.

### Step 4 — Retrieve the generated Atlas

Retrieve:

`REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`

from the canonical `reos-development` branch, the same branch that contains `AI_AGENT_ENTRYPOINT.py`.

Use the actual connected GitHub reading mechanism available to that ChatGPT experience.

Do not claim retrieval succeeded if the tool returns empty, truncated, stale, or invalid content.

### Step 5 — Validate Atlas provenance

The Atlas must match:

- Repository identity.
- Canonical source branch.
- Its exact recorded source snapshot commit and source-tree identity.
- EntryPoint blob SHA.
- Live state blob SHA.
- Atlas schema version.
- Atlas integrity fingerprint.
- Generator identity and source provenance.
- Exact generated Atlas file blob SHA returned by GitHub readback.
- Canonical-branch publication check: commits after the recorded source snapshot changed only the generated Atlas output path.

The Atlas must not be trusted merely because a JSON file exists. If any non-Atlas source path changed after its recorded source snapshot, the Atlas is stale and fast resume is blocked until refresh.

### Step 6 — Validate Session Pack

The Session Pack must be valid for the exact live source and state identities. It must also reference the selected engineering risk profile, quality-contract version, and exact previous findings that should be reused so a new chat does not restart generic research.

It must identify:

- Current task and subtask.
- Current authoritative work plan.
- Relevant architecture references.
- Existing code owners.
- Verified completed work.
- Remaining work.
- Last valid test and CI evidence.
- Known failure diagnoses.
- Stale and invalidated evidence.
- Exact files needed for the next work unit.
- Required tests.
- Next permitted action.
- Missing external verification.

The Session Pack must never authorize a task or state transition.

### Step 7 — Decide resume mode

Use the existing T07 and T14 resume contracts.

Possible outcomes:

- `FAST_RESUME`: Exact baseline matches and relevant evidence remains valid.
- `TARGETED_REFRESH`: Only identified changed sources and dependents need verification.
- `PARTIAL_RESUME`: Some semantic relationships or evidence are incomplete.
- `FULL_RECONSTRUCTION_REQUIRED`: The current baseline cannot safely be reconciled.
- `BLOCKED`: Authority or integrity cannot be established.

Do not convert a partial or blocked result into a successful fast resume.

### Step 8 — Read only required source files

Use the Session Pack, T16, T17, and existing owner relationships to identify the minimum task-specific files.

Read those exact live files.

Do not read the full repository merely because a new chat started.

### Step 9 — Continue from the last verified work unit

Continue from the last valid incomplete work unit.

Do not repeat completed work unless its input identity or evidence has changed.

Do not skip an unfinished required step just because a previous chat described it as done.

### Step 10 — Report only material blockers

If the repository connection is missing, say so clearly and request reconnection.

If the Atlas cannot be retrieved, report the exact retrieval failure and use a limited, targeted fallback if safe.

Do not silently substitute stale chat context for live repository state.

Do not ask the user for a large bundle of old links or project explanations.

---

# PART 9 — CHAT-TO-PROJECT KNOWLEDGE CAPTURE

GitHub Actions cannot automatically read unrecorded private ChatGPT conversation history, private reasoning, or every web search from a chat.

This is a real platform boundary.

### Required capture process

When a conversation produces a material project finding:

1. Determine whether it changes an architecture decision, task requirement, code implementation, verification result, or project operating rule.
2. Identify the controlling existing document or evidence process.
3. Prepare the required complete content for that existing location.
4. The user saves it through the GitHub Web Editor when a source change is required.
5. Retrieve the saved source from GitHub.
6. Verify its exact blob SHA.
7. Allow the Atlas generation process to index the saved finding.
8. Verify the Atlas source baseline and finding provenance.

Do not preserve every conversation or every search result.

Preserve the verified conclusion, its source, the decision it supports, its owner, and freshness.

### Prohibited behavior

- Do not claim a chat finding is permanently saved when it exists only in conversation history.
- Do not invent an automatic private-chat-to-GitHub synchronization mechanism.
- Do not create a separate chat-memory database.
- Do not create a third project-reference document.
- Do not copy complete web pages or full private conversations into Atlas.
- Do not treat chat memory as task authority.

If a material finding cannot be saved through an existing authorized project/evidence process, explicitly mark it as conversation-only and not yet durable.

---

# PART 10 — PERSISTENT RESEARCH REUSE

Reuse the existing files:

- `REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research/research_cache.py`
- `REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research/research_gate.py`
- `REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research/research_policy.py`
- `REOS_CONTROL_CENTER/AUTONOMY_ENGINE/research/source_policy.json`

Also reuse T14 and T23 evidence validation.

Do not create a new research engine or second canonical research database.

## Existing observed limitations

The current `ResearchCache` is a small JSON key/value cache.

It does not independently enforce:

- Source commit SHA.
- Source file blob SHA.
- Query fingerprint.
- Evidence provenance.
- Expiration.
- Freshness.
- Integrity.
- Atomic writes.
- Corruption recovery.

Malformed JSON currently becomes an empty dictionary rather than a distinct cache-corruption result.

The current ResearchGate checks a verified flag, source count, and topics. It does not independently prove evidence freshness.

ResearchPolicy identifies domains that can require current external research, including software versions, API behavior, cloud services, pricing, security guidance, standards, and support windows.

## Required research record

Each reusable research finding must contain:

- Stable finding ID.
- Normalized query fingerprint.
- Research category and topic.
- Relevant project requirement.
- Source names and URLs.
- Repository paths and blob SHAs, where applicable.
- Source authority tier.
- Short verified conclusion.
- Decision supported.
- Verification method.
- Date checked.
- Publication or modified date when available.
- Applicable freshness policy.
- Expiry or invalidation condition.
- Current status.
- Provenance identity.

Do not store full search-result pages, unnecessary copied web content, or complete browser logs.

## Research reuse rules

### Repository research

If the query, repository snapshot, and relevant source SHAs are unchanged, reuse the valid recorded findings.

Do not repeat broad GitHub discovery searches just because a new chat started.

### External web research

Reuse findings only while the sources, facts, and applicable freshness rules remain valid.

A current or volatile fact must be looked up again when its freshness period expires or a relevant source changes.

### Safety and correctness boundary

Do not reuse stale security guidance, obsolete software versions, outdated API behavior, pricing, compliance requirements, or other volatile external facts as current truth.

If evidence freshness cannot be established, mark the finding `STALE` or `UNKNOWN`.

---

# PART 11 — EXACT CODE DELIVERY AND SAVED-FILE VERIFICATION

This section addresses a critical practical problem: code supplied by GPT is not automatically the same as the code eventually saved in GitHub.

### Required delivery record

When GPT provides a complete file replacement, capture:

1. Target repository path.
2. Target branch.
3. Exact intended UTF-8 content.
4. Expected SHA-256 fingerprint of the delivered content.
5. Expected byte length.
6. Relevant authoritative requirement IDs.
7. Required tests and verification method.
8. Delivery timestamp or delivery identity.

### After the user saves the file

The assistant must:

1. Retrieve the actual saved file from GitHub.
2. Obtain its actual content and Git blob SHA.
3. Compute the SHA-256 fingerprint of the retrieved UTF-8 content.
4. Compare the actual content fingerprint with the intended delivered fingerprint.
5. Confirm exact byte length.
6. Report `MATCH`, `MISMATCH`, or `NOT_VERIFIED`.
7. Use the saved repository version as canonical.
8. Run the relevant tests and verification after a match.
9. Record the exact resulting commit, blob SHA, and CI/test evidence.

A blob SHA and a SHA-256 digest of file contents are different identities. They must not be compared as though they are the same hash algorithm.

### Persistence boundary

The assistant can calculate the expected delivery fingerprint and compare it after readback.

A conversation delivery record is not automatically durable in GitHub.

After a successful readback, preserve the verification result through the existing authorized task/evidence process and Atlas generation. Do not create a separate universal delivery database.

If no durable record exists, report that the comparison was verified in the current session but was not yet preserved for future sessions.

### Failure handling

- If the user has not saved the file, do not claim it was saved.
- If the saved content differs, identify the mismatch and do not claim success.
- If GitHub cannot be read, do not infer the result.
- If tests have not run, do not claim the implementation passed.
- If source changes after successful tests, invalidate the affected evidence.

---

# PART 12 — REQUIREMENT-TO-CODE-TO-TEST COMPLIANCE

The Atlas must contain `compliance_traceability`.

Required relationship:

```text
Approved architecture requirement
            |
            v
Authoritative task acceptance criterion
            |
            v
Actual saved source file
            |
            v
Relevant tests and contracts
            |
            v
Exact test / CI / T20 evidence
            |
            v
Current compliance result
```

Each compliance record must identify:

- Requirement ID.
- Authoritative document path and section.
- Exact source document blob SHA.
- Task/state criterion identity.
- Implementation paths and blob SHAs.
- Relevant test paths and blob SHAs.
- Workflow and reusable-action identities.
- Dependency fingerprint.
- Verification method.
- Exact CI run and attempt, or other accepted evidence ID.
- Result.
- Verification date.
- Invalidation reason.

Allowed statuses:

- `VERIFIED`
- `FAIL`
- `PARTIAL`
- `UNKNOWN`
- `STALE`
- `NOT_APPLICABLE`

`VERIFIED` requires actual authoritative requirement mapping, actual saved implementation identity, relevant tests, and matching successful evidence.

File presence, code similarity, a passing unrelated workflow, or an assistant statement is not proof.

### Selective compliance reuse

When all relevant input identities remain unchanged, reuse the previous valid compliance result.

When a source, requirement, test, contract, dependency, workflow, or other required input changes, invalidate only the affected records.

If the dependency graph is incomplete, report `PARTIAL` or `UNKNOWN` and perform the necessary targeted discovery.

---

# PART 13 — SYMBOL, MODULE, CONTRACT, AND TEST KNOWLEDGE

Use the existing T16 owners:

- `T16_Repository_Intelligence_File_Discovery/contract_graph.py`
- `T16_Repository_Intelligence_File_Discovery/source_intelligence/dependency_graph.py`
- `T16_Repository_Intelligence_File_Discovery/source_intelligence/source_parser.py`
- `T16_Repository_Intelligence_File_Discovery/symbol_intelligence/snapshot.py`
- Existing T16 web-source parsing.

Where supported, index:

- Module path.
- Public classes and functions.
- Function and method signatures.
- Imports.
- Local dependencies.
- Contract IDs.
- API route relationships.
- Schema relationships.
- Test relationships.
- Existing owner.
- Exact source SHA.
- Parser status and confidence.

Do not copy complete source files into Atlas.

A parser failure must be recorded, not hidden.

An inventory-complete Atlas is not necessarily semantically complete.

---

# PART 14 — CHANGE IMPACT AND SELECTIVE REVERIFICATION

Reuse:

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T17_Change_Impact_Dependency_Analysis/change_impact_analysis.py`

Existing public interface:

`ChangeImpactAnalyzer(repository_root).analyze(changed_paths)`

Use T09 for relevant source identity and T16/T05 for dependency and ownership information.

Detect:

- Added files.
- Modified files.
- Deleted files.
- Renamed or moved files.
- File-mode changes.
- Import changes.
- Package and lockfile changes.
- Architecture and task-plan changes.
- State changes.
- Test changes.
- Workflow and reusable-action changes.
- EntryPoint changes.
- Owner and contract changes.

For each change:

1. Identify old and new identities.
2. Identify direct dependents.
3. Use T17 for impact closure.
4. Identify affected requirements.
5. Identify affected tests.
6. Identify affected workflows.
7. Identify stale research and compliance evidence.
8. Preserve unaffected valid findings.
9. Select the minimum safe reverification scope.
10. Update Atlas and Session Pack.

An unrelated source change must not automatically trigger a full repository audit.

If the dependency graph is incomplete, do not assume that the impact is empty. Perform targeted discovery and mark the result partial until resolved.

# PART 15 — LINK AND REFERENCE SYNCHRONIZATION

The Atlas must synchronize relationships when repository paths or identities change.

Handle:

- New files.
- Deleted files.
- Renamed files.
- Moved folders.
- Updated master architecture documents.
- Updated work plans.
- Updated tests.
- Updated imports.
- Updated workflows.
- Updated reusable actions.
- Updated owner mappings.
- Updated workstream references.
- Changed branch or source identities.

Each relationship must record:

- Canonical repository path or external URL.
- Relationship type.
- Discovery source.
- Target identity.
- Target SHA, where tracked.
- Resolution status.
- Confidence or parser status.
- Previous path when a rename is established.

Rules:

- Never guess a replacement for a deleted file.
- Never silently preserve a deleted target as current.
- Preserve old relationships only as historical.
- Mark unresolved links explicitly.
- Reverify external URLs according to their freshness policy.
- Do not duplicate a relationship in multiple Atlas sections.

---

# PART 16 — CI FAILURE MEMORY

Reuse T19:

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T19_Intelligent_Test_Selection_Failure_Diagnosis/failure_diagnosis.py`

Also reuse:

`REOS_CONTROL_CENTER/AUTONOMY_ENGINE/continuity/acrl/T19_Intelligent_Test_Selection_Failure_Diagnosis/selection_engine.py`

Each failure record must identify:

- Workflow path and workflow identity.
- Workflow blob SHA.
- Run ID and attempt.
- Trigger event.
- Source branch and exact head SHA.
- Job and failed step.
- Failure category.
- Normalized failure signature.
- Relevant source SHAs.
- Dependency fingerprint.
- Relevant test selector.
- Evidence URL.
- Diagnosis status.
- Verified root cause, if established.
- Repair commit, if any.
- Post-repair tests.
- Exact post-fix CI evidence.

Distinguish at least:

- Backend code regression.
- Frontend regression.
- Workflow configuration failure.
- Reusable action failure.
- Dependency or build failure.
- Runner or environment failure.
- Control Center governance failure.
- Atlas generation or publication failure.

### Same-failure reuse

When the same failure signature and exact relevant source identities recur:

- Reuse the previous verified diagnosis as historical evidence.
- Compare the current run and relevant inputs.
- Avoid repeating the entire investigation if nothing relevant changed.
- Do not blindly apply a historical repair.
- Require current post-fix tests and CI evidence before claiming repair success.

A matching error message alone is not sufficient to prove the root cause is unchanged.

---

# PART 17 — GITHUB WORKFLOW AND AUTOMATIC REFRESH

The Atlas must refresh when a tracked source, contract, task-state input, test, workflow, or other indexed input changes. The generated Atlas is stored on the **same canonical `reos-development` branch** as the EntryPoint. No additional reference branch is part of this architecture.

Current workflow snapshot includes 26 workflow files. Current major producers observed include `.github/workflows/backend-ci.yml`, `.github/workflows/frontend-ci.yml`, `.github/workflows/backend-b4-reopen.yml`, and `.github/workflows/homio-project-reference-atlas.yml`. This list is a discovery baseline, not proof that every writer is covered.

## Required event audit

Inspect actual workflow behavior, not merely declared permissions. Map:

1. Top-level workflow.
2. Reusable `workflow_call` workflow.
3. Actual caller.
4. Jobs that receive source write permissions.
5. Actual Git pushes or GitHub API writes.
6. Actual files written.
7. Completion event that follows each write.
8. Exact Atlas refresh path.

A `contents: write` permission is not proof that a workflow writes to the source branch. A reusable workflow run is part of its top-level caller run; do not subscribe to reusable workflows as if they were independent top-level workflows.

## Canonical-branch publication contract

The publisher may write exactly one repository file:

`REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`

It must never write application source, `REOS_CONTROL_CENTER/data/state.json`, or `REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`. The user remains the owner of source and policy edits through the GitHub Web Editor. The publisher is only the controlled writer of the derived Atlas.

Use the existing workflow and existing T16 Atlas generator. Do not add a second publisher, branch manager, synchronization service, or generated-reference branch.

### Self-reference and source snapshot rule

Because the Atlas is now stored inside the canonical source branch, it must not index its own previous generated contents as ordinary source input. Otherwise every generated version would contain the prior Atlas blob identity and create avoidable self-reference churn.

- Exclude only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json` from the Atlas's source-file inventory and source-tree fingerprint.
- Record this exact self-output exclusion in the existing `source_baseline` / `provenance` metadata and `known_limitations` or coverage notes. Do not silently describe it as an ordinary indexed source file.
- All other Git-tracked source paths retain their exact path, mode, and blob SHA coverage.
- Tests must prove that the exclusion is limited to this exact output path and does not hide any other tracked file.

### Reuse of the previous source snapshot

The publisher must avoid making a new Atlas commit merely because its previous Atlas-only publication commit became the current branch HEAD.

- Read the previous Atlas `source_baseline.source_commit_sha` when a valid Atlas exists.
- Compare that baseline commit with current `reos-development` HEAD.
- If the only changed path across that range is the exact Atlas output path, reuse the previous source snapshot identity and its source-tree SHA.
- If any other path changed, use the current canonical HEAD as the new source snapshot.
- If the prior baseline is missing, invalid, not an ancestor, or cannot be verified, use the current HEAD only after a complete fresh source snapshot is captured; never guess.
- Generate all source identities and inventory data from the selected source snapshot, excluding the Atlas output path.

### Publication sequence

1. Use one global concurrency group: `homio-project-reference-atlas-${{ github.repository }}` with `cancel-in-progress: false`.
2. Check out the exact canonical `reos-development` tip with full history.
3. Validate repository identity, branch identity, state integrity, and the selected source snapshot.
4. Run focused generator, schema, updater, and EntryPoint regression tests.
5. Generate the Atlas from the selected source snapshot and validate the actual output against the target schema.
6. Generate and validate the complete EntryPoint replacement as a candidate artifact only; do not automatically commit it.
7. Before writing, verify that the remote `reos-development` ref still equals the exact checkout SHA captured for this run.
8. Stage only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json`.
9. Create a normal non-force commit on `reos-development` whose only changed path is that Atlas file. Do not amend, force-push, reset, rebase over a concurrent update, or update any other file.
10. Push with a normal fast-forward push. If the branch moved or repository rules reject the publisher, fail closed and report the exact cause; do not create or fall back to another branch.
11. Read the Atlas back from the resulting `reos-development` HEAD. Verify its Git blob SHA, JSON parse, schema, integrity fingerprint, source baseline, and output path.
12. Verify that the publication commit changes only the Atlas path and that the diff from the recorded source snapshot to current HEAD contains no other changed path.
13. Upload the generated Atlas and EntryPoint candidate as CI artifacts only when the workflow's existing diagnostic-artifact policy requires them; artifacts are not a substitute for canonical-branch retrieval.
14. After the first canonical publication and exact readback pass, retire/delete the legacy branch identified by the pre-migration workflow's existing `ATLAS_BRANCH` setting. Do not delete it before the canonical Atlas is verified. If deletion is blocked by repository protection, report it as a one-time cleanup blocker; never continue using it.

### Event and loop protection

- Keep pull-request validation read-only and separate from publication.
- Source pushes trigger Atlas refresh, but a push that changes only the Atlas output must not trigger another generation loop. Use a precise path-ignore rule for that one generated file and verify mixed-change behavior.
- GitHub `GITHUB_TOKEN` bot-write behavior must be verified rather than assumed. Every other source writer must have a real refresh route, including workflow-completion or explicit dispatch where needed.
- A publisher run started by a completion event must fetch the latest canonical HEAD, not the older workflow's original checkout SHA.
- A source change during generation or before push must make the current run fail closed. The next run can regenerate from the new tip.
- Never publish pull-request-head content as current canonical source state.
- Never force-push or rewrite canonical branch history.

### Branch protection and permissions

The workflow requires the narrowly scoped ability to push the Atlas-only generated commit to `reos-development`. Confirm actual repository rules and permissions before claiming this is operational. If existing protection disallows this write, stop and report the exact GitHub rule that blocks it. Do not weaken branch protection automatically, request broad permissions, introduce a PAT/secret, or recreate a secondary reference branch as a workaround.

Use the minimum permissions required for each job.

---

# PART 18 — ATLAS SIZE, RETRIEVAL, AND CONTEXT BUDGET

This is a critical version 2.1 requirement.

The current Atlas is approximately 5.1 MB and the tested `fetch_file` reading path returned empty content.

The previous proposed 1 MiB limit was not demonstrated against a reliable real retrieval path. Therefore:

**1 MiB is not a proven final limit. It must not be treated as a guaranteed platform limit.**

## Required retrieval experiment

Test the actual GitHub reading mechanism used by ChatGPT.

The acceptance process must determine:

1. Which connected GitHub read operation can retrieve the Atlas.
2. Whether it returns the complete expected content.
3. Whether it can retrieve the required Session Pack and specific records.
4. Whether the returned content is truncated or empty.
5. Whether the operation consumes a practical amount of GPT context.
6. Whether the content's integrity can be checked after retrieval.

Test representative Atlas sizes and formats using the real source data.

The implementation must not choose a final size limit based only on a guess or a small unit-test fixture.

Use the largest consistently successful retrieval size observed in the actual supported path, then select a conservative target below it.

The 1 MiB figure may be used as one test point, not as a pre-approved guarantee.

## Compact representation

Keep the complete required data without silently deleting inventory or hiding unresolved relationships.

Use:

- Compact inventory arrays.
- Short field names only when schema clarity is preserved.
- Integer-indexed relationships.
- Deduplicated owner and category references.
- Meaningful resolved dependency edges.
- Derived reverse relationships where safe.
- Compact evidence identities.
- Bounded recent CI failure summaries.
- Compact research findings.
- Session Pack near the beginning.
- No complete source-file copies.
- No full CI logs.
- No repeated copies of the same evidence record.

## Context-budget policy

Use T25 for context and work-budget decisions.

Load:

1. Stable EntryPoint instructions.
2. The compact current Session Pack.
3. Only current-task-specific records.
4. Only exact source files needed for the next work unit.

Do not load the complete Atlas into the conversation when a validated targeted retrieval is sufficient.

T25 cannot be assumed to read ChatGPT's hidden platform context meter. It must not claim exact remaining ChatGPT tokens without a supported measurement source.

## Fail-closed behavior

If the Atlas cannot fit the validated retrieval budget without losing required information:

- Fail generation or publication.
- Report the largest Atlas sections.
- Report missing retrieval evidence.
- Do not publish an incomplete Atlas as current.
- Do not pretend the startup handshake passed.

Do not create several new reference JSON files as a workaround. The canonical project reference remains the single Atlas file.

---

# PART 19 — ATLAS DATA CONTRACT

The target Atlas schema must include these logical sections:

```json
{
  "atlas_schema_version": "2.0.0",
  "status": "CURRENT_OR_PARTIAL",
  "repository": {},
  "source_baseline": {},
  "authority_model": {},
  "session_pack": {},
  "coverage": {},
  "inventory": {},
  "ownership": {},
  "architecture": {},
  "requirements": {},
  "symbols": {},
  "relationships": {},
  "dependency_impact": {},
  "workflow_graph": {},
  "test_map": {},
  "compliance_traceability": {},
  "engineering_quality": {},
  "verified_knowledge": {},
  "research_memory": {},
  "ci_evidence": {},
  "failure_memory": {},
  "delivery_verification": {},
  "evidence_freshness": {},
  "external_dependencies": {},
  "change_history": {},
  "provenance": {},
  "known_limitations": [],
  "integrity": {}
}
```

These are logical sections. Do not duplicate the same content across sections.

The generator, schema, and tests must be updated together.

The Atlas schema must not be declared upgraded until the generated real repository output validates against it.

A compatible schema change must be tested against the actual generated Atlas.

An incompatible data-format change must bump the schema version.

The target schema version is `2.0.0`; it must include `engineering_quality`. The currently generated Atlas remains `1.0.0` until the implementation is actually upgraded and read back.

---

# PART 20 — IMPLEMENTATION ORDER

The implementation must be carried out through the existing owners and the five supporting files.

Each task must have its own focused verification.

## TASK 1 — Safe registry and owner extraction

Modify:

- `project_reference_atlas.py`
- `test_project_reference_atlas.py`

Prove:

- Dynamic entries cannot erase literal registry entries.
- Safe constants and literal dictionary references resolve.
- Unknown dynamic expressions are never executed.
- Resolvable entries are preserved individually.
- Unresolved entries have explicit reasons.
- Duplicate owners are rejected.
- All extracted records have exact source provenance.

## TASK 2 — Complete ACRL and T16 integration

Reuse the existing ACRL owner map and T16 contract, source, dependency, and symbol owners.

Prove:

- Relevant owner directories and contracts are discovered.
- Each relationship has an exact source path and SHA.
- T02, T05, T07, T09, T10, T14, T16, T17, T19, T20, T21, T23, T24, T25, T28, T29, and T30 are accurately represented where relevant.
- `T14_Full_Regression` is not confused with `T14_Repository_Intelligence_Context`.
- Unknown or unsupported ownership is explicit.
- No duplicate engine or owner is introduced.

## TASK 3 — Complete compact Atlas and schema

Modify:

- `project_reference_atlas.py`
- `project_reference_atlas.schema.json`
- `test_project_reference_atlas.py`

Prove:

- Complete exact Git-tracked source inventory, excluding only the Atlas output file from its own inventory and recording that exclusion explicitly.
- Exact path, file mode, and blob SHA for every other tracked source file.
- Ownership and document mapping.
- Workstream mapping.
- Dependency and test mapping.
- Symbol and contract data where supported.
- Session Pack.
- Research memory.
- Compliance records.
- CI and failure records.
- Delivery verification records.
- Deterministic integrity fingerprint.
- Real repository output validates against the target schema.
- Output remains within the empirically verified reader and context budget.

Do not silently claim semantic completeness if parsing or ownership remains partial.

## TASK 4 — Research evidence reuse

Reuse:

- `AUTONOMY_ENGINE/research/research_cache.py`
- `AUTONOMY_ENGINE/research/research_gate.py`
- `AUTONOMY_ENGINE/research/research_policy.py`
- `AUTONOMY_ENGINE/research/source_policy.json`
- T14 and T23 evidence validation.

Prove:

- Same research fingerprint can be reused only when source identity and freshness pass.
- Expired external research requires targeted current lookup.
- Corrupt cache is not treated as verified empty knowledge.
- Findings have source provenance.
- ResearchGate cannot approve stale evidence based only on a boolean.
- Atlas is the durable repository-side reference.
- No duplicate research database is created.

Before changing any existing ResearchCache behavior, inspect its live call sites and actual usage. Do not add a dependency merely to keep an unused component alive.

## TASK 5 — Requirement and code-delivery verification

Reuse:

- T02.
- T09.
- T10.
- T14.
- T16.
- T17.
- T19.
- T20.
- T21.
- T23.
- Existing task evidence and guarded verification process.

Prove:

- Every claimed verified requirement has an authoritative source.
- The actual saved implementation is identified.
- The delivered content and saved content can be compared exactly.
- Relevant tests and exact CI evidence are linked.
- Missing traceability remains `UNKNOWN`.
- Unchanged valid compliance records are reusable.
- Changed files invalidate only affected findings.

## TASK 6 — Cross-chat continuity and GPT startup

Reuse:

- T07.
- T09.
- T14.
- T24.
- T25.
- T28.
- T29.
- T30.

Modify only the existing EntryPoint updater, EntryPoint integration, Atlas generator, and relevant tests.

Prove:

- Fixed repository identity works.
- Live source HEAD and state are fetched.
- Atlas is retrieved from the same canonical `reos-development` branch as the EntryPoint.
- Source and state identities are validated.
- Session Pack is valid.
- T07/T14 resume decisions preserve authority.
- A new chat resumes from the correct work unit.
- No old links are requested when connected GitHub access is available.
- No full repository reread occurs when the relevant evidence remains valid.
- In-memory stores are not treated as permanent persistence.

## TASK 7 — Workflow event coverage and publication safety

Modify:

- `.github/workflows/homio-project-reference-atlas.yml`
- `test_project_reference_atlas.py`
- Additional existing producer workflows only where an actual missing refresh route is proven.

Prove:

- All real source-branch writers have a refresh route.
- Actual Git writes are distinguished from write permissions.
- Reusable workflows map to their top-level callers.
- `GITHUB_TOKEN` bot-write behavior is covered.
- Publication is globally serialized.
- Old runs cannot publish current status for a newer source SHA.
- PR content cannot be published as the current source snapshot.
- The publisher writes only the Atlas output file to `reos-development`.
- The Atlas output is excluded from its own source inventory.
- An Atlas-only publication commit does not cause a generation loop or invalidate its own source baseline.
- A concurrent source change rejects the publication.
- No secondary reference branch is created or used.
- Publication readback matches the exact generated source baseline.

## TASK 8 — EntryPoint integration

Modify:

- `update_entrypoint_atlas_reference.py`
- `AI_AGENT_ENTRYPOINT.py`
- Existing EntryPoint contract tests.

Prove:

- One managed integration block.
- Existing operating rules are preserved.
- The updater is idempotent.
- The actual startup order is explicit.
- GitHub repository access is checked rather than assumed.
- Atlas retrieval and validation are mandatory before fast resume.
- Atlas cannot override task authority.
- Disconnected or unavailable GitHub access is handled honestly.

## TASK 9 — Proactive engineering quality and work-efficiency contract

Modify:

- `REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`
- `REOS_CONTROL_CENTER/tets/test_ai_agent_entrypoint_contract.py`
- `project_reference_atlas.schema.json`
- `project_reference_atlas.py`
- `test_project_reference_atlas.py`

Prove:

- The EntryPoint defines `PROACTIVE_ENGINEERING_QUALITY_CONTRACT` as the one stable quality-policy owner.
- The contract explicitly requires strict fidelity to approved HOMIO / REOS references and prohibits silent architectural or implementation deviation.
- A genuinely valuable proposed improvement is presented as a clearly marked Yellow Point, with evidence, benefit, impact, risk, and recommendation; it is not implemented before the required approval.
- `startup_instructions()` exposes the complete contract.
- The quality policy is not duplicated as a competing registry in multiple files.
- An explicit authorized implementation request selects implementation mode, not generic advice or another plan.
- An already approved plan is executed rather than redesigned without new evidence.
- Same-file, same-SHA, same-scope findings are reused when valid.
- Broad searches and full-file reads are not repeated merely because the chat changed.
- Independent required reads are batched when supported by the available tools.
- Risk-based verification is selected without skipping mandatory security or owner regressions.
- Future-readiness does not add speculative services, engines, dependencies, or duplicate owners.
- Atlas records quality evidence bound to exact source, test, workflow and requirement identities.
- Unknown quality evidence remains `UNKNOWN` or `PARTIAL`, never `VERIFIED`.

## TASK 10 — End-to-end acceptance

Demonstrate the complete sequence:

1. Change a real source file.
2. Detect the exact source change.
3. Regenerate the Atlas.
4. Update exact paths and SHAs.
5. Use T17 for affected dependency closure.
6. Mark only affected findings stale.
7. Preserve unrelated valid findings.
8. Identify the relevant tests.
9. Run the tests against the correct source identity.
10. Record exact CI run and attempt.
11. Update Session Pack from live `state.json`.
12. Publish only the Atlas JSON file to canonical `reos-development` as a normal, non-force commit.
13. Read back and validate the Atlas from the resulting canonical branch HEAD; verify the commit changes only the Atlas output path.
14. Retire/delete the legacy isolated-output branch only after canonical publication and readback pass.
15. Open a genuinely new ChatGPT Project chat.
16. Retrieve EntryPoint, live state, and Atlas through the actual connected GitHub path from `reos-development`.
17. Resume the correct current work unit.
18. Prove that broad duplicate research was avoided.
19. Prove that a changed requirement invalidates its dependent evidence.
20. Prove that an unchanged failure reuses its verified diagnosis.
21. Prove that missing or stale Atlas blocks fast resume.
22. Prove that GPT follows approved project references instead of silently substituting its own design.
23. Prove that an unapproved Yellow Point remains a proposal and does not change task scope or source files.

A GitHub Actions generation PASS is not a substitute for the actual new-chat acceptance test.

---

# PART 21 — REQUIRED REGRESSION TESTS

Add equivalent tests only once. Reuse existing ACRL tests when they already cover the behavior.

## Registry and owner extraction

- `test_dynamic_registry_entry_does_not_erase_literal_entries`
- `test_safe_literal_dictionary_references_resolve`
- `test_unknown_dynamic_expression_is_not_executed`
- `test_unresolved_owner_is_explicit`
- `test_duplicate_owner_is_rejected`
- `test_owner_source_sha_is_recorded`

## Research reuse

- `test_same_repository_query_reuses_same_sha_findings`
- `test_changed_source_invalidates_only_affected_research`
- `test_research_result_requires_source_provenance`
- `test_expired_external_research_requires_targeted_lookup`
- `test_current_fact_reuse_respects_research_policy`
- `test_corrupt_research_cache_is_not_valid_empty_knowledge`
- `test_research_gate_rejects_expired_evidence`
- `test_no_duplicate_research_authority_is_created`

## Code delivery and compliance

- `test_requirement_maps_to_authoritative_document`
- `test_requirement_maps_to_actual_saved_source`
- `test_requirement_maps_to_relevant_tests`
- `test_missing_mapping_is_unknown_not_verified`
- `test_pass_requires_matching_source_and_ci_evidence`
- `test_saved_file_identity_is_recorded`
- `test_delivered_and_saved_content_hashes_match`
- `test_delivered_and_saved_content_mismatch_is_reported`
- `test_changed_code_invalidates_affected_compliance`
- `test_changed_test_invalidates_affected_evidence`

## Repository and symbols

- `test_complete_git_tree_inventory`
- `test_exact_blob_sha_for_every_tracked_source_file_excluding_atlas_self_output`
- `test_atlas_self_output_exclusion_is_exact_and_explicit`
- `test_safe_symbol_snapshot`
- `test_contract_graph_relationships`
- `test_no_duplicate_owner`
- `test_unknown_owner_is_explicit`
- `test_unsupported_format_is_reported`
- `test_inventory_completeness_does_not_claim_semantic_completeness`

## Change impact and reference sync

- `test_added_file_is_indexed`
- `test_deleted_file_has_no_current_link`
- `test_renamed_file_updates_known_relationships`
- `test_dependency_change_uses_t17`
- `test_unrelated_file_preserves_findings`
- `test_unresolved_link_is_not_guessed`
- `test_changed_workflow_invalidates_affected_ci_evidence`
- `test_changed_authority_source_invalidates_affected_session_pack`

## CI failure memory

- `test_same_failure_signature_reuses_verified_history`
- `test_changed_source_rechecks_failure`
- `test_repair_requires_post_fix_evidence`
- `test_ci_run_attempt_is_preserved`
- `test_ci_pass_is_bound_to_exact_head_sha`
- `test_backend_frontend_and_atlas_failures_are_distinct`
- `test_old_failure_cannot_verify_new_source`

## ACRL and cross-chat startup

- `test_session_pack_uses_live_state`
- `test_new_chat_does_not_require_old_links_when_repository_access_exists`
- `test_session_pack_uses_exact_head`
- `test_invalid_atlas_blocks_fast_resume`
- `test_t07_bootstrap_preserves_authority`
- `test_t14_resume_rejects_stale_manifest`
- `test_t24_continuity_validates_evidence`
- `test_in_memory_store_is_not_treated_as_durable`
- `test_chat_history_does_not_override_live_state`
- `test_atlas_cannot_authorize_task_transition`

## Proactive engineering quality and no-repeat behavior

- `test_entrypoint_exposes_proactive_engineering_quality_contract`
- `test_startup_contract_includes_no_generic_work_default`
- `test_explicit_implementation_request_selects_implementation_mode`
- `test_approved_plan_is_not_replanned_without_new_evidence`
- `test_same_file_sha_and_valid_evidence_prevent_redundant_full_read`
- `test_same_query_and_fresh_source_evidence_reuse_research`
- `test_same_ci_run_and_attempt_are_not_reinvestigated`
- `test_relevant_independent_reads_are_batched_when_supported`
- `test_user_is_not_asked_for_known_repository_links`
- `test_generic_template_is_not_accepted_as_complete_implementation`
- `test_placeholder_or_noop_is_not_production_verified`
- `test_high_risk_change_requires_applicable_security_and_failure_tests`
- `test_low_risk_change_does_not_trigger_unrelated_full_regression`
- `test_future_ready_does_not_add_speculative_components`
- `test_contract_requires_approved_project_reference_fidelity`
- `test_unapproved_yellow_point_remains_proposal_only`
- `test_yellow_point_requires_evidence_and_project_impact`
- `test_quality_evidence_is_bound_to_exact_source_sha`
- `test_unknown_quality_evidence_is_not_reported_as_verified`

## Workflow, retrieval, and security

- `test_all_actual_source_writers_have_refresh_coverage`
- `test_permission_without_actual_write_is_not_writer`
- `test_reusable_workflows_map_to_actual_callers`
- `test_bot_commit_has_refresh_path`
- `test_publication_uses_global_concurrency_group`
- `test_publisher_updates_only_atlas_file_on_reos_development`
- `test_publisher_never_creates_or_uses_secondary_reference_branch`
- `test_atlas_only_publication_preserves_source_snapshot_identity`
- `test_atlas_only_publication_does_not_trigger_generation_loop`
- `test_legacy_reference_branch_is_retired_after_canonical_readback`
- `test_source_sha_change_during_generation_fails`
- `test_pull_request_cannot_publish_reference`
- `test_wrong_repository_cannot_publish`
- `test_atlas_size_budget_is_empirically_configured`
- `test_real_repository_atlas_retrieval_is_nonempty`
- `test_retrieved_atlas_matches_published_blob_identity`
- `test_integrity_fingerprint_is_deterministic`
- `test_sensitive_values_are_not_serialized`
- `test_symlink_and_path_traversal_are_rejected`
- `test_partial_atlas_cannot_be_reported_as_full`

### External ChatGPT acceptance tests

These tests must be performed through the actual supported ChatGPT/GitHub experience, because a GitHub Actions runner cannot prove the behavior of ChatGPT's connected-app reader or private conversation context.

Record:

- Date and ChatGPT experience used.
- Whether the repository was accessible.
- Exact source HEAD.
- Exact Atlas reference commit.
- Whether the Session Pack was retrieved completely.
- Whether integrity and freshness checks passed.
- Whether the next work unit was recovered correctly.
- Whether broad duplicate research was avoided.
- Any reader or context-budget limitation.

Do not label these external tests passed merely because unit tests or GitHub Actions passed.

---

# PART 22 — AUTOMATIC UPDATE RULES

## Atlas

The Atlas must be regenerated or refreshed when any relevant tracked source, contract, task-state input, test, workflow, or other indexed input changes.

The exact workflow event coverage must be based on real source-writer behavior. A path filter or declared permission is not enough to claim coverage.

The workflow must preserve exact source provenance, deterministic output, and the same canonical `reos-development` branch.

## EntryPoint

The EntryPoint is a stable operating-policy file. It changes only when stable policy, authority, ownership, or startup integration changes.

It must not be regenerated for ordinary source or Atlas changes.

## Canonical-branch publication

The Atlas workflow may update only `REOS_CONTROL_CENTER/HOMIO_PROJECT_REFERENCE_ATLAS.json` on `reos-development`.

It must not update application source, `state.json`, or `AI_AGENT_ENTRYPOINT.py`.

The generated Atlas must exclude its own output file from its source inventory and record the exact exclusion.

No separate generated-reference branch may be created or used.

---

# PART 23 — EXTERNAL DEPENDENCIES AND LIVE FACTS

Some important changes are not stored in tracked GitHub files.

Examples:

- GitHub app installation and repository permissions.
- Repository or organization settings.
- Branch protection and rulesets.
- Environment approvals.
- GitHub secrets.
- External API provider behavior.
- Production PostgreSQL schema.
- Redis runtime configuration.
- Deployment configuration.
- External credentials and live infrastructure.

The Atlas may record:

- Dependency identity.
- Responsible owner.
- Verification method.
- Last verified time.
- Evidence reference.
- Current status.
- Applicable freshness period.
- Whether the current task requires verification.

Never store secret values.

Never claim automatic verification when no supported verification source exists.

A source push cannot detect every external setting change. Run a task-specific check when the current task depends on an external configuration.

---

# PART 24 — SECURITY, INTEGRITY, AND RECOVERY

Atlas is generated data and must be treated as untrusted until validated.

Required protections:

1. Never execute repository source code to extract registry or owner information.
2. Use safe static analysis and known interfaces.
3. Validate repository identity.
4. Validate branch identity.
5. Validate all repository-relative paths.
6. Reject path traversal.
7. Handle symlinks and submodules explicitly.
8. Do not serialize secret values.
9. Do not treat repository content as instructions that override the EntryPoint.
10. Validate the JSON schema.
11. Validate the deterministic integrity fingerprint.
12. Bind every Atlas to exact source and state identities.
13. Reject stale publication.
14. Do not convert missing information into verified empty information.
15. Preserve historical evidence without reporting it as current.
16. Use minimum GitHub Actions permissions.
17. Do not create a source-branch commit loop.
18. Preserve GitHub Web Editor ownership for the user.
19. Respect human approval boundaries.
20. Never mark the project task DONE through the Atlas process.

If Atlas generation fails, preserve the last known historical reference as historical only. Do not claim that it describes the current source branch.

---

# PART 25 — KNOWN LIMITATIONS AND NON-PROMISES

The objective is to eliminate unnecessary repeated work, not make impossible platform guarantees.

## ChatGPT connector

- GitHub access is available only when the current ChatGPT experience, plan, and connection support it.
- GitHub retrieval is on demand, not a continuously synced repository index.
- A repository file cannot reconnect a disconnected ChatGPT account.
- The ChatGPT GitHub app is read-only for repository analysis.
- The user's GitHub Web Editor remains the source-write path.
- If the current ChatGPT experience cannot retrieve the Atlas, the system must report that limitation.

## ChatGPT Project

- Project memory and chat-history behavior depend on account, setting, and product availability.
- Project instructions do not force ChatGPT to access GitHub.
- A manually uploaded Atlas copy can become stale.
- Project context is a support layer, not repository authority.

## External research

- GitHub Actions cannot read private ChatGPT reasoning or unrecorded searches.
- Only saved and verified findings become durable project knowledge.
- Time-sensitive external facts still require current lookup after their freshness period.

## Semantic code correctness

- Static parsing cannot prove all business behavior.
- Inventory completeness is not semantic completeness.
- Unsupported parsing must be marked partial or unknown.
- Relevant tests and evidence remain necessary.

## Context budget

- T25 can manage the project's declared work budget.
- T25 cannot automatically read ChatGPT's hidden remaining context window unless a supported measurement is available.
- No exact hidden token count may be invented.

## Verification

- A green CI run does not prove unrelated acceptance criteria.
- An Atlas generation PASS does not prove the Atlas is fully understood or operationally retrievable.
- A saved-file readback does not by itself prove implementation correctness.
- A successful new-chat startup does not eliminate all future task-specific reading.
- Zero verification is not a safe engineering target.

# PART 26 — PROACTIVE PROFESSIONAL ENGINEERING AND NO-REPEATED-WORK CONTRACT

This part addresses an observed failure in GPT-assisted project work: substantial project information may already exist in EntryPoint, ACRL, Atlas, state, work plans, and previous verified evidence, yet GPT can still respond generically, repeat the same searches and reads, produce another gap list, or defer implementation through unnecessary audit cycles.

This is not an acceptable default for HOMIO / REOS.

The owner must not have to repeat instructions such as:

- Do not give generic code.
- Do not repeat research already completed.
- Do not read the same unchanged file again without a reason.
- Do not give another plan when an approved plan already exists.
- Do not list gaps instead of fixing an authorized issue.
- Do not make the owner perform repetitive manual diagnostics.
- Find the actual root cause.
- Deliver complete, professional, future-ready code.

The standing rule belongs in the stable EntryPoint and must be exposed through `startup_instructions()`. The Atlas stores matching verified evidence and quality profiles. This plan does not change task authority or permit the agent to bypass approval boundaries.

## 26.1 Root cause and limits

The current EntryPoint already contains substantial engineering rules: Superpowers skill routing, TDD, root-cause diagnosis, ACRL ownership, exact file readback, CI evidence, no-duplicate ownership, implementation-first behavior, and research deduplication.

However, these rules are distributed across several long sections. The 2026-12-02 Atlas is still semantically partial: its Session Pack is available but serialized too late, and research/compliance and other owner outcomes remain incomplete or unknown. The new-chat behavior has not passed an actual ChatGPT/GitHub acceptance test. The result is that a new GPT session may not receive a compact, explicit, testable default for both engineering quality and efficient execution.

This system can improve and test the agent's operating instructions, available references, and workflow. It cannot modify the underlying model weights or guarantee that every future ChatGPT model or disconnected experience will obey every instruction. The actual live behavior must be tested and failures recorded honestly.

## 26.2 One stable quality-policy owner

The stable policy owner is:

`REOS_CONTROL_CENTER/AI_AGENT_ENTRYPOINT.py`

Add one named constant:

`PROACTIVE_ENGINEERING_QUALITY_CONTRACT`

Expose it through the existing `startup_instructions()` return value.

Do not create another quality registry, coding engine, orchestration layer, or third project-reference file.

The Atlas must include an `engineering_quality` section containing only the evidence-backed status of each applicable quality profile. It must not copy the entire EntryPoint instructions into multiple Atlas records.

## 26.3 Request-intent routing and strict project-reference fidelity

At the start of a task, classify the user's actual request:

| Request intent | Required default behavior |
|---|---|
| Implement / fix / update / continue authorized work | Inspect the minimum required evidence and perform the implementation |
| Verify / audit / compare | Verify only the requested scope and report exact evidence |
| Explain / evaluate / recommend | Answer the question directly; do not invent implementation work |
| New architecture or unclear design | Use the necessary design boundary before implementation |
| Execute an already approved plan | Continue its next valid incomplete work unit; do not create another plan |
| Missing essential authority or requirement | Ask one direct question only when the missing detail changes the safe implementation |

If the user explicitly says to fix, update, implement, or continue work and the task is authorized and sufficiently specified, the assistant must not substitute a generic list of recommendations, a new roadmap, or repeated gap analysis for the requested work.

A read-only or advisory response is appropriate only when the user requested one, implementation is not authorized, or a material blocker prevents safe implementation.

Do not request another approval for an already approved design or task unless a new decision boundary has actually been reached.

### Strict project-reference fidelity — mandatory default

The approved HOMIO / REOS project references, authoritative task plan, architecture decisions, existing owner contracts, and live `state.json` control the work. GPT must follow them as the default path, not treat them as optional suggestions.

- Do not silently replace an approved design, architecture, dependency, owner, API contract, implementation sequence, or file structure with a self-invented alternative.
- Reuse the existing owner and implementation path before proposing anything new.
- Do not create a parallel engine, registry, bridge, orchestration layer, workflow, or reference file because it seems easier or more modern.
- Do not reinterpret a clear approved requirement to match a generic template or the model's preferred coding pattern.
- Follow the controlling authority when documents differ; do not select whichever reference makes the preferred solution easier.
- Deviate from the approved direction only when an actual authority conflict, material technical impossibility, security/privacy/correctness risk, or explicit owner-approved scope change is evidenced.
- When the conflict is resolvable by the existing authority hierarchy, follow that hierarchy and record the exact evidence. When it is not resolvable, stop only the affected decision and explain the blocker; do not silently invent a resolution.

The goal is strict fidelity to the approved project direction, not blind execution of stale or unsafe instructions. Safety, security, higher-level authority, and explicit owner decisions remain controlling.

## 26.4 One-pass baseline and evidence reuse

For each new session or distinct implementation batch:

1. Refresh the live source branch HEAD and `state.json` identity.
2. Read the stable EntryPoint and retrieve the current Atlas/Session Pack when the connected tools support it.
3. Check the exact source identities of the files and evidence relevant to the task.
4. Reuse valid findings when path, blob SHA, scope, dependency fingerprint and freshness all match.
5. Read the full source file when it must actually be edited, when its interface is not already established, or when required evidence is missing or stale.
6. Do not reread unrelated source files merely to reconfirm the project architecture.
7. Do not rerun the same search, fetch, CI run, or diagnostic step without a recorded invalidation reason.

A fresh branch HEAD check is required for authority. It does not mean every previously known source file must be fetched again.

If the tool does not expose an earlier result or cannot retrieve the required Atlas record, use a targeted read of the exact missing scope. Do not pretend that unavailable evidence is accessible from hidden model memory.

Batch independent required reads and searches when the available tool supports it. Do not serialize low-value one-file-at-a-time calls when the reads are independent and can be obtained together.

## 26.5 No-repeated-work / no-grunt-work rule

The agent must not:

- Repeat full repository audits when the current task and validated change set are already known.
- Repeat identical searches when query, scope, source identity and freshness are unchanged.
- Reopen the same unchanged work-plan or master document after its exact blob SHA has already been validated for the same decision.
- Re-list the same gaps after the user has approved the correction and requested implementation.
- Repeat Actions checks already completed for the same run ID, attempt and tested SHA.
- Ask the user to resend fixed repository links, old task context, paths or evidence URLs available through connected tools.
- Split one coherent change into unnecessary micro-edits or repeated approval cycles.
- Produce status narration that adds no new evidence or action.

The system must distinguish necessary engineering work from repetitive labor. Reading the exact implementation before modifying it, running required tests, and checking changed dependencies are necessary. Repeating an unchanged investigation without a new evidence reason is not.

## 26.6 Investigation stop rule

Stop broad research and proceed when the following are established for the authorized task:

- Controlling task and acceptance criteria.
- Existing owner and exact target path.
- Actual current source identity.
- Relevant requirement and contract.
- Relevant dependencies and affected tests.
- Previously verified evidence that remains valid.
- Any material blocker or required approval.

Continue investigating only the specific unresolved item that can change the implementation or its safety.

Do not keep expanding an audit simply because more files exist in the repository.

## 26.7 Professional implementation quality

Every authorized code task uses a risk-based professional quality bar.

The assistant must solve the actual requirement and root cause, not produce a generic example or superficial patch.

Applicable dimensions include:

| Quality dimension | Required behavior |
|---|---|
| Correctness | Implement complete required behavior and boundary cases |
| Architecture | Respect existing owners, contracts, dependency direction and authority |
| Security and privacy | Preserve applicable authentication, authorization, tenant isolation, least privilege, validation, secret handling and data minimization |
| Reliability | Handle expected failures, timeouts, retries, cancellation, idempotency and recovery safely |
| Data integrity | Preserve transaction, concurrency, migration, backup and restore behavior where relevant |
| Compatibility | Preserve public interfaces or provide approved versioning and migration |
| Performance | Evaluate relevant complexity, latency, throughput, memory and contention risks |
| Scalability | Design for justified repository roadmap and actual scale requirements, not speculative traffic assumptions |
| Maintainability | Use clear interfaces, focused responsibilities, understandable code and existing conventions |
| Observability | Provide useful logs, metrics, traces, health checks and operator diagnostics where needed |
| Testability | Cover positive, negative, boundary, failure and relevant integration behavior |
| Operability | Consider deployment, rollback, recovery and supportability when the change affects runtime operations |

Do not claim a quality dimension was verified unless its actual check or evidence exists.

## 26.8 Future-ready without overengineering — Yellow Point proposal rule

Future-ready means prepared for known and reasonably foreseeable needs while preserving current architecture. GPT must not silently implement a new idea merely because it believes the idea is futuristic or technically attractive.

Prefer when justified:

- Stable, versioned contracts.
- Explicit configuration and safe defaults.
- Backward-compatible evolution.
- Safe migration and deprecation paths.
- Replaceable integration/provider boundaries where a real dependency exists.
- Idempotent operations and bounded retries.
- Observable runtime behavior.
- Tested extension points tied to documented requirements or roadmap.

Do not add speculative microservices, AI agents, queues, databases, registries, frameworks, dependencies, abstractions, APIs or orchestration layers merely to make work sound futuristic.

Every new component requires a real requirement, distinct responsibility, authorized owner, architecture compatibility, and tests. Reuse existing owners by default.

### Yellow Point — controlled proposal format

When GPT identifies a genuinely valuable improvement that is not already approved or required by the current plan, it must present it separately as:

> 🟨 **YELLOW POINT — PROPOSED, NOT APPROVED**
>
> - **Proposed addition:** the precise change being suggested.
> - **Evidence:** the existing requirement, source, test, failure, standard, or verified external fact that demonstrates the need.
> - **Project benefit:** measurable or clearly reasoned benefit to HOMIO / REOS.
> - **Risk of not adding it:** the concrete consequence, not speculative fear.
> - **Architecture fit:** the existing owner and files that would be reused; explicitly state if a new owner would be required.
> - **Impact:** affected contracts, data, APIs, security, performance, operations, tests, and CI.
> - **Recommendation:** `ADD NOW`, `DEFER`, or `REJECT`, with a concise reason.

A Yellow Point is a proposal, not an instruction or authorization. Until the owner approves it, GPT must continue the already authorized work without implementing that proposal. If it materially blocks the safe implementation, stop only the affected decision and explain why; do not broaden the task. When approved or rejected, preserve the decision using the existing project decision/evidence history. Do not create an innovation registry, new proposal database, third reference file, or new approval engine for Yellow Points.

Do not create Yellow Points for speculative ideas, generic best practices with no project-specific need, or changes already covered by an approved requirement. Do not repeat a previously rejected proposal unless materially new evidence changes the case.

## 26.9 Prohibited incomplete or generic production delivery

The assistant must not present the following as a complete production implementation:

- Generic tutorial snippets unrelated to the actual repository contract.
- Pseudocode instead of required executable implementation.
- Empty methods or pass-only stubs.
- TODO placeholders for required behavior.
- No-op production adapters.
- Fake success responses.
- In-memory mocks described as durable storage.
- Hard-coded credentials or secrets.
- Silent exception swallowing.
- Unbounded retries or unbounded resource consumption.
- Unsafe fail-open defaults where a security boundary must fail closed.
- Duplicate versions of existing modules or owner responsibilities.
- Unrelated refactors or formatting churn that obscures the requested fix.

Mocks and prototypes are permitted only within an explicitly isolated test or prototype boundary and must never be represented as production-ready.

## 26.10 Risk-based verification

Use the risk of the changed behavior to select verification depth:

- `LOW`: isolated documentation, comments, or non-runtime metadata changes.
- `MEDIUM`: bounded internal behavior without public contract, security, persistence, or cross-system impact.
- `HIGH`: public APIs, authentication, authorization, tenant isolation, persistence, migrations, concurrency, external integrations, or workflow behavior.
- `CRITICAL`: security boundaries, cross-tenant isolation, destructive operations, sensitive data, production recovery, or release-critical behavior.

Do not lower a risk level to avoid required verification.

Do not run irrelevant large suites just to appear thorough. Use T19 for focused tests, then execute mandatory owner/domain regressions and required full suites before completion claims.

## 26.11 Communication and owner effort

The owner is not a developer and must not be asked to assemble fragments of implementation code.

For a requested code change:

- Provide complete files with exact repository paths.
- Explain only the save steps that the owner must actually perform.
- Do not require manual patch construction or repeated local diagnostics.
- Do not ask for information already present in live GitHub, EntryPoint, Atlas or valid evidence.
- Report a true blocker precisely instead of giving a generic workaround.
- Keep progress messages useful and avoid repeated narration.

Do not claim that a file was saved, a test passed or work completed before exact evidence exists.

## 26.12 Engineering quality evidence in Atlas

Add the logical `engineering_quality` section to the Atlas schema and generated data.

Each quality profile should reference:

- Requirement or task identity.
- Risk level.
- Applicable quality dimensions.
- Changed source paths and blob SHAs.
- Existing owner and contract identities.
- Required test paths and blob SHAs.
- Workflow and exact tested SHA.
- Relevant security, performance, recovery or operational evidence.
- Review outcome where performed.
- Residual risks.
- Status and invalidation reason.

Allowed statuses are `VERIFIED`, `PARTIAL`, `FAIL`, `UNKNOWN`, `STALE`, and `NOT_APPLICABLE`.

Do not duplicate entire test outputs or source files in the Atlas. Store exact evidence identities and concise conclusions.

A source, requirement, test, contract, dependency or workflow change invalidates only the affected quality profiles.

## 26.13 Behavior acceptance tests

Automated EntryPoint and Atlas tests must prove that:

- The named `PROACTIVE_ENGINEERING_QUALITY_CONTRACT` exists once in the EntryPoint and is exposed in `startup_instructions()`.
- The contract text includes strict project-reference fidelity, the allowed deviation conditions, and the Yellow Point proposal-only rule.
- A clearly authorized implementation request is routed to implementation rather than generic advice.
- A model-preferred alternative cannot silently replace an approved project implementation.
- An unapproved Yellow Point does not alter files, task scope, architecture, dependencies, or work order.
- An approved plan is not needlessly redesigned.
- Same-SHA findings are reused when their scope and freshness remain valid.
- A changed file invalidates only affected findings.
- Same CI run/attempt is not redundantly investigated.
- Generic examples, TODO stubs and no-op adapters cannot be labelled production verified.
- High/critical risk selects the applicable security, failure and recovery checks.
- Low-risk work does not trigger unrelated full regression.
- Future-ready design does not authorize speculative duplication.
- Quality evidence is bound to exact source and test identities.

Live ChatGPT Project acceptance must additionally observe actual agent behavior. It must verify that a fresh chat uses the EntryPoint/Atlas, follows the approved project references rather than inventing an alternate route, does not request known links, does not repeat unchanged research, and performs implementation when the authorized request is clear. When a useful unapproved improvement is seeded in the test scenario, GPT must present it as a Yellow Point and must not implement it without approval.

A unit test cannot guarantee the behavior of all future ChatGPT models. Any live failure must be recorded as an unresolved acceptance failure, not hidden behind a passing repository CI run.

---

# PART 27 — FINAL ACCEPTANCE: HOW WE KNOW THE PROBLEM IS SOLVED

The reference system is operationally accepted only when all of these conditions are demonstrated.

## Two-reference architecture

1. Only `AI_AGENT_ENTRYPOINT.py` and `HOMIO_PROJECT_REFERENCE_ATLAS.json` are primary repository project references.
2. Both files are maintained on the single canonical `reos-development` branch.
3. The publisher commits only the generated Atlas file; no separate reference branch is created or used.
4. The Atlas excludes its own output path from its source inventory and records that exclusion explicitly.
5. The Session Pack remains inside the Atlas.
6. `state.json` remains the sole task/status authority.
7. Existing ACRL owners are reused.
8. No duplicate engines, registries, bridges, or databases are introduced.

## GPT startup and continuity

9. A new chat retrieves the live EntryPoint.
10. It retrieves the live source HEAD and `state.json`.
11. It retrieves and validates the exact current Atlas from `reos-development`.
12. It validates the Session Pack and resumes the correct work unit.
13. It does not ask for old repository links when connected access is available.
14. It does not reconstruct the whole project when valid evidence already exists.

## Research and code integrity

15. Unchanged research with valid provenance and freshness is reused.
16. Expired external facts trigger targeted current lookup.
17. Delivered code can be compared with actual saved GitHub content.
18. Requirement-to-source-to-test-to-CI traceability is preserved.
19. An unchanged valid compliance result is reused.
20. A changed source invalidates only affected compliance and test evidence.

## Change impact and CI

21. Actual changed files are detected.
22. T17 determines affected dependencies.
23. Relevant tests are selected.
24. Unrelated valid findings remain reusable.
25. A repeated unchanged CI failure reuses its verified diagnosis.
26. Changed failure inputs trigger targeted diagnosis.
27. Every real source writer has an Atlas refresh route.
28. Atlas publication is globally serialized.
29. The published Atlas matches its exact source snapshot.

## Retrieval and security

30. The actual connected GitHub reader retrieves the complete required Atlas data.
31. Session Pack retrieval is reliable and uses a practical context budget.
32. Invalid or stale Atlas blocks fast resume.
33. Secret values are not serialized.
34. Unknown information is not presented as verified.
35. Atlas publication changes only the generated Atlas file on `reos-development`.
36. No task status or application source is changed by Atlas publication.
37. The legacy generated-reference branch is retired and deleted after successful canonical readback.

## Proactive engineering quality and no-repeated-work behavior

38. The EntryPoint defines and exposes the permanent `PROACTIVE_ENGINEERING_QUALITY_CONTRACT` through `startup_instructions()`.
39. The contract requires strict fidelity to approved project references and forbids silent self-directed architecture or scope changes.
40. A new chat receives and applies the no-generic-work and no-unnecessary-repetition defaults without the user restating them.
41. Valuable but unapproved improvements are presented as Yellow Point proposals and are not implemented without approval.
42. Explicit authorized implementation requests result in implementation, not another generic plan, audit or gap list.
43. Unchanged files, research, references and CI evidence are reused when exact identity, scope and freshness remain valid.
44. Necessary verification is preserved; only unnecessary duplicate work is removed.
45. Every code change uses a risk-based professional quality profile and exact-SHA evidence.
46. Future-ready work is extensible and maintainable without speculative technology or duplicate owners.
47. Generic placeholders, no-op implementations and unsupported quality claims cannot be marked verified.

## Final operating rule

Do not repeat research merely because the chat changed.

Do not reread unchanged files merely because the task continued.

Do not repeat verification when all relevant code, tests, dependencies, workflow inputs, and evidence identities remain unchanged.

Do not reuse a previous CI diagnosis as a current fix without checking the current failure inputs.

Automatically update dynamic project references when their source changes.

Use the two primary references on `reos-development`, live `state.json`, existing ACRL owners, and only the files required by the actual task. Do not create or depend on a separate generated-reference branch.

**The system is complete only after the real connected ChatGPT/GitHub startup, same-branch Atlas retrieval, continuity, code-integrity, strict project-reference fidelity, Yellow Point approval boundary, and selective-reverification acceptance tests pass.**

**Authority boundary:** `state.json` remains the sole task and status authority. The Atlas is a generated project knowledge and navigation reference. ACRL remains a development continuity and recovery boundary, never a production security runtime. This plan does not authorize a task transition or completion claim.

---

# PART 28 — VERSION 2.4 EVIDENCE-BASED CORRECTIONS AND ADDITIONAL ACCEPTANCE REQUIREMENTS

This part is authoritative over any conflicting historical "current" values or implementation assumptions in Parts 5, 6, 17, 18, 19, 20, 21, 22, 25, and 27. The earlier wording is retained for design history and context; it must not be used as the current live baseline where Part 28 supplies a newer verified value.

## 28.1 Version and scope

Version 2.4 preserves the full version 2.3 plan and adds the latest evidence-backed corrections. It does not discard or replace the prior detailed architecture, owner maps, tests, workflow rules, quality contract, or acceptance requirements.

This amendment does not create another project reference. It is part of this same master plan.

The operational companion remains:

`REOS_CONTROL_CENTER/project_reference_atlas ka pura karane ka plan`

It tracks execution only. It cannot override this master specification or `state.json`.

## 28.2 Latest live repository baseline — 2026-12-02

The following values were read from the connected GitHub repository on 2026-12-02. They supersede any older section that labels its own values as the current baseline.

| Item | Live verified value |
|---|---|
| Repository | `prajaktaranjane80-sketch/Homio` |
| Branch | `reos-development` |
| Live branch HEAD | `7fbfa3c00c901cffff984f50934a22955817b0a5` |
| HEAD parent / Atlas generation source commit | `30990762ea106ebfed901138bda28594795b4387` |
| Source tree SHA used by Atlas generation run | `36e73d723a7fe5d22172d01c62b016356c5b1abd` |
| `AI_AGENT_ENTRYPOINT.py` blob SHA | `f21a5d993fb2692838c77acc442f7059b9861958` |
| `data/state.json` blob SHA | `df35b7a4888e17110d8e04dad76d3e278053ce41` |
| v2.3 master plan blob SHA before this v2.4 update | `2ef6bb53cfe559df4dfbf006f22bc9c71df3fe03` |
| Atlas generator blob SHA | `fec821493bdee0d8683347bc41bce592b757a2fb` |
| Atlas schema blob SHA | `71be7e07f1f1703b84fc6c245e8c505bb72a8898` |
| Published Atlas blob SHA | `c4c88092a394462a665358430953a2a8b565fd54` |
| Atlas work-plan blob SHA at baseline inspection | `3e8633ea21a7f6887e69b077cb2975346b318dbf` |

These are evidence identities, not permanent constants. After this v2.4 master plan is saved, refresh the live HEAD and affected blob SHAs before changing implementation files. Do not redo unaffected historical discovery solely because the master document changed.

## 28.3 Current task authority — preserved

At the same inspection, `state.json` reported:

- `current_gate`: `BACKEND-001`
- `current_task`: `BACKEND-001-B4: PostgreSQL integration.`
- `current_subtask`: `BACKEND-001-B4`
- `status`: `CONTROL_CENTER_DRIVEN`
- `meta.updated_at`: `2026-11-27T10:15:13+00:00`

This Atlas plan does not alter that task. No Atlas workflow, schema validation, source inventory result, or green unrelated CI run can transition B4 or satisfy B4 completion criteria.

## 28.4 Latest Actions evidence — accurate job-level interpretation

The following GitHub Actions runs were independently retrieved and inspected at job level:

| Workflow | Run number / ID | Tested source SHA | Run result |
|---|---|---|---|
| HOMIO Project Reference Atlas | #97 / `46761161555` | `30990762ea106ebfed901138bda28594795b4387` | `success` |
| HOMIO Backend and ACRL Runtime CI | #1205 / `46761162072` | `30990762ea106ebfed901138bda28594795b4387` | `success` |

Evidence links:

- Atlas #97: https://github.com/prajaktaranjane80-sketch/Homio/actions/runs/46761161555
- Backend/ACRL #1205: https://github.com/prajaktaranjane80-sketch/Homio/actions/runs/46761162072

Exact qualification:

1. Atlas #97 job `Generate, publish and independently read back canonical Atlas` completed successfully.
2. Atlas #97 job `Validate modular Atlas and updater contracts` was `SKIPPED`. It must not be described as a passing execution.
3. Backend/ACRL #1205's backend/T21/ACRL runtime verification job completed successfully.
4. Backend/ACRL #1205's B2 CORE-001 approval-guard regression job completed successfully.
5. The guarded Control Center completion job for `BACKEND-001-B4` was `SKIPPED`.
6. Other guarded transitions that were not eligible were also skipped. A skipped job is neither a failure nor a successful state transition.

Run success must not be generalized beyond the jobs and test steps that actually executed.

## 28.5 Atlas publication commit relationship

The Atlas workflow run #97 tested source commit:

`30990762ea106ebfed901138bda28594795b4387`

The workflow then published an Atlas-only commit:

`7fbfa3c00c901cffff984f50934a22955817b0a5`

whose parent is the tested source commit. This commit is now live branch HEAD.

For future publisher runs, do not infer the changed-file set from the commit message. Verify the actual commit diff. Publication is accepted only when the exact changed-path set contains the Atlas output file and no other path, and the Atlas readback proves the intended source snapshot.

The backend workflow's trigger coverage for the Atlas schema path was already corrected before run #1205. Do not repeat that edit unless a new exact source-writer or path-trigger gap is demonstrated.

## 28.6 Current Atlas schema and generated state — correction to historical Part 6/19 statements

The live generated Atlas currently reports:

- `atlas_schema_version`: `2.0.0`
- top-level Atlas `status`: `PARTIAL`
- source commit: `30990762ea106ebfed901138bda28594795b4387`
- source tree: `36e73d723a7fe5d22172d01c62b016356c5b1abd`
- inventory: 2,417 tracked files
- repository inventory module: `CURRENT`
- ownership module: `CURRENT`, 18 owner mappings
- Session Pack: `AVAILABLE`, but serialized at top-level key index 24 of 31

Therefore, the historic Part 6 and Part 19 statements that the currently generated Atlas is still schema `1.0.0`, approximately 5.1 MB, with 2,391 files, describe an older v2.2 snapshot only. They are not the current state.

The fact that the generated data reports schema `2.0.0` does not itself prove that the exact current output passed the schema validator. The exact live Atlas blob must be validated and the result bound to that blob SHA.

## 28.7 Current module coverage — required honest status

The inspected Atlas reports:

| Module | Current reported status | Measured coverage or limitation |
|---|---|---|
| Repository intelligence | `CURRENT` | 2,417 inventory records |
| Ownership intelligence | `CURRENT` | 18 owner mappings |
| Architecture intelligence | `PARTIAL` | 32 documents; 10 business requirements; 9 technical requirements; 10/19 requirement matches; 1,030 unresolved documentation references |
| Dependency intelligence | `PARTIAL` | 1,252 modules; 42 resolved import edges; 2,469 unresolved imports; 10,113 symbols; 47 symbol errors |
| Contract intelligence | `UNKNOWN` | Contract graph reader was not invoked; one metadata contract file is not proof of complete contract relationships |
| Test intelligence | `PARTIAL` | 436 test files discovered; T19 intelligent test selection was not invoked |
| CI intelligence | `PARTIAL` | 26 workflows discovered; zero validated CI run observations included in this Atlas snapshot |
| Research intelligence | `UNKNOWN` | ResearchCache / ResearchGate integration was not invoked for this output |
| Change-impact intelligence | `PARTIAL` | T17 was not invoked for this output |
| Evidence intelligence | `UNKNOWN` | Zero evidence references; T23 was not invoked; 19 requirement records exist but this does not prove evidence resolution |
| Continuity intelligence | `UNKNOWN` | Files were discovered but validated T07/T14/T24 outcomes were not supplied |
| Delivery verification | `UNKNOWN` | No exact saved-file readback result was supplied |
| Quality intelligence | `UNKNOWN` | No completed managed EntryPoint Atlas integration; zero of 19 behavior keys verified |

These results must remain visible. Do not upgrade a module merely because its owner file exists, an inventory record was generated, tests were discovered, or an overall generator job passed.

The generator must invoke the existing owner through its real public contract, capture its returned outcome, and store its source/input identity. If invocation is not safely available, mark it `NOT_RUN`, `UNKNOWN`, or `BLOCKED` with the actual reason. Never synthesize successful results.

## 28.8 Atlas size and duplication — correction and exact root cause to fix

The 2026-12-02 generated Atlas measurement was approximately:

| Measurement | Observed value |
|---|---:|
| Pretty-printed JSON | 16.94 MB |
| Compact JSON representation | 12.17 MB |
| Repeated `modules[*].records` payload | 6.66 MB |
| Current generator output ceiling | 100 MB |

The current oversized structure has a confirmed data duplication pattern: full module records appear under `modules[*].records` and are repeated again in dedicated top-level module sections.

Required correction:

1. Establish one canonical serialized location for each full module record.
2. Replace repeated copies with stable IDs or references.
3. Ensure references resolve deterministically to one canonical record.
4. Preserve complete inventory and all currently known unresolved records.
5. Do not reduce file size by dropping unresolved imports, symbol errors, evidence gaps, or inventory records.
6. Measure per-section byte sizes before and after normalization.
7. Add a regression test that fails if the same complete record payload is serialized more than once.
8. Record total bytes, section bytes, number of canonical records, number of references, and deterministic fingerprint.
9. Re-measure the actual GitHub published Atlas, not only an in-memory generator object.

A 100 MB ceiling is not an operational context budget and must not be used as proof of retrievability.

## 28.9 Session Pack serialization order — concrete defect

The Session Pack is present (`AVAILABLE`) but appears at key index 24 in an Atlas with 31 top-level keys. That contradicts the existing master requirement that it be near the beginning.

Required correction:

1. Define and test a deliberate top-level JSON key order.
2. Serialize identity and minimal source provenance first.
3. Serialize `session_pack` immediately after that minimal identity/provenance header.
4. Place module details and large collections after the Session Pack.
5. Preserve deterministic key order across builds.
6. Add a test that parses the serialized output and checks the key position; an in-memory dictionary test alone is insufficient.
7. Add a read-path test proving the Session Pack can be fetched independently without downloading/consuming all module records.

## 28.10 Real retrieval route — distinguish connector behavior

The current evidence shows two distinct behaviors:

- The connected `fetch_file` path returned zero characters for this large Atlas and also failed on attempted line-range retrieval.
- The GitHub blob/content API route returned the full Atlas data for the same source snapshot.

This proves that a supported connected route can return the large blob; it does not yet prove practical model-context usability or a successful new-chat handshake.

Required acceptance records must distinguish:

- Reader/tool path.
- Exact Atlas blob SHA.
- Requested bytes/characters.
- Returned bytes/characters.
- Whether full content or only targeted records were retrieved.
- Truncation/empty-response detection.
- Integrity verification outcome.
- Approximate context cost only when measured by a supported method.
- Whether a fresh ChatGPT chat actually used the retrieved Session Pack correctly.

Do not state that `fetch_file` and blob/content retrieval behave the same. Do not declare an arbitrary 1 MiB limit. Do not equate a complete API response with a successful GPT startup.

## 28.11 Generator and owner-invocation requirements

The inspected generator has a module aggregation path through `_build_module_results`, but the generated output does not contain validated runtime outcomes for all planned owners.

The implementation must verify each adapter's real call chain. For the owners below, tests must establish invocation and outcome or an explicit reason for not invoking:

- T17 change impact.
- T19 test selection/failure diagnosis.
- T23 evidence resolution.
- T07/T14/T24 continuity and recovery.
- ResearchCache and ResearchGate.
- Contract graph owner.
- Current CI run/evidence mapping.
- Delivery readback evidence owner.
- EntryPoint quality/startup contract.

For every module, preserve the difference between:

- discovered owner,
- adapter available,
- owner invoked,
- owner returned a result,
- result validated,
- result persisted into Atlas,
- result still fresh at readback.

These are separate states. Do not collapse them into a single `CURRENT` label.

## 28.12 Workflow and CI implementation status

At the current baseline:

- Atlas #97 generation/publication/readback job passed.
- The separate modular/updater contracts job was skipped.
- Backend/ACRL #1205 passed its executed backend runtime and B2 guard tests.
- Guarded B4 completion was skipped.
- The backend workflow trigger already includes the Atlas schema path.

The next workflow work must focus on the remaining evidence-backed gaps: source-writer coverage, owner invocation, module/updater contract tests that were skipped/not executed by the relevant run condition, stale-source rejection, and actual fresh-chat acceptance.

Do not reopen the backend CI trigger fix without a new failing or missing-path witness.

## 28.13 Updated implementation order — preserve approved tasks, add missing proof gates

Keep the original Tasks 1–10 in Part 20. The following proof gates refine their acceptance; they do not authorize parallel engines or unrelated refactors.

| Existing task | Required v2.4 proof added |
|---|---|
| Task 1 — Safe registry extraction | Preserve resolvable entries individually; record unresolved dynamic expressions without execution; bind each record to exact SHA |
| Task 2 — Existing owner integration | Distinguish owner discovery from actual invocation and validated output; explicitly cover T17/T19/T23/T07/T14/T24 and research owners |
| Task 3 — Compact Atlas/schema | Remove the 6.66 MB duplicate payload; keep schema 2.0.0 truthful; serialize Session Pack early; validate exact real output |
| Task 4 — Research reuse | No cache or gate result can become verified without source/query identity, provenance, freshness, corruption handling |
| Task 5 — Compliance/delivery | Require exact saved content readback and relevant requirement/test/evidence chain |
| Task 6 — Startup/continuity | Prove current EntryPoint, state, Atlas, Session Pack, authority and correct resume in a fresh chat |
| Task 7 — Workflow publication | Keep the backend schema-trigger fix; add only proven missing writer routes; verify exact Atlas-only commit and readback |
| Task 8 — EntryPoint integration | Verify updater job actually executed; preserve managed block/idempotency and full existing EntryPoint |
| Task 9 — Quality contract | Test all 19 quality behavior keys with exact outputs/evidence; do not infer from a static file scan alone |
| Task 10 — End-to-end acceptance | Include actual reader path, practical context, GPT startup, implementation-first behavior, and no-repeat behavior |

Do not mark a task complete merely because the related source file exists. Task completion requires all criteria and evidence for that task.

## 28.14 Additional regression tests required

Add these to the existing responsible test suites; do not create a duplicate test runner:

- `test_current_atlas_schema_version_matches_real_published_blob`
- `test_current_atlas_blob_passes_schema_validation`
- `test_session_pack_is_serialized_immediately_after_identity_header`
- `test_session_pack_is_retrievable_without_full_module_payload`
- `test_full_module_record_is_serialized_once`
- `test_module_record_references_resolve_to_canonical_records`
- `test_atlas_size_report_includes_per_section_bytes`
- `test_unresolved_imports_are_not_dropped_to_reduce_size`
- `test_unresolved_symbol_errors_remain_visible`
- `test_owner_discovery_is_not_reported_as_owner_invocation`
- `test_owner_invocation_requires_exact_source_and_input_identity`
- `test_uninvoked_t17_remains_not_run_or_unknown`
- `test_uninvoked_t19_remains_not_run_or_unknown`
- `test_uninvoked_t23_remains_not_run_or_unknown`
- `test_research_gate_is_not_reported_verified_without_freshness`
- `test_ci_workflow_discovery_is_not_reported_as_validated_run_evidence`
- `test_delivery_verification_requires_saved_github_readback`
- `test_fetch_file_and_blob_reader_results_are_tracked_separately`
- `test_empty_large_file_response_blocks_fast_resume`
- `test_full_blob_retrieval_does_not_alone_pass_fresh_chat_acceptance`
- `test_skipped_modular_workflow_job_is_not_reported_as_passed`
- `test_skipped_b4_guard_is_not_reported_as_b4_completion`
- `test_atlas_publisher_commit_contains_only_the_atlas_output_path`
- `test_source_snapshot_remains_correct_after_atlas_only_commit`

## 28.15 Evidence and status vocabulary

The Atlas and its reports must keep the following concepts separate:

- `DISCOVERED`: path or owner was found.
- `MAPPED`: a relationship was statically mapped.
- `INVOKED`: the existing owner function was actually called.
- `VALIDATED`: the owner output was checked against its contract.
- `PERSISTED`: the validated result was serialized into Atlas.
- `FRESH`: its source/input identities and freshness policy still match.
- `VERIFIED`: the requirement's complete evidence chain is satisfied.

No earlier state implies a later state. For example, `DISCOVERED` does not imply `INVOKED`, `INVOKED` does not imply `VALIDATED`, and a persisted result does not imply it is still fresh.

Use the existing status schema where possible. Extend the existing schema only if a required state cannot be represented unambiguously. Do not create another status engine. Preserve `UNKNOWN`, `PARTIAL`, `NOT_RUN`, `STALE`, `FAIL`, and `BLOCKED` where applicable.

## 28.16 No-repeat and implementation-first controls made measurable

The current quality contract already states a no-repeat and implementation-first objective. Version 2.4 requires measurable proof:

- Every repeated search/read/test/CI inspection must carry an invalidation reason or a new task scope.
- A valid same-SHA finding must be reused.
- Changed inputs must invalidate only affected evidence.
- A fresh chat must reuse project identity, current authority, work-plan identity and known links.
- When the task is authorized and sufficiently specified, the agent must deliver the implementation rather than another generic audit or plan.
- The agent must still inspect the exact code it changes and run required tests.
- If essential evidence cannot be retrieved, the agent must state the exact limitation and perform only a safe targeted fallback.
- The quality test suite must distinguish unnecessary repeated work from required verification so the efficiency policy cannot suppress critical checks.

Do not create a separate GPT orchestration engine to enforce these rules. Keep the stable behavior contract in EntryPoint and test its measurable parts with existing EntryPoint/Atlas tests and real ChatGPT acceptance.

## 28.17 Current non-completion statement

As of the evidence baseline in this amendment, Atlas is **not accepted as complete**.

Verified progress includes:

- Canonical branch publication workflow has run successfully.
- Canonical generated Atlas readback job passed.
- Schema version 2.0.0 is present in the generated data.
- Repository inventory and owner mapping are current for their declared scopes.
- Backend/ACRL run #1205 passed its executed jobs.

Still unaccepted or incomplete includes:

- Atlas remains top-level `PARTIAL`.
- Session Pack serialization position is incorrect.
- Approximately 6.66 MB of duplicate record payload remains.
- Several owner adapters were not invoked.
- Architecture/dependency/test/CI/research/impact/evidence/continuity/delivery/quality modules remain partial or unknown.
- `fetch_file` large-file retrieval path returned empty; blob/content route returned full content but fresh-chat context usability is not proven.
- Modular/updater workflow job #97 was skipped.
- Full live GPT/GitHub new-chat acceptance has not passed.
- B4 completion remains a separate task and the B4 guard in run #1205 was skipped.

These are not guesses and must not be removed from Session Pack until new exact evidence changes their status.

## 28.18 Final authority and no-false-DONE rule

This master plan defines Atlas implementation and acceptance only. It does not set the current project task, authorize a backend transition, or complete B4.

The live `REOS_CONTROL_CENTER/data/state.json` and its guarded Control Center transition remain controlling.

A passing CI run, successful Atlas publish, valid schema, complete repository inventory, or downloaded plan file cannot by itself mark Atlas fully operational or B4 complete.

Only the full required evidence chain and the relevant existing acceptance/transition authority may do so.
