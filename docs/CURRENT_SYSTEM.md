# Mis-VLN current system

Status: **active implementation index — 2026-08-22**

Project direction and claims are authoritative in [`../../ISA.md`](../../ISA.md).
Field-level architecture lives under [`reconstruction/`](reconstruction/README.md).

## Active research slice

Mis-VLN currently evaluates controlled `incorrect_landmark` injection on top
of LaViRA. Normal, injected, and injected-plus-mechanism conditions start
independently. Habitat Success remains original-goal success.

The current population result is EXP-092: 90/90 canonical Runs, 30/30 paired
units, Normal 12/30 Success, Injected 3/30, and Mechanism 12/30. This supports
only a directional signal on the frozen cohort, not repeatability, statistical
significance, other mismatch types, or population-wide effectiveness.

EXP-095 then completed three fixed-sequence mechanism Runs for the repaired
immediate-Ask conflict branch. ep531 delivered the registered ordinary-mismatch
recovery lifecycle, while ep1092 and ep447 were operationally complete but did
not deliver the required conflict lifecycle. Its scientific verdict is
therefore `gate_failed`. EXP-096 verified that this complete negative verdict
exits successfully and closes Harness operationally complete; it does not
strengthen the scientific claim.

## Runtime architecture

```text
instruction + controlled injection
  → LA/VA observations and proposals
  → canonical evidence and belief state
  → mismatch assessment
  → bounded pre-conflict observation; established conflict immediately Ask
  → confirmed instruction patch
  → versioned objective and route replacement
  → authorized command/outcome transaction
  → terminal snapshot and STOP decision
```

The unified recovery execution architecture owns canonical objective, TODO,
grounding, route, command, outcome/progress, and STOP state. L3 adapts external
observations/actions but does not independently advance recovery state.

## Evidence semantics

- `landmark_mismatch_opportunity` means the injected landmark first became
  testable; it does not mean mismatch was detected.
- Negative, positive, and unknown observations remain explicit and auditable.
- Positive and negative quorums may coexist as `conflicting` evidence.
- Recovery activation, Ask, answer consumption, objective replacement, and
  route invalidation are separate lifecycle events.
- Human/scripted answers create structured confirmed patches; they do not
  overwrite the original instruction.

## Authority and execution

- Ordinary navigation remains under the registered LaViRA/runtime boundary.
- Recovery mutations require typed evidence, hypothesis, and authority.
- Objective replacement invalidates stale route state and binds later commands
  to the new objective/version.
- Command preparation, dispatch, outcome, progress, and terminal snapshots are
  transaction-bound and auditable.
- Simulator oracle metrics are evaluation evidence, never production Gate
  inputs.

## Current known issues

1. ep1092 and ep447 in EXP-092 reached simultaneous positive/negative quorum;
   conflict remained unresolved and recovery did not activate in that frozen
   snapshot. Current code emits one `newly_conflicting` transition, enters the
   existing Ask transaction immediately, and rejects conflict-bound STOP before
   answer consumption. EXP-095 did not realize the required conflict lifecycle
   on either fixed sequence, so live treatment delivery remains unverified.
2. EXP-092 raw Runs contain valid `path_length`, while its historical summary
   reports zero because the old aggregator omitted the field. Current code
   preserves the metric and represents missing values as unavailable; the
   immutable EXP-092 artifact is not rewritten.
3. ISC-31.2 and ISC-33 remain open: a new-identity known-positive Level-1 pilot
   must deliver the complete treatment lifecycle in the integrated runtime.

See [EXP-092 validation follow-ups](reconstruction/exp092_validation_followups.md)
for the repair history, EXP-093–096 outcomes, and remaining Level-1 gate.

## Operation and evidence

- Run and monitor: [LAVIRA_RUNBOOK.md](LAVIRA_RUNBOOK.md)
- Artifact contract: [ARTIFACT_LAYOUT.md](ARTIFACT_LAYOUT.md)
- Active reconstruction: [reconstruction/README.md](reconstruction/README.md)
- Experiment registry: [`../../experiments/registry.md`](../../experiments/registry.md)
- Historical R1–R4 evidence:
  [archive collection](archive/2026-07-reconstruction-r1-r4/README.md)
