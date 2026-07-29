# Mis-VLN Reconstruction

This directory contains reviewable reconstruction artifacts. The project-level
source of truth remains [`../../../ISA.md`](../../../ISA.md).

## Review states

- `frozen`: extracted from an accepted run and protected by a deterministic
  check.
- `proposed`: ready for joint review, but not yet a project decision.
- `stable`: reviewed and accepted as a compatibility boundary.
- `experimental`: implemented for evaluation without changing the stable
  contract.

## Current artifacts

- [EXP-008 behavioral baseline](exp008_behavioral_baseline.json) — `frozen`
- [Target architecture](target_architecture.md) — `stable`
- [Evidence Envelope Data Contracts](evidence_envelope_contracts.md) —
  `stable`

Architecture and contract v1 were explicitly confirmed by ShuangYi on
2026-07-29. Later incompatible changes require another reviewed major version.
