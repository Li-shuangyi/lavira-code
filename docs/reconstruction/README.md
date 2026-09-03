# Mis-VLN active reconstruction

The project-level source of truth is [`../../../ISA.md`](../../../ISA.md).
This directory retains stable contracts and compatibility entry points.
Current architecture is owned by [`../../../docs/engineering/`](../../../docs/engineering/).

## Active documents

- [Evidence Envelope Data Contracts](evidence_envelope_contracts.md) — active
  evidence, belief, proposal, Gate, and outcome contracts.
- [EXP-008 behavioral baseline v2](exp008_behavioral_baseline_v2.json) — frozen
  machine-readable compatibility baseline.

All other Markdown files in this directory are compatibility redirects to
their preserved historical versions and the current authority where relevant.

## Historical reconstruction

R1–R4 proposals, completion reports, the stable-v1 freeze record, and the
2026-07-30 system snapshot are preserved under
[`../archive/2026-07-reconstruction-r1-r4/`](../archive/2026-07-reconstruction-r1-r4/).
They remain audit evidence but are not current implementation guidance.
The 2026-08 authority consolidation is preserved under
[`../archive/2026-08-engineering-authority/`](../archive/2026-08-engineering-authority/).

## Status vocabulary

- `active`: describes the current implementation or next registered repair.
- `stable`: verified compatibility or architecture boundary still depended on.
- `experimental`: implemented and verified only for a bounded claim.
- `historical`: preserved evidence that no longer defines current behavior.
