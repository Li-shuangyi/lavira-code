# LaViRA single-episode diagnostic run

Run the default teaching episode (`312`):

```bash
./eval_scripts/debug_r2r_episode.sh
```

Run another episode:

```bash
./eval_scripts/debug_r2r_episode.sh <episode_id>
```

Each run uses one worker and creates an isolated experiment ID. Read the
outputs in this order:

1. `artifacts/runs/<experiment>/logs/console.log`: model prompts, replies,
   timing, and errors.
2. `artifacts/runs/<experiment>/traces/episode_trace.jsonl`: structured data
   flow.
3. `artifacts/runs/<experiment>/images/<episode_id>/`: RGB, maps, bounding
   boxes, and four-direction waypoint images.
4. `artifacts/runs/<experiment>/metrics/stats_ckpt_val_unseen.json`: final
   metrics.

## Trace event sequence

The expected high-level sequence is:

```text
episode_start
step_state
language_action_decision
action_execute / action_result
vision_action_decision
visual_target_projected
planner_action
action_execute / action_result
episode_end
```

Important fields:

- `pose`: local map pose `[x_m, y_m, heading_degrees]`.
- `agent_map` / `target_map`: map cells; one cell is 5 cm by default.
- `bbox`: bounded pixel coordinates used by the program.
- `pixel`: bottom-center bbox pixel used for depth projection.
- `world_xz`: projected local world target in metres.
- `planner_action`: `0=STOP`, `1=MOVE_FORWARD`, `2=TURN_LEFT`,
  `3=TURN_RIGHT`.
- `displacement_map_cells`: observed movement after an action.

`TRACE` lines are also copied to the normal log, so `tail -f` can be used
while the episode runs.

## Episode 312 observation from 2026-07-27

One natural run completed in 174 seconds but failed:

```text
distance_to_goal: 5.0966 m
success: 0
path_length: 2.2472 m
ndtw: 0.5414
```

The Vision Action model issued `STOP` while the agent was still 5.10 m from
the ground-truth goal. In repeated execution, model outputs were stochastic
and frequently returned bounding boxes outside the 640x480 image. The parser
bounded those boxes, but degenerate edge boxes produced poor projected
targets. A traced repetition also entered a semantic loop near the sauna
doorway and was manually stopped to avoid unnecessary API usage.
