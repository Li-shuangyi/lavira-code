# EXP-127/128 vision-source availability result

## Outcome

EXP-127 passed the deterministic production-boundary contract and EXP-128
passed the live three-sequence Level-1 gate. The implementation now separates
visual parsing failure, an untestable view, and visual ambiguity; none is
treated as negative landmark evidence.

## Verified behavior

- A malformed visual response receives exactly one deterministic same-frame
  structural repair. Repair exhaustion becomes typed, evidence-neutral
  `parse_failure`.
- `parse_failure`, `not_testable`, and `ambiguous` request a materially
  different orientation or location.
- The third consecutive indeterminate result records one
  `visual_source_unavailable` edge. A later determinate result restores source
  availability.
- Only explicit `observed` or `not_observed` results enter landmark quorum.

EXP-128 retained the frozen cohort, prefixes, order, scripted answer,
canonical replacement, STOP-v2, and 3 observations / 2 sources / 2 locations.
All three Runs were operationally complete and had determinate visual results.
ep643 and ep1148 reached quorum and passed every required Ask, replacement,
state, transaction, snapshot, authority, and STOP-v2 gate. ep454 did not reach
quorum and safely did not Ask. Its visual source became unavailable once while
language evidence accumulated across four locations, demonstrating that the
current detector does not silently waive source diversity.

## Claim boundary and next gate

This establishes live visual-source availability and conditional recovery
delivery on three frozen enriched sequences only. It does not establish
trigger precision/recall, false-Ask rate, population effectiveness,
statistical significance, generalization, or production readiness.

The ep454 trace isolates the next design question: whether a formally audited
cross-location single-source fallback should receive Ask authority after the
visual source is explicitly unavailable. That would change trigger policy and
must be specified and tested independently; EXP-128 does not authorize a
global 3/2/2→2/2/2 threshold change.

Evidence: `artifacts/experiments/EXP-127/summary.json` and
`artifacts/experiments/EXP-128/summary.json`.
