# R1–R2 Reconstruction Completion

Status: **verified completion summary — 2026-07-29**

This is the active summary of R1 and R2. Detailed pre-registration and
verification material is preserved under
[`../archive/2026-07-r0-r2/reconstruction/`](../archive/2026-07-r0-r2/reconstruction/).

## Frozen boundary

The accepted EXP-008 source is `exp008-effective-loop-demo-02`, episode 312.
The corrected behavioral baseline is
[`exp008_behavioral_baseline_v2.json`](exp008_behavioral_baseline_v2.json).

The frozen signature covers 24 high-level decisions:

- 12 Language Actions;
- 12 Vision Actions.

The exact terminal metrics are Success 1, distance-to-goal 2.660352, path
length 20.465725, SPL 0.327944, and nDTW/SDTW 0.294610.

## R1 completed

R1 attached an observe-only Evidence Envelope to every existing LA/VA
decision while returning the exact original decision object.

Completed representation:

- append-only EvidenceItems;
- human clarification evidence;
- `instruction_mismatch` HypothesisState and transitions;
- immutable BeliefSnapshots;
- OutcomeObservations;
- RecoveryAttempts;
- finalized Envelopes with resolvable ID chains.

Deterministic replay reproduced all 24 high-level decisions, terminal metrics,
and zero LA/VA model calls. Evidence timing tests reject future-information
leakage.

## R2 completed

### Shadow Gate

The Shadow Gate records recommendations without applying them:

- LA/VA remain existing LaViRA actions;
- `recommendation_applied=false`;
- no policy may mutate, delay, replace, or reject the action;
- policy exceptions fail open only in Shadow mode and remain auditable.

### Hypothesis-specific aggregate

The landmark aggregate:

- references nine atomic evidence items;
- spans two sources and two locations;
- is produced only after decision-time quorum exists;
- confirms landmark non-observation, not the whole mismatch hypothesis.

### Recovery and interaction boundary

Accepted Run `reconstruction-r2-recovery-boundary-03` produced:

- 26 typed proposals: 12 LA, 12 VA, 1 recovery, 1 interaction;
- schema mix: 24 × 1.1.0 and 2 × experimental 1.2.0;
- Gate counts: 12 allow, 12 gather, 1 suspicious, 1 ask;
- 26/26 recommendations unapplied;
- 22 EvidenceItems and 237/237 resolvable, non-future references;
- recovery and interaction outcomes both matched;
- exact frozen behavior and terminal metrics;
- zero LA/VA model calls and tokens.

This establishes representation and behavior preservation for the registered
episode, not navigation benefit or general effectiveness.

### Recovery interaction workflow

The L2 `RecoveryInteractionWorkflow` sequences validation, re-query, and
terminal metric projection. It does not parse legacy trace fields.

Current failed-clarification behavior:

- failure 1/2: rollback and ask a more specific question;
- failure 3: `safe_terminate`, `success=0`,
  `terminal_reason=clarification_budget_exhausted`.

`OUT` is not a Data Contract state.

### Contract hardening

- BeliefSnapshot stores
  `HypothesisRevisionRef(hypothesis_id, through_transition_id)`.
- `HypothesisStore.get_through(...)` resolves the exact historical state,
  including multiple transitions at one step.
- correctness-sensitive consumers hard-reject unsupported exact versions;
- non-authoritative observability consumers may skip only with an audit;
- dispatch uses exact `schema_version + decision_kind`.

Schema 1.2 remains experimental.

## Verification evidence

- R1 and early R2 regression milestones progressed from 67 to 120 tests.
- Recovery workflow verification passed 22 targeted and 123 full tests.
- Final R2 contract hardening passed 55 targeted and 130 full tests.
- The frozen Run-03 verifier passed after hardening with the same registered
  counts and frozen behavioral baseline.
- `git diff --check` passed.

Detailed records:

- [R1 verification](../archive/2026-07-r0-r2/reconstruction/r1_verification.md)
- [R2 Shadow proposal](../archive/2026-07-r0-r2/reconstruction/r2_shadow_gate_proposal.md)
- [R2 Shadow verification](../archive/2026-07-r0-r2/reconstruction/r2_verification.md)
- [Recovery/interaction proposal](../archive/2026-07-r0-r2/reconstruction/r2_recovery_interaction_boundary_proposal.md)
- [Recovery/interaction verification](../archive/2026-07-r0-r2/reconstruction/r2_recovery_interaction_boundary_verification.md)
- [Recovery workflow verification](../archive/2026-07-r0-r2/reconstruction/r2_recovery_interaction_workflow_verification.md)
- [Contract hardening verification](../archive/2026-07-r0-r2/reconstruction/r2_contract_hardening_verification.md)

## Remaining limits

R1/R2 do not establish:

- evidence-selection completeness under an explicit coverage oracle;
- comparative navigation benefit;
- robustness across episodes or mismatch types;
- calibrated model uncertainty;
- stable schema 1.2;
- active Gate authority.

## Handoff to R3

R3 may enforce only jointly reviewed recovery/interaction boundaries. LA/VA
must remain Shadow until a separate causal experiment. The active proposal is
[R3 Selective Enforcement](r3_selective_enforcement_proposal.md).
