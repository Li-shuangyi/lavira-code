# Mis-VLN Reconstruction

The project-level source of truth is
[`../../../ISA.md`](../../../ISA.md).

## Active documents

- [Target architecture](target_architecture.md) — stable v1 Evidence/Authority
  Subarchitecture
- [Unified Recovery Execution Architecture v2](unified_recovery_execution_architecture_v2.md) —
  versioned canonical state, action/outcome transaction, retryable recovery,
  unified spatial semantics and immutable STOP snapshot; successor Level-1
  experiment pending
- [Architecture freeze v1](architecture_freeze_v1.md) — ISC-14/14.2
  complete, 233-test regression and canonical verifier entry points
- [Evidence Envelope Data Contracts](evidence_envelope_contracts.md) —
  stable v1 selection contract plus bounded schema-2/schema-3 authority
- [R1–R2 completion](r1_r2_completion.md) — verified active summary
- [R3 Selective Enforcement proposal](r3_selective_enforcement_proposal.md) —
  confirmed and accepted through R3.2; LA/VA remain Shadow
- [R3.3 Live Navigation Experiment proposal](r3_live_navigation_experiment_proposal.md) —
  R3.3a accepted as one bounded live operational smoke; R3.3b deferred
- [R3 retrospective](r3_retrospective.md) — root-cause evidence complete;
  corrective actions remain pending R4 review and do not yet change behavior
- [R4 Terminal Evidence proposal](r4_terminal_evidence_proposal.md) —
  contract, selective STOP authority, and four-stage producer architecture
  confirmed; one controlled live conflicting STOP deferral followed by
  strict supported same-region STOP execution is accepted, while navigation
  benefit and general effectiveness remain open
- [EXP-008 behavioral baseline v2](exp008_behavioral_baseline_v2.json) —
  current frozen machine-readable baseline

## Status vocabulary

- `stable`: reviewed compatibility or architecture boundary
- `experimental`: implemented and verified for a bounded claim, not promoted
  to stable
- `proposed`: awaiting joint review and not authorized for implementation
- `archived`: historical audit evidence, not active behavior

## Historical detail

Detailed R1/R2 proposals, verification reports, and the superseded baseline v1
are preserved under
[`../archive/2026-07-r0-r2/reconstruction/`](../archive/2026-07-r0-r2/reconstruction/).

Routine work should load this index and only the active target document.
