# Mis-VLN active reconstruction

The project-level source of truth is [`../../../ISA.md`](../../../ISA.md).
This directory contains only the active reconstruction surface.

## Active documents

- [Target architecture](target_architecture.md) — stable Evidence/Authority
  foundation and dependency direction.
- [Unified Recovery Execution Architecture v2](unified_recovery_execution_architecture_v2.md) —
  current canonical state, action/outcome transaction, recovery, spatial, and
  STOP architecture.
- [Evidence Envelope Data Contracts](evidence_envelope_contracts.md) — active
  evidence, belief, proposal, Gate, and outcome contracts.
- [EXP-092 validation follow-ups](exp092_validation_followups.md) — current
  bounded result, known conflict/path-length issues, scoped repairs, and the
  proposed successor verification sequence.
- [EXP-008 behavioral baseline v2](exp008_behavioral_baseline_v2.json) — frozen
  machine-readable compatibility baseline.

## Historical reconstruction

R1–R4 proposals, completion reports, the stable-v1 freeze record, and the
2026-07-30 system snapshot are preserved under
[`../archive/2026-07-reconstruction-r1-r4/`](../archive/2026-07-reconstruction-r1-r4/).
They remain audit evidence but are not current implementation guidance.

## Status vocabulary

- `active`: describes the current implementation or next registered repair.
- `stable`: verified compatibility or architecture boundary still depended on.
- `experimental`: implemented and verified only for a bounded claim.
- `historical`: preserved evidence that no longer defines current behavior.
