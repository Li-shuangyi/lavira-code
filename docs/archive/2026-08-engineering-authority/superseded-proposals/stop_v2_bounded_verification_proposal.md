# STOP v2 Bounded Verification Proposal

Status: **proposed implementation plan; not yet an ISA decision, protocol, or
implementation authorization**

The project-level source of truth is [`../../../ISA.md`](../../../ISA.md).
This document records the STOP redesign agreed in discussion so that a later
Codex session can implement it without reconstructing the design from chat.
Promotion into the project direction still requires an explicit ISA decision.

## Problem

The current terminal policy correctly separates a model STOP proposal from
environment STOP authority, but it makes four imperfect predicates jointly
mandatory:

1. the goal region is identified in the image;
2. the projected goal-region footprint is reachable;
3. the agent occupies that footprint;
4. the LA-to-VA terminal transition is continuous.

This conjunction fails closed, but it also gives every noisy producer veto
power. A valid STOP can remain blocked because an object-surface bbox does not
represent a legal standing position, depth projection is incomplete, online
traversability disagrees with the retained footprint, or final-TODO state lags
behind the physical situation.

EXP-109 and EXP-110 each delivered the complete recovery lifecycle on 3/3
frozen sequences with zero authority violations, but each achieved Success on
only 1/3. The failures do not support one universal cause: ep454 reached the
oracle success region and later moved away, while ep1148 ended at 3.112 m after
terminal-chain difficulty. These results show that lifecycle correctness alone
does not close recovery navigation and STOP, and that replacing one geometry
condition is not yet evidence of a general solution.

## Vision

STOP is a small, bounded terminal decision rather than a second navigation
system. The model may propose completion, a fresh observation checks that
proposal, a few strong contradictions protect correctness, and multiple
independent forms of support may authorize termination. Uncertainty is handled
within three evidence-bearing attempts and never returns the agent to
unbounded ordinary exploration.

## Out of Scope

- This proposal does not replace canonical objective, version, snapshot,
  command, outcome, or environment-action transaction guarantees.
- It does not use Habitat `distance_to_goal`, Success, or goal coordinates at
  runtime.
- It does not redesign general NAVIGATE, mismatch detection, When-to-Ask,
  trusted-answer consumption, or canonical objective replacement.
- It does not add a learned distance estimator, calibrated confidence model,
  new dependency, or episode-specific exception.
- It does not claim population effectiveness from EXP-109/110 or from a future
  three-sequence development gate.
- It does not treat three repeated model calls over unchanged evidence as three
  verification attempts.

## Principles

1. **Proposal is not authority.** LA/VA may propose STOP; only the terminal
   workflow may authorize or terminate it.
2. **Strong contradictions guard the boundary.** A small set of explicit
   contradictions may veto STOP. Missing weak evidence must not silently become
   a contradiction.
3. **Support is substitutable.** Visual, semantic-progress, proximity, and
   temporal-continuity evidence may support one another; they are not all
   mandatory hard gates.
4. **Geometry is evidence, not truth.** Geometry may support proximity, expose
   clear distance conflict, or choose a bounded approach action. Occupying an
   object-derived footprint is not universally required.
5. **Every retry buys information.** A new attempt requires a fresh view,
   audited heading change, bounded translation, or materially newer state.
6. **Terminal mode is sticky and bounded.** Once STOP verification begins, the
   system does not resume open-ended exploration. It resolves within three
   attempts.
7. **Uncertainty is explicit.** A best-effort STOP is distinguishable from an
   evidence-supported STOP in traces and evaluation.

## Constraints

- Retain the current single canonical task-state owner and version-bound action
  transaction.
- A STOP command must remain bound to the active objective, route version,
  proposal identity, terminal snapshot digest, and accepted disposition.
- Any objective replacement, state refresh, or movement after authorization
  invalidates that authorization and requires a fresh proposal.
- Old-objective evidence cannot support a replacement-objective STOP.
- Dialogue/recovery STOP validation remains in force.
- Runtime oracle leakage remains forbidden.
- The terminal workflow may request only bounded orientation or translation;
  it must not create a parallel general navigation policy.
