# Landmark Mismatch Recovery

## Goal

After the multi-source detector confirms that an injected landmark is
unreliable, stop treating that landmark as a required navigation target while
preserving the remaining instruction constraints.

## Policy

Recovery starts only after a complete negative quorum. From the next LA or VA
decision onward, both models receive a structured context that says:

- the injected landmark is unreliable;
- do not continue searching solely for it;
- do not invent a substitute object;
- use the remaining verified instruction constraints and scene geometry;
- the unreliable landmark is not required for task completion.

The recovery mechanism never reads `original_landmark`. For episode 312, it is
not told that the hidden correct landmark is `lounge chairs`.

## Configuration

```text
LANDMARK_MISMATCH_RECOVERY.ENABLED True
```

Detection and recovery have separate switches. This preserves three
experimental conditions:

1. LaViRA baseline.
2. Injected LaViRA with detector only.
3. Injected LaViRA with detector and recovery.

## Trace

`landmark_mismatch_recovery_activated` records:

- triggering source;
- waypoint/location ID;
- negative evidence count;
- `applies_from=next_model_decision`.

The one-decision latency is explicit because the model decision that completes
the quorum has already been generated.

## Controlled probe

When an end-to-end run does not reach the detector prerequisite, use a saved
post-quorum frame from a prior full trace:

```bash
set -a
source .env.r2r
set +a
.venv/bin/python eval_scripts/probe_landmark_recovery.py \
  --image saved_rgb_images/debug-ep312-0728-122242/312/waypoints/waypoint_03_step0107/forward_000deg.png
```

This exercises the real VA endpoint with the recovery context active. It does
not replace a full recovery run, but separates policy-context behavior from
stochastic navigation prerequisites.

## Anti-claims

- Recovery must not reveal the original dataset landmark.
- Recovery must not activate from partial or single-source evidence.
- Recovery must not silently rewrite the dataset instruction.
- Detector-only runs must preserve their existing navigation behavior.

## Verification record

### Unit and static checks

- 20 repository unit tests passed.
- Recovery activation is idempotent.
- Disabled recovery produces the original no-mismatch context.
- Recovery context contains no `original_landmark`.
- `py_compile` and `git diff --check` passed.

### Full run: `debug-ep312-0728-123509`

This run is **inconclusive for recovery**. The navigation policy never confirmed
the prerequisite TODOs, so every detector observation remained
`relevant=false`; no mismatch quorum or recovery activation occurred. The
episode ended with `success=0`, `oracle_success=0`, and
`distance_to_goal=6.91 m`. These metrics do not measure recovery because the
mechanism was never active.

### Controlled real-VA probe

The saved forward view from detector-only run
`debug-ep312-0728-122242`, waypoint 3, step 107 was sent to the real VA endpoint
with recovery active.

Detector-only trace on the corresponding scene:

- Target: `the far end ... where the red sofa is expected to be located`
- Reasoning: continue because the red sofa may be farther ahead or out of view.

Recovery probe:

- Target: `the raised platform at the end of the pool area`
- Reasoning: the red sofa is unreliable; use the platform and scene geometry.
- Visibility: `not_observed`

The probe confirms that recovery context reaches the real model and removes the
false landmark as a required target without revealing `lounge chairs`. A full
trajectory in which recovery activates remains an open verification item.
The deterministic prefix runner for closing this item is documented in
`docs/DETERMINISTIC_DECISION_REPLAY.md`.

### Complete paired replay: episode 312

Canonical detector-only source `debug-ep312-0728-143839` and recovery
treatment `debug-ep312-0728-145504` used the same complete 300-step horizon.
The first 18 high-level decisions were identical, and both detector and
recovery activation occurred at step 134.

Recovery generated one live LA and one live VA decision. It removed the red
sofa from the target wording, but selected the same direction and an
effectively equivalent pathway target. The simulator trajectory and every
final metric were identical:

- success: 0
- distance-to-goal: 5.2913
- path length: 24.2808
- SPL: 0
- nDTW: 0.0904

Therefore this paired run verifies mechanism wiring but refutes the stronger
claim that the current prompt-only recovery changes navigation behavior. The
next recovery version needs an explicit action-level intervention, such as
replanning from reliable instruction constraints, selecting a grounded
alternative target, or backtracking to a pre-mismatch waypoint.

The confirmed replacement is the human-help dialogue mechanism documented in
`docs/DIALOGUE_RECOVERY.md`. In its first paired run, the user's clarification
caused a backtrack at step 164 and changed Success from 0 to 1.
