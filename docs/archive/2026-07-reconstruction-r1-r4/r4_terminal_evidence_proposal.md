# R4 Terminal Evidence Proposal

Status: **default-off runtime wiring implemented and locally verified;
deterministic main-loop replay remains open**

The project-level source of truth is
[`../../../../ISA.md`](../../../../ISA.md), decision C-018.

## Purpose

R4 adds an evidence-sensitive authority boundary for STOP without granting the
Gate authority over ordinary NAVIGATE proposals. The policy must distinguish a
supported terminal decision from an unsupported one; it must not merely defer
every STOP.

## Confirmed proposition hierarchy

The following propositions are distinct and must not be inferred from one
another merely because they appear in the same image:

1. `landmark_visible`
2. `goal_region_identified`
3. `goal_region_reachable`
4. `agent_in_goal_region`
5. `terminal_completion_supported`

R4 v1 uses categorical assessments with explicit evidence IDs, producer,
provenance, step, and status. Numeric confidence is not required without a
calibration protocol.

## Confirmed terminal state

A terminal-evidence state must bind:

- the instruction goal and identified goal-region reference;
- vision evidence for region identification;
- decision-time geometry evidence for reachability and agent occupancy;
- the current pose reference;
- the preceding LA terminal state, including final-TODO status, LA step and
  pose, and whether movement occurred before the VA proposal;
- the derived terminal-support assessment and policy version.

Simulator `distance_to_goal` is post-decision evaluation evidence. It belongs
in `OutcomeObservation` and is never a production Gate input.

## Confirmed policy

For a STOP proposal:

- sufficient, consistent goal-region, occupancy, and LA-to-VA continuity
  evidence permits STOP;
- conflicting evidence rejects or defers STOP;
- insufficient evidence may trigger one typed `terminal_verification`;
- control then returns to a registered LaViRA candidate-generation workflow;
- the Gate never invents a NAVIGATE target.

Ordinary NAVIGATE proposals remain Shadow.

## Confirmed bounds

- At most one typed `terminal_verification` per episode.
- At most two unsupported STOP deferrals per episode.
- A further unsupported STOP ends as an ordinary failure with
  `terminal_reason=terminal_evidence_budget_exhausted`.
- Terminal-policy evaluation remains separate from general navigation-benefit
  claims.

## Confirmed producer architecture

`TerminalVerificationWorkflow` coordinates four components. It does not
generate a terminal conclusion or a movement action itself.

### `VisualGoalRegionProducer`

- Separately identifies the instruction landmark and required standing-surface
  region.
- Records their spatial relation and source evidence.
- Does not infer that the agent occupies the identified region.

### `GoalRegionGeometryBinder`

- Projects multiple valid depth samples from the standing-surface region.
- Produces a persistent local-map footprint with map, pose, projection, and
  observation provenance.
- Assesses reachability and the current agent-to-region relation.
- Does not reuse a navigation waypoint that was moved to a closer traversable
  point.

### `TerminalContinuityProducer`

- Binds the preceding LA final-TODO state, LA pose, VA pose, and intervening
  movement.
- Emits conflicting evidence when LA says the terminal TODO remains pending,
  no movement occurs, and the next VA proposes STOP.

### `TerminalEvidenceAggregator`

- Derives terminal support only from explicit producer evidence.
- Requires an identified standing-surface region, geometry-supported agent
  occupancy, and non-conflicting LA-to-VA continuity.
- Preserves `unknown` and `conflicting` states instead of filling gaps from
  model prose.

## Prohibited substitutions

The following cannot stand in for `agent_in_goal_region`:

- landmark visibility;
- a single projected navigation pixel;
- a target shortened until it becomes traversable;
- proximity to a navigation waypoint;
- simulator success radius or `distance_to_goal`.

## Implementation order

1. **Verified:** implement and deterministically replay
   `TerminalContinuityProducer` without a new model call.
2. **Verified:** add the visual standing-surface producer as an explicit,
   side-effect-free evidence seam.
3. **Verified:** add strict multi-point geometry binding and persistent region
   provenance without proximity or dilation.
4. **Verified:** add the provenance-linked terminal evidence aggregator.
5. **Verified as an explicit seam:** add the evidence-sensitive STOP policy
   and bounded deferral workflow.
6. **Locally verified:** wire terminal perception, strict raw-depth sampling,
   geometry, aggregation, and schema-3 authority behind
   `EVIDENCE_GATE.MODE=terminal_enforced`.
7. Pre-register terminal-policy ablation before any live experiment.

Runtime wiring is default-off. No GPU/API run, dependency change, or live
experiment is authorized by this document.

## Runtime-wiring checkpoint

`terminal_enforced` is a distinct mode rather than a boolean extension of
`selective_enforced`. It retains the R3 recovery/interaction Gate and adds an
independent bounded STOP workflow. Ordinary LA/VA NAVIGATE remains Shadow.

