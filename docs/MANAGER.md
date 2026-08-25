# Mis-VLN documentation manager

Read this document before creating, moving, renaming, or archiving project
documentation. It governs document placement and navigation, but is not a
source of project decisions.

| Layer | Authority | Documents | Responsibility |
|---|---|---|---|
| L0 project truth | authoritative | `../../ISA.md` | goal, ISCs, features, confirmed decisions, verification |
| L0 experiment contracts | authoritative per experiment | `../experiment_protocols/*.json`, `../../experiments/registry.md` | treatment, controls, cohort, thresholds, claim boundary, evidence location |
| L0 execution contracts | authoritative for supervision | `../../HARNESS_PROTOCOL.md`, `../../harness/` | bounded execution, permissions, lifecycle, closure |
| L1 system facts | active | `CURRENT_SYSTEM.md`, `reconstruction/evidence_envelope_contracts.md` | current runtime behavior and field semantics |
| L2 workflows | active | `LAVIRA_RUNBOOK.md`, `reconstruction/unified_recovery_execution_architecture_v2.md` | operation and composed recovery workflow |
| L2 implementation follow-ups | active supporting | `reconstruction/*followups.md` | scoped defects, planned repairs, verification gates, and remaining decisions |
| L3 navigation | derived | `README.md`, `reconstruction/README.md`, `DECISION_INDEX.md` | point readers to the right authority |
| Historical evidence | immutable context | `archive/`, `../../project_规划/` | superseded proposals, plans, reports, and snapshots |

## Update rules

- A confirmed direction or claim changes ISA only after ShuangYi confirms it.
- A new experiment changes its protocol and registry entry, not this map.
- A runtime behavior change updates `CURRENT_SYSTEM.md` and the relevant active
  contract or architecture document.
- A replaced proposal moves to a dated archive collection; active indexes link
  to the collection, while historical evidence links are repaired in place.
- `DECISION_INDEX.md` is regenerated from ISA and must never be edited as an
  independent decision record.
