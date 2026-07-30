# R4 Terminal Evidence Proposal

Status: **contract and authority baseline confirmed; producer design pending**

The project-level source of truth is
[`../../../ISA.md`](../../../ISA.md), decision C-018.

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

## Open producer decision

R4 still requires joint review of the producer for
`goal_region_identified` and `agent_in_goal_region`. Candidate designs include:

1. a projected standing-surface region from current visual and depth evidence;
2. a local-map goal-region representation bound to the current pose;
3. a typed terminal-verification subtask that produces both and records any
   unresolved conflict.

No runtime implementation or experiment is authorized by this document.