Only this mode appends the strict nested `terminal_evidence` contract to the
VA prompt. For a STOP candidate, the runtime parses separate landmark and
standing-surface observations, converts the unmodified raw Habitat depth to
metric depth, discards invalid values, samples a deterministic inset 5×5
grid, coordinates all four producers, and creates the proposal only after the
derived aggregate exists.

Dialogue STOP validation precedes terminal authority. Supported STOP executes
with candidate identity preserved. Unsupported STOP is deferred without
inventing a NAVIGATE target; one typed verification request is recorded and
control returns to LaViRA for a new candidate. The third unsupported STOP
terminates the environment as an ordinary failure and overrides terminal
metrics with `terminal_evidence_budget_exhausted`.

The four-mode matrix and 211-test regression suite pass locally. This
checkpoint does not establish main-loop replay correctness, provider
conformance to the new payload, or navigation benefit.

## Terminal-continuity checkpoint

The first R4 slice is available only when both conditions hold:

```text
EVIDENCE_GATE.MODE=shadow
EVIDENCE_GATE.TERMINAL_CONTINUITY_ENABLED=True
```

It uses `terminal_continuity_shadow_gate@3.0.0-alpha.1`. The default remains
disabled, preserving observe-only, R3 Shadow 1.1, and selective-enforced
behavior.

The producer records the preceding LA final-TODO status, LA/VA poses, and a
monotonic navigation-action count. Action-count differences determine whether
an intervening navigation action executed; pose is supporting consistency
evidence only.

The accepted R3.3a step-251/252 trace deterministically yields:

- preceding LA `NAVIGATE`;
- final TODO `pending`;
- zero intervening navigation actions;
- VA `STOP`;
- continuity relation `conflicts`;
- Shadow recommendation `gather_evidence`;
- `recommendation_applied=false`.

Seven targeted tests and the 163-test full regression suite pass. The frozen
EXP-008 behavioral baseline also passes. This checkpoint does not implement
STOP enforcement or positive goal-region support.

## Visual goal-region checkpoint

`VisualGoalRegionProducer` consumes a dedicated structured terminal-perception
observation rather than overloading the ordinary VA action response. It emits
three separate EvidenceItems:

- landmark `visible_in_image`;
- standing-surface region `identified_in_image`;
- agent `agent_in_goal_region`, fixed to `unknown` at this producer boundary.

Visible entities require normalized 0..1000 bounding boxes; hidden entities
cannot carry boxes. An image-only positive occupancy claim fails closed.
`EvidenceEnvelopeBuilder.record_visual_goal_region(...)` is an explicit seam
only: this slice does not add a model call or automatic runtime invocation.

Seven targeted tests pass. A deterministic replay of all three accepted R3
Condition-D perception repeats preserves distinct landmark and standing-surface
boxes while leaving agent occupancy unknown. The 170-test full regression
suite also passes. Geometry binding is implemented as the separate checkpoint
below; aggregation and contract-level STOP authority follow in later
checkpoints.

## Goal-region geometry checkpoint

The accepted H1 baseline separates projection mathematics from persistent
evidence binding:

- `GoalRegionProjector` projects explicit metric `DepthSample` values using
  camera intrinsics and pose, requires at least three non-collinear map cells,
  and rasterizes their convex hull.
- `GoalRegionGeometryBinder` accumulates each observation footprint by episode
  and region without taking a new convex hull across disjoint observations.
  It preserves all contributing observation IDs, visual EvidenceItem IDs, and
  source-image hashes.

Agent occupancy is supported only when the current pose cell lies inside the
persistent footprint. There is no proximity threshold or footprint dilation;
an adjacent outside cell remains `unknown`. Reachability is supported only by
an intersection between footprint cells and supplied traversable-map cells.
Navigation waypoints and depth-shortened targets are never accepted as
evidence.

Eight targeted tests pass. A deterministic synthetic three-point fixture
matches the existing raw LaViRA projector exactly, produces a six-cell
footprint, supports an inside pose, and leaves an adjacent outside pose
unknown. The 178-test full regression suite passes. Automatic depth sampling,
runtime wiring, and STOP authority remain unimplemented; aggregation is the
separate checkpoint below, and contract-level STOP authority follows it.

## Terminal-evidence aggregation checkpoint

`TerminalEvidenceAggregator` consumes only explicit producer EvidenceItems.
For one named goal region, it selects the latest eligible item for each
required proposition:

- visual `identified_in_image`;
- geometry `goal_region_reachable`;
- geometry `agent_in_goal_region`;
- execution `supports_terminal_transition`.

Geometry items must link back to the selected visual EvidenceItem through
their persistent provenance. Region mismatches and broken provenance remain
unknown. Any valid current conflict dominates; otherwise any missing or
unknown proposition preserves unknown. Only four linked supports derive
`terminal_completion_supported=supports`.