- Budget exhaustion must produce exactly one terminal outcome and one
  environment termination action.

## Goal

Implement a STOP policy that combines a model proposal, fresh verification,
strong contradiction vetoes, substitutable support evidence, and a maximum of
three evidence-bearing attempts, while preserving canonical state and action
authority and preventing both indefinite verification loops and unsupported
unconditional STOP.

## Proposed policy

### 1. STOP proposal

LA/VA may propose STOP when at least one of the following is true:

- the final target is visible and appears reasonably close;
- the final instruction action is complete and the current scene matches the
  described destination;
- the agent has reached a previously confirmed target vicinity and further
  movement has no identified terminal benefit.

The proposal carries the current canonical objective identity and a structured
description of the observed target. It does not itself authorize an
environment action.

### 2. Fresh verification

The first verification collects a fresh four-direction panorama, or the
smallest equivalent set of views that covers the current heading and unseen
terminal directions. The verifier answers two separate questions:

1. What evidence supports that this is the instructed terminal state?
2. Is there any explicit evidence that this is not the instructed terminal
   state?

The verifier must return typed support and contradiction facts. It must not
return a single unconstrained confidence score or directly dispatch STOP.

### 3. Strong contradiction set

The initial strong contradiction set is deliberately small:

- `wrong_target`: fresh evidence identifies a target inconsistent with the
  active canonical objective;
- `clearly_far`: available geometry supports that the final target is not yet
  within a reasonable stopping vicinity;
- `required_route_action_missing`: a materially necessary final route action
  remains unexecuted and current observation does not independently show the
  destination has already been reached;
- `stale_or_unbound_proposal`: proposal, evidence, objective, route, or
  snapshot identity no longer matches current canonical state;
- `unresolved_objective_conflict`: STOP depends on an unresolved mismatch or
  an answer not yet consumed into canonical state.

`unknown`, missing geometry, final-TODO pending by itself, and failure to enter
an object-derived footprint are not strong contradictions.

### 4. Substitutable support set

The following independent facts may support STOP:

- `target_visible`: the correct final target is visible in a fresh view;
- `terminal_relation_matches`: the observed spatial relation matches the
  instruction, such as in front of, beside, at, or inside the destination;
- `proximity_near`: geometry supports a reasonable stopping vicinity;
- `terminal_action_complete`: the final instruction action is grounded by
  current or recent fresh evidence;
- `approach_converged`: a bounded terminal approach produced no remaining
  actionable terminal displacement;
- `fresh_temporal_continuity`: newer observation remains consistent with the
  same objective and terminal scene.

Authorization uses a named policy over these facts. The first implementation
must use a transparent categorical rule, not a tunable numeric score. A
reasonable initial rule is:

```text
ALLOW supported STOP when:
  no strong contradiction exists
  AND at least two support facts exist
  AND at least one support fact is fresh visual or proximity evidence.
```

This rule was frozen for the EXP-111 successor line and retained unchanged
through EXP-121. It may be changed only through a new protocol identity, not
tuned during a Run.

### 5. Three-attempt terminal protocol

An attempt counts only when it consumes materially newer evidence.

#### Attempt 1 — fresh observation

- Freeze the active objective and enter terminal mode.
- Collect the fresh terminal views.
- Evaluate contradictions and support.
- If authorized, execute an `evidence_supported` STOP.
- If contradicted, proceed to the smallest corrective attempt.
- If merely insufficient, choose a new view or bounded approach that can
  resolve a named missing fact.

#### Attempt 2 — directed correction

- Execute at most one bounded heading sequence or one bounded translation
  toward a typed terminal approach target.
- Collect fresh evidence after the action.
- Re-evaluate using the same frozen policy and current canonical snapshot.
- If authorized, execute an `evidence_supported` STOP.
- Otherwise proceed to the final attempt without returning to ordinary
  exploration.

#### Attempt 3 — terminal adjudication

- Collect the final fresh observation after any directed correction.
- If the normal support rule passes, execute `evidence_supported` STOP.
- If a strong contradiction remains, terminate as
  `terminal_verification_contradicted` with Success forced to zero.
