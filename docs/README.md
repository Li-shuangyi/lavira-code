# Mis-VLN Documentation

This is the active documentation entry point. Project direction, criteria, and
confirmed decisions remain authoritative in
[`../../ISA.md`](../../ISA.md).

## Start here

- [Current system](CURRENT_SYSTEM.md) — active injection, evidence, recovery,
  replay, and failure semantics
- [LaViRA runbook](LAVIRA_RUNBOOK.md) — run, inspect, monitor, stop, and debug
- [Artifact layout](ARTIFACT_LAYOUT.md) — Experiment/Run hierarchy and paths
- [Environment setup](UV_SETUP.md) — local Python and Habitat installation
- [Reconstruction](reconstruction/README.md) — active architecture, contracts,
  completed R1/R2 boundary, and R3 review

## Documentation policy

- Active documents describe only the current system and current review gate.
- The project ISA records project-level consensus and completion state.
- Experiment registry entries identify accepted experiment evidence.
- Detailed historical proposals, reports, and superseded mechanisms live under
  [`archive/`](archive/README.md) and are not default context.
- Archiving preserves evidence; it does not keep historical behavior active.

## Current phase

R1 and R2 are complete as representation, Shadow Gate, recovery/interaction
boundary, and compatibility work. Schema 1.2 remains experimental. R3
Selective Enforcement is accepted through R3.3a for its bounded
authority-isolation and operational-integration claims; LA/VA remain Shadow.
The next review gate is R4 terminal-evidence design, beginning with a typed
terminal-evidence contract and the smallest coherent candidate: selective STOP
enforcement with bounded deferral while ordinary NAVIGATE proposals remain
under LaViRA authority.
