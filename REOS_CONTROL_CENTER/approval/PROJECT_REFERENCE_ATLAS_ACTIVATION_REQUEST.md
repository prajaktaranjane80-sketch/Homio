# Guarded activation request — Project Reference Atlas

Request ID: `CR-PROJECT-REFERENCE-ATLAS`
Target gate: `ATLAS-001`
Repository: `prajaktaranjane80-sketch/Homio`
Branch: `reos-development`

## Owner-approved scope

Activate the existing Project Reference Atlas completion workstream from the approved Master Plan v2.4 and operational Work Plan v2.4.1. Execute its ten existing work packages in their documented order. Reuse the current T16/T17/T19/T23 and continuity owners. Do not create a second scanner, evidence registry, research cache, continuity database, task manager, orchestration layer, project-reference file or branch.

## Exact pre-implementation baseline

- Baseline commit: `18d12f4dcdcdee614ffa8efcb0292d3c527ec6b8`
- Baseline `REOS_CONTROL_CENTER/data/state.json` blob: `df35b7a4888e17110d8e04dad76d3e278053ce41`
- Master Plan v2.4 blob: `f059db3295263e3bc7828e797f0cfbfe77fc8bf8`
- Operational Work Plan v2.4.1 blob: `4c5e83f3817d7f34d1d6625e7763214e042b6b44`

These exact source identities are guard inputs, not permanent truths. If any one differs on the live branch, activation must stop and the request must be reconciled before retrying.

## Protected existing work

The live task before this request is `BACKEND-001-B4: PostgreSQL integration`. Atlas is being prioritized ahead of B4 by this explicit owner-approved workstream transition. `BACKEND-001-B4` is paused as `PENDING` only while `ATLAS-001` is current. Its complete task definition, evidence, and **B4 acceptance criteria remain unchanged**. After Atlas has passed its own complete acceptance and guarded approval, the existing Control Center sequence resumes `BACKEND-001-B4`; this request does not complete or alter B4.

## Activation rules

1. Owner identity is verified from the signed GitHub Actions OIDC identity token against the repository's immutable owner and repository IDs, canonical branch, push event, and exact triggering commit.
2. Existing T15 proposes; existing T17 analyzes the exact implementation source paths; existing T18 authorizes the bounded state transition. None of these owners persists state or self-approves.
3. The existing `REOS_CONTROL_CENTER/reos_control_center.py` remains the only state writer. `REOS_CONTROL_CENTER/data/state.json` remains the only task/status authority.
4. The Atlas activation transition inserts `ATLAS-001` immediately after `AI-001` and immediately before `BACKEND-001`, and synchronizes the existing dependency graph.
5. Activation does not mark any Atlas work package complete and does not claim the Atlas is complete.
6. A failed source-baseline check, Atlas publisher run, T15 proposal, T17 impact report, T18 authorization, state-integrity check, or post-transition readback blocks the transition.

## Owner action

This request must be saved as the final file in the activation source set. The owner must use this commit-message prefix on the save that adds this request:

`[CONTROL-CENTER-ACTIVATE-PROJECT-REFERENCE-ATLAS]`

The guarded GitHub Actions workflow then verifies the same-commit canonical Atlas publisher result before it asks the existing Control Center to activate the task. No manual edit to `state.json` is authorized by this request.