- If no strong contradiction exists but support remains below the normal
  threshold, execute a benchmark-only `best_effort_residual_uncertainty` STOP.

The best-effort branch is not equivalent to supported completion. It must have
its own disposition, reason, evidence references, and aggregate reporting. It
is permitted only in a registered benchmark configuration; a real-world robot
configuration must safe-terminate instead.

### 6. Decision table

| Fresh support | Strong contradiction | Attempt | Result |
|---|---|---:|---|
| policy threshold met | none | 1–3 | evidence-supported STOP |
| insufficient | none | 1–2 | directed verification |
| any | present and correctable | 1–2 | directed correction |
| any | present | 3 | contradicted terminal failure |
| insufficient | none | 3 | benchmark best-effort STOP |
| insufficient | none | 3, real robot | safe terminal failure |

## Geometry contract

STOP v2 does not require a full object/approach/stopping-region ontology in its
first implementation. Geometry exposes only a compact terminal assessment:

```text
proximity: near | far | unknown
approach_target: optional map cell
provenance: observation, bbox, depth samples, pose, map revision
```

- `near` is one support fact.
- `far` may become `clearly_far` only when its required provenance and
  reliability checks pass.
- `unknown` neither supports nor contradicts STOP.
- `approach_target` may guide Attempt 2 but grants no STOP authority.
- A target or object footprint may remain available diagnostically, but agent
  occupancy of that footprint is not a universal terminal prerequisite.

The first implementation should reuse the existing depth, pose, map, and
spatial kernel where valid. It must not preserve the old hard-occupancy rule
under a renamed predicate.

## State and trace contract

Terminal state records:

- objective, route, proposal, and snapshot identity;
- attempt number and evidence-newness basis;
- support facts and their evidence IDs;
- contradiction facts and their evidence IDs;
- requested corrective action and outcome;
- final disposition:
  `evidence_supported`, `best_effort_residual_uncertainty`,
  `terminal_verification_contradicted`, or operational failure;
- whether an environment STOP was dispatched;
- whether benchmark metrics were forced to failure.

Only one component owns attempt count and terminal disposition. Model prose,
geometry producers, and the main loop cannot increment the budget independently.

## Criteria

- [x] STOP-V2-1: A model STOP proposal produces no environment action before a
  version-bound terminal disposition is accepted.
- [x] STOP-V2-2: The policy distinguishes support, strong contradiction, and
  unknown; unknown alone never appears as a contradiction.
- [x] STOP-V2-3: At least two support facts including fresh visual or proximity
  support authorize an evidence-supported STOP when no contradiction exists.
- [x] STOP-V2-4: Each retry records a fresh observation or audited terminal
  action outcome; an unchanged repeated model call does not consume an attempt.
- [x] STOP-V2-5: Terminal mode produces at most three evidence-bearing attempts
  and never resumes unbounded ordinary exploration.
- [x] STOP-V2-6: A strong contradiction on Attempt 3 produces one terminal
  failure, one environment termination action, and Success forced to zero.
- [x] STOP-V2-7: Residual uncertainty without contradiction on Attempt 3 uses
  `best_effort_residual_uncertainty` only when benchmark mode explicitly
  enables it.
- [x] STOP-V2-8: Real-world mode never executes best-effort STOP under residual
  uncertainty.
- [x] STOP-V2-9: Geometry `near` supports, `far` may contradict, and `unknown`
  is neutral; object-footprint occupancy is not mandatory.
- [x] STOP-V2-10: Movement or canonical-state change after authorization
  invalidates the STOP and dispatches no stale action.
- [x] STOP-V2-11: Objective replacement invalidates all old terminal evidence,
  corrective targets, and authority.
- [x] STOP-V2-12: One accepted STOP dispatches exactly one Habitat STOP action
  and closes exactly one command outcome transaction.
- [x] STOP-V2-13: Existing Ask, answer-consumption, objective replacement,
  authority-isolation, and action-transaction regression tests remain green.
- [x] STOP-V2-14: Anti: no runtime code reads Habitat goal coordinates,
  `distance_to_goal`, Success, or Oracle Success to decide STOP.