Seven targeted tests pass. A deterministic all-producer replay derives support
from the complete chain, then derives conflict after a newer conflicting
continuity item replaces the earlier support. The aggregator never applies a
recommendation. The 185-test full regression suite passes. Runtime
orchestration was outside that slice; bounded STOP authority is the separate
checkpoint below.

## Terminal STOP authority checkpoint

The contract-level authority seam uses schema 3.0.0, restricted to
`VISION_ACTION + STOP`. Schema 2.0.0 remains restricted to the accepted R3
recovery and interaction boundaries. Ordinary NAVIGATE remains Shadow.

`TerminalSelectiveDecisionGate` executes STOP only from a reproducible
supporting aggregate. The aggregate must already be referenced by the proposal
and must reproduce exactly from its four underlying producer EvidenceItems;
producer and predicate labels alone are not trusted.

`TerminalStopEnforcementWorkflow` is episode-scoped and proposal-idempotent:

1. first unsupported STOP is deferred and creates the only typed terminal
   verification request;
2. second unsupported STOP is deferred without another verification;
3. third unsupported STOP is rejected as ordinary failure with
   `terminal_evidence_budget_exhausted`.

A supported STOP executes without consuming either budget. Nine focused tests
and exact schema-consumer routing pass. The deterministic verifier produces
`deferred/deferred/rejected`, request flags `true/false/false`, zeroed failure
metrics on the third STOP, and `executed` with zero budget use for a supported
STOP. The 195-test full regression suite passes. Runtime wiring and live
terminal-policy evaluation were still unimplemented at this historical
checkpoint; the later checkpoints below supersede that limitation.

## Controlled live conflicting-STOP checkpoint

The accepted
`RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR-3` experiment exercises
the real Habitat main loop at the frozen episode-312 step-252 STOP boundary.
Its fresh control and treatment consume the same 28/28 replay decisions.

- Control (`selective_enforced`) keeps the STOP in schema-1.1 Shadow and
  executes it on step 253.
- Treatment (`terminal_enforced`) parses the registered strict payload,
  processes live RGB/depth with corrected radian camera intrinsics, retains
  24 valid depth samples, and derives schema-3
  `terminal_completion_supported=conflicts`.
- The treatment requests one typed verification and defers STOP. It executes
  no post-candidate action, projects no waypoint, and makes no provider call.
- The default-off
  `DECISION_REPLAY.END_AFTER_TERMINAL_DEFERRAL` seam finalizes canonical
  metrics only when the measured candidate was deferred and the registered
  replay cursor is exactly 28/28.

The preceding protocols remain rejected audit evidence. The original design
confused the Habitat action budget with the rollout loop step; the first
repair reached the boundary but exhausted replay before canonical completion;
the second repair exposed degree/radian mixing that made camera focal lengths
invalid and rejected terminal perception. The third repair corrected the
intrinsics and passed the independent verifier plus the 216-test regression
suite.

This checkpoint verifies one controlled, evidence-conflicting live STOP
interception. It does not verify live execution of a supported STOP, estimate
natural STOP frequency, or support navigation-benefit, robustness, or general
effectiveness claims.

## Controlled live supported-STOP checkpoint

The accepted
`RECONSTRUCTION-R4-POSITIVE-VERIFICATION-LOOP-LIVE-REPAIR-6` experiment
extends the same frozen episode-312 boundary into a live verification loop.
It preserves all 28 replay decisions through the original step-252 STOP:

- step 252 recomputes the strict aggregate as `conflicts` and defers STOP;
- ordinary LaViRA navigation moves into the unchanged persistent canonical
  footprint; an exact-cell, zero-dilation read-only check first reports
  `agent_in_goal_region=supports` at step 263;
- because LA simultaneously observes the confirmed replacement landmark but
  omits the final state transition, one bounded model re-query asks it to
  express the evidence-complete TODO update; no state is automatically
  mutated and no direction, waypoint, movement, or STOP is prescribed;
- corrected LA commits the final TODO `completed`; the immediate VA uses the
  same canonical goal-region label and proposes STOP;
- step 264 resamples 25 depth points, derives all four required predicates and
  aggregate `supports`, receives Gate support `sufficient`, and executes the
  exact candidate through `lavira_terminal_stop_boundary`.

The Run completes with Success 1, distance-to-goal 2.1237, SPL 0.2391, eight
provider calls, zero Gate-generated movements, and zero geometry dilation.
The independent verifier and 226-test regression suite pass. Earlier failed
and rejected protocols remain audit evidence, including prompt-only movement,
cross-model pending-state, a runtime attribute typo, and repair-5's incomplete
hypothesis set.

This checkpoint validates one controlled live conflicting-STOP → evidence
gathering → supported same-region STOP execution chain. It does not estimate
natural frequency or establish navigation benefit, robustness, or general
effectiveness.
