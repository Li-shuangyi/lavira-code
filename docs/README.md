# Mis-VLN documentation

This is the active documentation entry point. Project direction, criteria, and
confirmed decisions remain authoritative in [`../../ISA.md`](../../ISA.md).

## Start here

- [Documentation manager](MANAGER.md) — read this before creating or organizing
  documentation; it defines ownership, placement, and update rules.
- [Current system](CURRENT_SYSTEM.md) — compact description of current runtime
  behavior, evidence, and known limits.
- [LaViRA runbook](LAVIRA_RUNBOOK.md) — run, inspect, monitor, stop, and debug.
- [Artifact layout](ARTIFACT_LAYOUT.md) — Experiment/Run hierarchy and paths.
- [Reconstruction](reconstruction/README.md) — active architecture, contracts,
  and current follow-up.
- [Decision index](DECISION_INDEX.md) — generated navigation into authoritative
  ISA decisions.
- [Environment setup](UV_SETUP.md) — local Python and Habitat installation.

## Current phase

The unified recovery execution architecture is implemented and EXP-092
completed 90/90 Runs with a bounded positive mechanism-versus-injected signal
on its frozen 30-episode cohort. Current work is limited to the documented
evidence-conflict closure and aggregate observability repair; repeatability,
other mismatch types, and population-wide effectiveness remain open.

## Documentation policy

- Active documents describe current behavior or the next approved gate.
- ISA records project-level consensus and completion state.
- Protocols and experiment registry identify registered evidence.
- Detailed historical proposals and superseded behavior live under
  [`archive/`](archive/README.md).
- Archiving preserves evidence; it never changes historical experiment claims.
