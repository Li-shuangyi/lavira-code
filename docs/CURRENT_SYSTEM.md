# Mis-VLN Current System

Status: **active implementation index — 2026-07-29**

This document is the compact operational view of the current Mis-VLN
mechanism. Stable architecture and field-level contracts live under
[`reconstruction/`](reconstruction/README.md).

## Scope

The active controlled case injects an incorrect landmark into episode 312:

```text
original: lounge chairs
injected: red sofa
type: incorrect_landmark
```

Only `instruction_mismatch` is currently implemented. The other six
hypothesis types remain reserved contract vocabulary.

## Runtime flow

```text
configured instruction injection
  → LaViRA LA/VA decisions
  → landmark observations
  → hypothesis-specific evidence quorum
  → instruction_mismatch supported
  → recovery assessment
  → query gate
  → human clarification as provisional evidence
  → execution validation
      ├─ success: confirm and continue
      ├─ failure 1/2: rollback and ask a more specific question
      └─ failure 3: safe_terminate, success=0,
                    terminal_reason=clarification_budget_exhausted
```

`OUT` is not a Data Contract state.

## Controlled injection

- Configuration:
  `injection_configs/episode_312_incorrect_landmark.json`
- The original instruction is never overwritten.
- Runtime decisions consume the original instruction plus active structured
  patches.
- Injection ground truth is experiment metadata and must not enter Gate
  decision-time inputs.

Implementation:
`vlnce_baselines/injection/instruction_injection.py`.

## Landmark evidence

Negative landmark evidence is recorded only from explicit relevant
observations. `unknown` neither adds nor removes evidence.

Current quorum requires:

- at least three negative observations;
- at least two observation sources;
- at least two locations.

The L1 aggregate references all contributing atomic EvidenceItem IDs. It
confirms only the proposition that the landmark was not observed across
diverse observations; it may support `instruction_mismatch`, but does not prove
the whole instruction wrong.

Implementation:

- `vlnce_baselines/injection/landmark_not_observed.py`
- `vlnce_baselines/evidence/landmark_conflict_aggregator.py`

## Evidence and belief

- Evidence is append-only and addressed by stable IDs.
- Envelopes contain references, not fully resolved copies.
- BeliefSnapshot addresses exact hypothesis history with
  `hypothesis_id + through_transition_id`.
- Failed validation records contradicting evidence; the next accepted human
  answer reopens the same `instruction_mismatch`.
- Human feedback is provisional until execution validation confirms it.

Canonical definitions:
[Evidence Envelope Data Contracts](reconstruction/evidence_envelope_contracts.md).

## Decision Gate status

Current authority behavior:

- LA/VA GateResults are `observe_only` or `shadow`;
- recovery and interaction cross typed experimental boundaries;
- every Shadow recommendation remains unapplied;
- no Gate recommendation may mutate the LaViRA action.

R3 Selective Enforcement is accepted through R3.2. R3.0 verified schema-2
contracts and policy containment. The registered R3.1 replay preserved the
exact frozen behavior, applied only two recovery/interaction dispositions,
and produced zero synthetic movement or model calls. The registered R3.2
matrix accepted all six deterministic negative branches with zero
unauthorized provider calls, patches, or synthetic movement. LA/VA remain
shadow and unapplied.

R3.3a is accepted as a single live operational smoke. Its 15-decision replay
prefix was exact; recovery and interaction side effects were authorized and
auditable; 13 post-recovery live LA/VA proposals remained Shadow; and no
synthetic movement or policy error occurred. The episode ended with
`success=0` and `distance_to_goal=3.5664`, so this establishes operational
integration only—not navigation benefit. R3.3b remains deferred because the
current positive path has no identifiable Shadow-versus-enforced decision
contrast.

## Human clarification

- Default question budget: three answers.
- Questions become progressively more specific after failed validation.
- Failure rolls back only the active provisional patch.
- Third failed answer selects `safe_terminate`.
- The episode remains an ordinary failure (`success=0`) with
  `terminal_reason=clarification_budget_exhausted`.

Implementation:

- L1 state: `vlnce_baselines/injection/dialogue_recovery.py`
- L2 orchestration:
  `vlnce_baselines/workflows/recovery_interaction_workflow.py`

## Deterministic replay

Modes:

- `full`: replay every registered LA/VA decision without model calls;
- `prefix_until_recovery`: replay the controlled prefix, then return to live
  model decisions.

Replay validates decision order, kind, selected action, and TODO snapshots. A
full replay is the behavioral-regression probe; a prefix replay controls the
pre-recovery trajectory but does not remove post-Ask stochasticity.

Implementation: `vlnce_baselines/replay/decision_replay.py`.

## Running and artifacts

Use [LAVIRA_RUNBOOK.md](LAVIRA_RUNBOOK.md) for commands and monitoring.
Every execution is a Run under:

```text
artifacts/runs/<run-id>/
```

Experiment-level protocol and aggregate material belongs under:

```text
artifacts/experiments/<experiment-id>/
```

See [ARTIFACT_LAYOUT.md](ARTIFACT_LAYOUT.md) for the complete contract.

## Claims currently supported

- controlled injection and evidence collection are reproducible;
- the interaction lifecycle and three-failure behavior are tested;
- R1/R2 preserve the frozen EXP-008 behavior in the registered replay;
- recovery/interaction representation and mixed-version compatibility are
  verified for their bounded claims;
- one registered live post-recovery Run verifies selective-enforcement
  operational integration while preserving LA/VA authority isolation.

Not yet supported:

- general navigation benefit;
- robustness across mismatch types;
- calibrated entropy;
- a stable schema 1.2;
- enforced LA/VA action selection;
- a causal live-navigation effect from selective recovery/interaction
  enforcement.

## Next review gate

R4 begins with joint review of a typed terminal-evidence contract. The current
smallest coherent candidate is evidence-sensitive enforcement at the STOP
boundary only:

- distinguish landmark visibility, goal-region identification, reachability,
  agent occupancy, and supported terminal completion;
- preserve simulator `distance_to_goal` as post-decision evaluation evidence,
  never a production Gate input;
- return unsupported STOP to a registered LaViRA evidence-gathering workflow
  with bounded deferral and ordinary failure semantics;
- keep ordinary NAVIGATE proposals Shadow until a separate reviewed policy and
  ablation justify broader authority.

These are the active R4 review questions, not yet accepted runtime behavior.
See [R3 retrospective](reconstruction/r3_retrospective.md).
