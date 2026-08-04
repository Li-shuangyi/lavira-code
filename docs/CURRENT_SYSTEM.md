# Mis-VLN Current System

Status: **active implementation index — 2026-07-30**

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

The runtime emits one `landmark_mismatch_opportunity` when the ordered TODO
state first makes the injected landmark testable. Partial negative evidence
creates a read-only `landmark_mismatch_verification_requested` directive that
asks LaViRA to gather a distinct viewpoint/source; it does not synthesize or
replace a navigation action.

Current quorum requires:

- at least three negative observations;
- at least two observation sources;
- at least two locations.

The L1 aggregate references all contributing atomic EvidenceItem IDs. It
confirms only the proposition that the landmark was not observed across
diverse observations; it may support `instruction_mismatch`, but does not prove
the whole instruction wrong.

Positive and negative observations are append-only detector inputs. A positive
observation counts toward confirmation only when a VA target supplies a
matching non-empty grounded region. Opposing quorums remain explicit
`conflicting` evidence rather than clearing earlier negatives.

Implementation:

- `vlnce_baselines/injection/landmark_not_observed_detector.py`
- `vlnce_baselines/evidence/landmark_conflict_aggregator.py`
- `vlnce_baselines/workflows/landmark_mismatch_verification_workflow.py`

## Evidence and belief

- Evidence is append-only and addressed by stable IDs.
- Envelopes contain references, not fully resolved copies.
- BeliefSnapshot addresses exact hypothesis history with
  `hypothesis_id + through_transition_id`.
- Failed validation records contradicting evidence; the next accepted human
  answer reopens the same `instruction_mismatch`.
- Human feedback is provisional until execution validation confirms it. In
  terminal-enforced mode, seeing a matching replacement label is insufficient:
  the patch remains provisional until the terminal Gate supports the specific
  goal region.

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

R4's bounded architecture is frozen as stable v1. The default-off
terminal-continuity Shadow
slice records deterministic LA→VA conflicts without applying recommendations.
The visual goal-region slice is currently an explicit, side-effect-free
producer seam: it keeps landmark visibility, standing-surface identification,
and agent occupancy separate, and refuses image-only positive occupancy.
The strict H1 geometry slice projects a deterministic inset 5×5 grid of raw
metric-depth samples into persistent convex-hull map footprints. Invalid depth
is discarded without neighborhood fill or waypoint shortening. Occupancy
requires exact pose-cell containment with no proximity or dilation, and
reachability requires a traversable-footprint intersection. The terminal
aggregator derives a categorical result from the latest provenance-linked
visual, reachability, occupancy, and continuity propositions.

The default-off runtime mode is `EVIDENCE_GATE.MODE=terminal_enforced`. It
preserves schema-2 recovery/interaction authority, keeps ordinary NAVIGATE
Shadow, and applies schema-3 authority only to VA STOP. A reproducible
supporting aggregate executes the original STOP. Unsupported STOP follows a
one-verification/two-deferral budget without converting the STOP bbox into a
waypoint; the third unsupported candidate ends as ordinary failure with
`terminal_reason=terminal_evidence_budget_exhausted`. Local tests cover the
mode matrix, contracts, producers, metric-depth conversion, and regression
compatibility. Deterministic main-loop replay and live navigation evidence
were initially open at this checkpoint.

The accepted
`RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR-3` experiment now closes
one narrower boundary: a fresh paired 28/28 frozen replay used the same
step-252 STOP in both modes. `selective_enforced` preserved schema-1.1 Shadow
and executed STOP. `terminal_enforced` processed live Habitat RGB/depth,
recorded 24 valid depth samples, derived schema-3
`terminal_completion_supported=conflicts`, requested one verification, and
deferred STOP without executing an action, projecting a waypoint, or calling
a provider. The default-off replay lifecycle seam may finalize this controlled
probe only after a terminal deferral consumes all 28 registered decisions.

Three earlier protocols remain rejected evidence: one confused Habitat action
budget with rollout step, one exhausted replay after the measured deferral,
and one exposed degree/radian mixing in camera intrinsics. The accepted repair
verifies one frozen unsupported-STOP interception. Live supported-STOP
execution, natural STOP frequency, navigation benefit, robustness, and
general effectiveness remain open.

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
- one controlled R4 live boundary verifies a conflicting STOP is deferred,
  exact-cell occupancy and LA/VA continuity are gathered without geometry
  dilation, and a later strict supporting STOP is executed.

Not yet supported:

- general navigation benefit;
- robustness across mismatch types;
- calibrated entropy;
- a stable schema 1.2;
- enforced LA/VA action selection;
- a causal or general live-navigation benefit from selective
  recovery/interaction or terminal enforcement.

## Next review gate

EXP-009 completed all 30 Runs and found no positive mechanism signal:
normal 4/10, injected 2/10, mechanism 2/10. Six mechanism Runs reached a
mismatch opportunity and one activated. `FirstErrorReliabilityRepair` is now
implemented and verified by unit tests plus historical trace replay; that
replay does not establish live navigation benefit.

The next gate is a registered live development pilot followed by a newly
frozen unseen holdout cohort. The original EXP-009 cohort is development and
regression evidence only.

The frozen terminal boundary continues to:

- distinguish landmark visibility, goal-region identification, reachability,
  agent occupancy, and supported terminal completion;
- preserve simulator `distance_to_goal` as post-decision evaluation evidence,
  never a production Gate input;
- return unsupported STOP to a registered LaViRA evidence-gathering workflow
  with bounded deferral and ordinary failure semantics;
- keep ordinary NAVIGATE proposals Shadow until a separate reviewed policy and
  ablation justify broader authority.

These constraints are accepted bounded runtime behavior, while navigation
benefit and general effectiveness remain open. See
[Architecture freeze v1](reconstruction/architecture_freeze_v1.md).

The R4 authority mode remains disabled by default.
When Shadow mode and `EVIDENCE_GATE.TERMINAL_CONTINUITY_ENABLED=True` are both
set, the system records LA final-TODO state, LA/VA poses, and a monotonic
navigation-action count before evaluating a VA STOP. A pending terminal TODO
with no intervening action produces conflicting continuity evidence and a
Shadow `gather_evidence` recommendation. It never changes the selected action.
See [R4 Terminal Evidence proposal](reconstruction/r4_terminal_evidence_proposal.md).