- [x] STOP-V2-15: Anti: three unchanged model calls cannot trigger best-effort
  STOP or exhaust the terminal budget.
- [x] STOP-V2-16: Anti: geometry, a model response, or main-loop fallback cannot
  dispatch STOP without the terminal workflow disposition.

### Criterion evidence audit — 2026-08-25

| Criteria | Current-state evidence | Verdict |
|---|---|---|
| STOP-V2-1, 10–12, 16 | Version/pose-bound authority checks and projection tests; EXP-119 closed one live Habitat STOP command/outcome; EXP-121 invalidated stale authority with zero dispatch | proved for the implemented contract |
| STOP-V2-2–5, 7–8, 15 | `test_terminal_stop_v2`, `test_terminal_stop_enforcement`, EXP-117 machine trace, and EXP-121 controlled branches | proved |
| STOP-V2-6 | EXP-121 `early_contradicted`: three attempts, one terminal command/outcome, zeroed Success/SPL/SDTW | proved in controlled production-component integration |
| STOP-V2-9 | Geometry fixtures cover boundary-near outside the footprint, explicit reliable-far threshold, and neutral unknown | proved deterministically |
| STOP-V2-13 | Latest targeted run passed 91/91, including Ask/requery, canonical state, authority, and action transactions | proved for affected regressions |
| STOP-V2-14 | Static runtime-source audit found no goal-coordinate or post-outcome metric dependency in STOP evidence, workflow, projection, or dispatch paths | proved by source audit |

The checkboxes record implementation-contract completion, not navigation
effectiveness. EXP-119 supplies the target-near live-Habitat branch. EXP-121
supplies controlled production-component integration for early contradiction,
benchmark residual, real-world residual, and stale authority. Those controlled
branches must not be reported as live-Habitat observations.

## Test strategy

### Deterministic policy matrix

Cover at minimum:

- two supports plus fresh visual, no contradiction → supported STOP;
- one support, no contradiction → verification;
- unknown geometry plus sufficient non-geometric support → supported STOP;
- `far` with valid provenance → contradiction;
- final TODO pending plus fresh terminal visual support → not automatically a
  contradiction;
- stale objective/snapshot → rejected without action;
- third-attempt contradiction → terminal failure;
- third-attempt residual uncertainty in benchmark mode → labeled best-effort
  STOP;
- the same state in real-world mode → safe terminal failure;
- repeated identical evidence → no attempt increment.

### Geometry counterexamples

Use deterministic fixtures for:

- agent correctly in front of an object but outside its object footprint;
- bbox with background-depth contamination;
- no valid depth samples;
- footprint with no traversable intersection;
- correct near evidence from an alternative spatial relation;
- approach target blocked or invalidated after map revision.

### Transaction and integration checks

- supported STOP dispatches once;
- best-effort STOP dispatches once and remains separately labeled;
- contradicted terminal failure terminates once and forces failure metrics;
- state mutation between authorization and dispatch produces zero action;
- trusted objective replacement invalidates the complete terminal state;
- deferred STOP cannot be projected into ordinary navigation except through a
  typed Attempt-2 corrective action.

### Live development gate

Only after deterministic and full regression checks pass, pre-register a new
identity Level-1 experiment. Reuse frozen known-positive sequences only if the
protocol can prove source and code compatibility; otherwise generate fresh
sources before treatment. The minimum live gate should distinguish:

- early/incorrect STOP rejection;
- target-near supported STOP;
- residual-uncertainty terminal adjudication;
- no duplicate or stale STOP execution;
- bounded completion within three attempts.

The development gate may establish lifecycle reachability and bounded
feasibility only. A navigation-effectiveness claim still requires a frozen
population comparison with precommitted success, false-STOP, missed-STOP,
question, path-length, and efficiency metrics.

## Implementation slices

1. **Policy vocabulary and counterexamples**
   - Add typed support, contradiction, unknown, attempt, and final-disposition
     contracts.
   - Write the deterministic policy matrix and geometry counterexamples before
     changing runtime behavior.

