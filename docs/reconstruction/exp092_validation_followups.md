# EXP-092 reconstruction validation follow-ups

Status: EXP-093–096 complete; conflict treatment delivery remains unverified,
2026-08-22.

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

## Confirmed conflict policy

ShuangYi confirmed the following mechanism semantics on 2026-08-08:

1. Before conflict classification, the existing multi-source, multi-location,
   temporal quorum is the bounded autonomous-observation stage. Incomplete
   evidence may continue ordinary observation without claiming a mismatch.
2. Once both positive and negative quorums hold and `conflicting=true`, the
   system immediately enters the existing Ask lifecycle with explicit conflict
   context. There is no additional post-conflict autonomous-verification retry
   and no new conflict retry counter.
3. A conflict identity may activate one query at a time; invalid or unavailable
   answers follow the existing dialogue re-query and question-budget policy.
4. Until a valid answer is consumed into canonical task state, reject every STOP
   whose authority depends on the conflicting objective. If no valid source or
   question budget remains, terminate safely instead of looping.
5. A consumed trusted answer atomically replaces the canonical objective and
   invalidates old objective-bound grounding, route, progress, pending
   commands, and terminal authority. STOP becomes eligible only from fresh
   evidence bound to the replacement objective version.

EXP-092 remains immutable evidence for its original code snapshot. The policy
was implemented for EXP-093 and carried unchanged through its operational
successors. EXP-095 completed all three fixed mechanism Runs, but ep1092 and
ep447 did not realize the registered conflict lifecycle; the policy therefore
remains unverified as delivered live treatment.

## Successor outcome

- EXP-093 created no fresh Run because its fixed remote GPU remained occupied
  until the absolute deadline.
- EXP-094 moved the unchanged gate to local GPU 0 and exposed two experiment
  control defects: ordinary mismatch Ask attribution on ep531 and exceptional
  handling of an operationally complete nondelivery on ep1092.
- EXP-095 repaired only those control semantics and completed ep531, ep1092,
  and ep447. ep531 delivered the ordinary-mismatch recovery lifecycle;
  ep1092 and ep447 were recorded as `not_delivered`. The aggregate is complete
  with scientific `verdict=gate_failed`.
- EXP-096 verified that this complete negative scientific verdict exits zero
  and closes Harness operationally complete. No navigation Run was repeated.

The frozen lightweight verification sequence is closed. A further live attempt
requires a new experiment identity and must target the open known-positive
Level-1 treatment-delivery gate in ISC-31.2/ISC-33; it must not be represented
as a continuation or completion of EXP-093–096.

## Implemented conflict-branch design

The following list records the design implemented before EXP-093. It is
historical execution context, not a pending work plan.

1. Extend the existing landmark verification workflow to distinguish
   incomplete pre-conflict evidence from a newly established conflict and to
   emit a stable conflict identity; do not create a parallel recovery path.
2. Route a newly established conflict immediately through the existing query
   Gate and dialogue recovery lifecycle. Deduplicate repeated observations of
   the same conflict while preserving its question budget, provenance,
   re-query, and safe-termination rules.
3. Record quorum state, conflict identity, Ask activation, answer disposition,
   and STOP rejection in deterministic traces.
4. Reject conflict-bound STOP proposals before answer consumption. Reuse the
   existing canonical replacement transaction after a trusted answer rather
   than implementing another objective-update path.
5. Add deterministic cases for observed-only, negative-only, incomplete
   pre-conflict evidence, immediate conflict-to-Ask, duplicate suppression,
   invalid-answer re-query, unavailable-source safe termination, and
   unresolved-conflict-at-STOP.
6. Run targeted unit and replay checks, then a fresh successor experiment.

## Frozen lightweight verification sequence (closed)

The following pre-registered sequence produced EXP-093–095 and is retained to
explain the gate. It must not be relaunched under the old experiment identities.

Do not run a new 30 × 3 population evaluation. Reuse the immutable EXP-092
normal and injected Runs for the selected sequences, and execute only the
three fresh mechanism Runs needed to test the repaired branch.

### Layer 1 — local deterministic verification

Add approximately 10–14 focused tests without GPU or API use:

- detector cases: positive-only, negative-only, incomplete pre-conflict
  evidence, and simultaneous positive/negative quorum conflict;
- workflow/Gate cases: immediate conflict-to-Ask, duplicate query suppression,
  finite re-query/termination, preservation of unresolved conflict, registered
  STOP handling, canonical replacement after answer, and closed
  authority/state transactions;
- reporting cases: real `path_length`, unavailable missing metrics, separation
  of testable opportunity from detected mismatch, and unresolved-conflict
  counts.

All focused tests and affected regressions must pass before live execution.

### Layer 2 — three fresh mechanism Runs

Register a successor development protocol with exactly three fresh 500-step
mechanism Runs. Its comparison table references, but never copies or modifies,
these EXP-092 controls:

| Episode | Frozen EXP-092 normal | Frozen EXP-092 injected | Fresh mechanism purpose |
|---|---|---|---|
| 531 | `exp092-u03-ep531-normal` | `exp092-u03-ep531-injected` | negative control: observed landmark, no Ask |
| 1092 | `exp092-u24-ep1092-normal` | `exp092-u24-ep1092-injected` | first established conflict immediately Ask, then canonical replacement |
| 447 | `exp092-u26-ep447-normal` | `exp092-u26-ep447-injected` | immediate Ask and rejection of conflict-bound STOP before answer |

The gate requires 3/3 operational completion, zero authority violations, no
false activation on ep531, complete conflict-resolution lifecycle evidence on
ep1092 and ep447, no post-conflict autonomous-verification loop, no duplicate
Ask for the same conflict identity, and STOP behavior matching the registered
policy. These Runs validate lifecycle correctness only.

Report conflict resolution, false activations, Success, SPL, nDTW, steps,
`path_length`, route invalidation, and action-transaction closure against the
six frozen controls. The comparison is sequence-specific and descriptive; it
does not support population effectiveness, repeatability, statistical
significance, or generalization.

### Remote execution and resource envelope

- Execute on `nj-server-2` only.
- From launch, a server-side user-systemd unit owns the three fresh mechanism
  Runs; the local Harness supervises it and may disconnect without terminating
  or duplicating work.
- Select one idle physical GPU before launch and record its identity in the
  protocol and Run manifests; do not preempt or switch GPUs mid-experiment.
- Planned live budget is three Runs. Permit at most one experiment-wide
  fresh-ID technical retry, and only for an operationally incomplete Run;
  therefore the hard maximum is four new Runs.
- Any treatment, state, authority, source-reference, API, GPU, or artifact
  integrity failure stops the experiment. Navigation failure remains a result,
  not a technical retry trigger.
- After the three-Run gate, stop. Do not schedule five additional mechanism
  Runs or any new 30 × 3 evaluation.

## Frozen successor behavior

The successor protocol must freeze immediate Ask at the first established
positive/negative quorum conflict. It adds no post-conflict autonomous retry
parameter and does not consume `EVIDENCE_GATE.TERMINAL_MAX_VERIFICATIONS`.
Keep the existing three-question dialogue budget, 500-step episode horizon,
trusted scripted answer, canonical replacement transaction, and terminal
authority rules unchanged.
