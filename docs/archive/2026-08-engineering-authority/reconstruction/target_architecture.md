# Evidence-Driven Navigation Target Architecture

Status: **stable v1 Evidence/Authority Subarchitecture — confirmed 2026-07-29**

The end-to-end execution successor is documented in
[Unified Recovery Execution Architecture v2](unified_recovery_execution_architecture_v2.md).
V2 does not rewrite or invalidate the stable-v1 evidence history.

## Objective

Make every high-level Language Action (LA) and Vision Action (VA) decision
auditable as an `ActionProposal` supported by explicit evidence. This
reconstruction starts in observation-only mode: it records an
`EvidenceEnvelope` around the existing decision and cannot replace, reject, or
mutate that decision.

## Layer ownership

```text
L3 Coordination
  experiment runners, artifact adapters, Dashboard export
                         ↓
L2 Workflows
  navigation decision flow, validation flow, recovery/interaction flow
                         ↓
L1 Building Blocks
  envelope builder, evidence ledger, belief updater, outcome validator
                         ↓
L0 Contracts
  EvidenceItem, BeliefSnapshot, ActionProposal, DecisionGateResult,
  ActionExecution, OutcomeObservation, EvidenceEnvelope
```

Dependencies point downward only. L0 contains no navigation control flow. L1
does not call Habitat or experiment runners. L2 composes L1 capabilities but
does not redefine their contracts. L3 adapts external systems and artifact
formats.

## Incremental integration

### R0 — Frozen baseline

Freeze the accepted EXP-008 high-level decision signature and terminal outcome.

### R1 — Observe-only Evidence Envelope

At each existing LA/VA decision boundary:

1. receive the already-selected decision;
2. attach available evidence references and context;
3. emit an `EvidenceEnvelope`;
4. return the exact original decision object unchanged.

No `DecisionGate` policy is active in R1.

### R2 — Shadow Decision Gate

Compute a gate recommendation and log disagreement with the existing action,
but never change runtime behavior. Recovery and interaction cross the same
typed boundary; BeliefSnapshots address exact hypothesis history through
transition watermarks; mixed-version consumers reject or skip-with-audit
according to their authority.

### R3 — Selective enforcement

After a separately reviewed experiment protocol, allow the gate to affect only
registered mismatch cases. Normal LaViRA behavior remains the control path.

### R4 — Unified evidence-driven navigation

LA/VA proposals, recovery, interaction, belief updates, and outcome validation
consume the same versioned contracts.

## Architectural invariants

1. The original LaViRA decision is always preserved in the envelope.
2. Evidence is append-only; corrections add status transitions or superseding
   records instead of rewriting history.
3. Human feedback is evidence, not automatic ground truth.
4. An `ActionProposal` states its expected outcome before execution.
5. `DecisionGateResult` and `OutcomeObservation` are distinct: the first is
   pre-execution, the second post-execution.
6. Experimental policy changes are versioned and attributable to an
   Experiment and Run.
7. R1 cannot mutate actions; EXP-008 behavioral equivalence is a blocking
   regression check.

## Confirmed design decisions

1. LA and VA share one top-level `ActionProposal`; `decision_kind` selects a
   typed payload for direction, target, waypoint, or terminal parameters.
2. Envelopes contain ID references only. Canonical storage does not duplicate
   fully resolved belief or evidence records.
3. v1 uses categorical evidence/hypothesis assessment. Numeric confidence is
   optional until a calibration protocol exists.
4. An L1 legacy adapter converts existing trace events into L0 contracts. L2
   workflows do not interpret legacy field layouts.
5. The stable vocabulary reserves seven hypothesis types, while the current
   implementation and experiment scope activates only
   `instruction_mismatch`.
6. Historical hypothesis state is addressed by
   `hypothesis_id + through_transition_id`; step alone is not a revision key.
7. Correctness-sensitive consumers hard-reject unsupported exact schema
   versions. Non-authoritative observability consumers may skip only with an
   audit record.
8. Schema 1.x remains historical/observational. Experimental schema 2.0
   records enforced recovery/interaction candidates with an explicit
   execution disposition; it cannot carry LA/VA authority.
