# Deterministic Decision Replay

## Goal

Replay the same pre-recovery LA and VA decisions so detector-only and recovery
conditions share an identical trajectory prefix and activation point.

## Modes

- `full`: replay every recorded decision. Use this to reproduce detector-only
  behavior without model calls.
- `prefix_until_recovery`: replay until recovery activates, then switch to live
  models so recovery can change subsequent decisions.

## Trace contract

Replay sources must contain:

- ordered `language_action_decision` and `vision_action_decision` events;
- exact `step` values;
- parsed LA `decision` and VA `bbox`;
- `todo_list_after` on every LA event.

Event kind or step divergence fails immediately. Older traces without TODO
snapshots are rejected because guessing state would invalidate determinism.
An episode ending before all active replay decisions are consumed also fails.

## Configuration

```text
DECISION_REPLAY.ENABLED True
DECISION_REPLAY.TRACE_PATH artifacts/runs/<recording>/traces/episode_trace.jsonl
DECISION_REPLAY.MODE prefix_until_recovery
```

## Recording

New traces record `todo_list_after` automatically. First produce one live
detector run that reaches mismatch quorum. That trace becomes the shared replay
source for both experimental conditions.

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json \
  LANDMARK_NOT_OBSERVED.ENABLED True \
  LANDMARK_MISMATCH_RECOVERY.ENABLED False
```

## Experimental use

Detector-only:

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json \
  LANDMARK_NOT_OBSERVED.ENABLED True \
  LANDMARK_MISMATCH_RECOVERY.ENABLED False \
  DECISION_REPLAY.ENABLED True \
  DECISION_REPLAY.TRACE_PATH artifacts/runs/<recording>/traces/episode_trace.jsonl \
  DECISION_REPLAY.MODE full
```

Relevant settings:

```text
LANDMARK_MISMATCH_RECOVERY.ENABLED False
DECISION_REPLAY.MODE full
```

Recovery:

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json \
  LANDMARK_NOT_OBSERVED.ENABLED True \
  LANDMARK_MISMATCH_RECOVERY.ENABLED True \
  DECISION_REPLAY.ENABLED True \
  DECISION_REPLAY.TRACE_PATH artifacts/runs/<recording>/traces/episode_trace.jsonl \
  DECISION_REPLAY.MODE prefix_until_recovery
```

Relevant settings:

```text
LANDMARK_MISMATCH_RECOVERY.ENABLED True
DECISION_REPLAY.MODE prefix_until_recovery
```

The `decision_replay_disabled` event records the exact cursor and activation
point where the treatment condition returns to live model decisions.

## Validation on episode 312

Validation completed on 2026-07-28.

### Full replay control

- Recording: `debug-ep312-0728-135012`
- Replay: `debug-ep312-0728-135432`
- All 2 LA and 2 VA decisions were consumed in order.
- Model calls during replay: 0 LA, 0 VA.
- The recording and replay both ended after 105 simulator steps with identical
  metrics: distance-to-goal 4.6144, path length 6.5213, nDTW 0.5466, and
  success 0.

This is a runner-control validation. The capped recording did not reach the
landmark detector stage and is not evidence for recovery effectiveness.

### Prefix replay recovery treatment

- Replay source: `debug-ep312-0728-133917`
- Treatment run: `debug-ep312-0728-135903`
- Five LA and five VA decisions through trace step 66 were replayed.
- At step 66, `landmark_not_observed`,
  `landmark_mismatch_recovery_activated`, and `decision_replay_disabled`
  occurred at the same boundary.
- The next decisions at steps 86, 89, and 92 were live: 2 LA calls and 1 VA
  call. None carried replay metadata.
- The capped treatment run ended successfully: distance-to-goal 1.1794,
  success 1, SPL 0.7058, and nDTW 0.7976.

The replay source was an interrupted recording, so it is valid for
`prefix_until_recovery` because the required prefix and TODO snapshots are
complete. It is not valid as a `full` replay source.

The automated paired comparison is recorded in
`docs/PAIRED_REPLAY_EPISODE_312.md`. Generate it with
`eval_scripts/compare_replay_pair.py`; incomplete traces retain null metrics
and are never interpreted as failed episodes.

## Anti-claims

- Replay must not silently skip divergent events.
- Replay must not call a model while active.
- Prefix replay must not remain active after recovery activation.
- Replay must not reconstruct missing TODO state heuristically.
