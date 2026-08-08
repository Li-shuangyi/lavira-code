# EXP-092 reconstruction validation follow-ups

Status: experimental evidence and scoped observability repair, 2026-08-08.

## What this code version changed

EXP-092 evaluated the reconstructed recovery runtime after two operational
repairs: rejected blocked targets no longer reach the planner, and all three
conditions use the same 48 m canonical map. The frozen 30-episode cohort
completed 90/90 Runs with 30/30 paired units, zero authority violations, and
a directional mechanism-versus-injected Success signal (12/30 versus 3/30;
10 paired wins, 1 loss, 19 ties).

The result validates the bounded path from mismatch detection through trusted
answer consumption, objective replacement, route invalidation, and navigation
outcome. It does not validate every evidence branch, repeatability, other
mismatch types, or population-wide effectiveness.

## Observed issues

1. `landmark_mismatch_opportunity` means the injected landmark first became
   testable. It is emitted before detector classification and does not mean a
   mismatch was detected. Of 23 EXP-092 opportunities, 20 activated recovery;
   ep531 correctly did not activate because all 14 relevant observations saw
   the landmark.
2. ep1092 and ep447 accumulated simultaneous positive and negative quorums.
   Both remained `conflicting=true`, `verification_needed=true`, and
   `detected=false`, so neither activated recovery. Their verification paths
   did not converge before episode termination. This conflict-resolution
   branch is not yet validated as closed.
3. Raw Runs contain non-zero `path_length`, but `aggregate_exp087.load_run`
   omitted it and the shared evaluation summary silently substituted zero.
   Audited raw means are Normal 21.818 m, Injected 28.748 m, and Mechanism
   33.442 m. The erroneous zero did not affect the registered primary outcome.

## Scoped repair in this version

- Preserve `path_length` in population-comparison records.
- Represent a missing aggregate metric as unavailable instead of zero.
- Report testable opportunities separately from activations and unresolved
  evidence conflicts; label the Dashboard accordingly.

Existing EXP-092 artifacts remain immutable. Corrected aggregate fields require
regeneration from the preserved Runs under a successor reporting action.

## Planned conflict-branch repair

1. Pre-register the expected outcome for positive/negative quorum conflict:
   continue bounded verification, activate with explicit conflict context, or
   block terminal completion. This is a mechanism decision, not an
   observability patch.
2. Add deterministic traces for observed-only, negative-only, resolved
   conflict, and unresolved-conflict-at-STOP cases.
3. Implement the selected policy at the existing evidence workflow/Gate seam;
   do not add a second recovery path.
4. Run targeted unit and replay checks, then a fresh successor experiment.
   EXP-092 remains the evidence for the current code snapshot.

## Proposed verification sequence

Do not immediately repeat the 30 × 3 population evaluation. First establish
that the repaired conflict branch is correct, then decide whether its
navigation signal justifies a larger experiment.

### Layer 1 — local deterministic verification

Add approximately 12–16 focused tests without GPU or API use:

- detector cases: positive-only, negative-only, resolved conflict, and
  persistent conflict;
- workflow/Gate cases: bounded verification, finite termination, preservation
  of unresolved conflict, registered STOP handling, continuation after
  resolution, and closed authority/state transactions;
- reporting cases: real `path_length`, unavailable missing metrics, separation
  of testable opportunity from detected mismatch, and unresolved-conflict
  counts.

All focused tests and affected regressions must pass before live execution.

### Layer 2 — three-Run live gate

Register a successor development protocol with exactly three 500-step Runs:

1. ep531 is the negative control: the landmark remains observed, recovery does
   not activate, and the episode may complete normally.
2. ep1092 exercises evidence conflict and must reach an explicit bounded
   conflict-resolution outcome.
3. ep447 exercises evidence conflict followed by a premature STOP proposal;
   unresolved conflict must not disappear or pass STOP without the registered
   handling path.

The gate requires 3/3 operational completion, zero authority violations, no
false activation on ep531, complete conflict-resolution lifecycle evidence on
ep1092 and ep447, no unbounded verification loop, and STOP behavior matching
the pre-registered policy. These Runs validate lifecycle correctness only.

### Layer 3 — at most five formal Runs

Only after the live gate passes, execute at most five fixed mechanism Runs:
ep1092, ep447, and three additional episodes selected before observing their
successor outcomes. Keep the 500-step horizon, trusted scripted answer, and
terminal authority unchanged. Do not replace episodes or tune thresholds from
intermediate outcomes.

Report conflict resolution, false activations, Success, SPL, nDTW, steps,
`path_length`, route invalidation, and action-transaction closure. This stage
can support only a bounded usable-signal claim, not population effectiveness.

The total live budget is at most eight Runs: three gate Runs plus five formal
Runs. A new 30 × 3 repeatability experiment is considered only if both stages
pass.

## Decision required before implementation

Pre-register the behavior when unresolved conflict reaches a STOP proposal.
The recommended policy is: perform bounded autonomous verification first; if
the conflict remains unresolved, request help; before the answer is consumed,
reject STOP based on the conflicting objective. Alternatives are immediate Ask
or unconditional STOP rejection. Selecting among them changes mechanism
semantics and therefore requires explicit confirmation before implementation.