2. **Bounded terminal state machine**
   - Make one workflow own attempt counting, evidence-newness, correction
     requests, and terminal disposition.
   - Preserve existing objective/snapshot/action transaction binding.

3. **Support/contradiction aggregation**
   - Replace the four-predicate hard conjunction with the frozen categorical
     policy.
   - Retain explicit provenance and reproducibility checks.

4. **Geometry adapter**
   - Expose `near | far | unknown` and an optional corrective target.
   - Remove object-footprint occupancy as a universal authorization condition.

5. **Fresh-view and directed-correction integration**
   - Route Attempts 1–3 through new evidence or audited movement.
   - Prevent a return to unbounded ordinary exploration.

6. **Terminal disposition and reporting**
   - Separate supported, best-effort, contradicted, and operational outcomes.
   - Preserve exactly-once environment and metric closure.

7. **Regression and registered experiment**
   - Run targeted tests, affected regressions, full suite, static checks, and
     oracle-leakage audit.
   - Pre-register the bounded Level-1 experiment before any GPU/API Run.

## Required verification before implementation completion

- Targeted STOP v2 policy, geometry, state, and transaction tests pass.
- Existing recovery/Ask and architecture regression tests pass.
- Full unit suite passes with no new unexpected skip or historical-artifact
  substitution.
- Module compilation and `git diff --check` pass.
- Static search confirms no new runtime oracle dependency.
- A machine-readable trace demonstrates each terminal disposition and proves
  no attempt was consumed without new evidence.
- A registered Level-1 experiment reaches its precommitted lifecycle and
  bounded-completion gate without authority violation.

Implementation completion does not itself establish navigation benefit or
general STOP effectiveness.

### Verification record — 2026-08-25

- Targeted STOP, geometry, state, transaction, and Ask/recovery regressions:
  91/91 passed on the current working tree.
- Full unit discovery: 533 tests; 530 passed, 2 expected skips because accepted
  EXP-008 artifacts are absent from this checkout, and 1 historical snapshot
  lock failed. The failure is
  `test_exp082_protocol.test_registered_tree_snapshot_matches`: EXP-082 pins
  its historical `c9439d83...` source tree while the current development tree
  is `1c3d5abc...`. The historical protocol/hash was not rewritten.
- EXP-117 passed the five deterministic dispositions and semantic
  evidence-newness trace contract.
- EXP-119 passed 11/11 precommitted STOP-only gates in one live Habitat
  target-near sequence, including exactly-once STOP and matched outcome.
- EXP-121 passed the four precommitted controlled production-component
  branches: early contradiction, benchmark residual, real-world safe failure,
  and objective-replacement authority invalidation.
- The combined evidence establishes the implemented bounded STOP contract. It
  does not establish navigation benefit, population effectiveness, or that the
  three non-positive branches have been observed under live Habitat dynamics.

## Decisions captured by this proposal

- Prefer a small number of strong contradiction vetoes over an expanding set
  of weak mandatory predicates.
- Treat support evidence as substitutable rather than universally conjunctive.
- Retain proposal/authority separation and versioned transaction safety.
- Reduce geometry to proximity and bounded correction evidence for v1.
- Resolve terminal verification within three evidence-bearing attempts.
- Permit benchmark-only best-effort STOP on the third attempt when uncertainty
  remains but no explicit contradiction exists.
- Never use the benchmark best-effort branch for real-world robots.

## Open decisions before ISA promotion

1. Define a globally registered operational threshold for `proximity=far` if
   live runtime should emit it. The implementation fails closed to `unknown`
   unless an explicit positive reliable threshold is supplied; no 1.5 m value
   has been silently frozen.
2. Freeze tighter protocol-unit limits for Attempt-2 translation and heading
   if the current existing bounded navigation action is insufficient for a
   later population experiment.
3. Decide whether live-Habitat coverage of the non-positive branches is needed
   before ISA promotion. EXP-121 covers them through controlled production
   components, not live dynamics.
4. Name the ISA criteria/decision IDs when this proposal is promoted; do not
   reuse or silently revise historical R4/EXP identities.
