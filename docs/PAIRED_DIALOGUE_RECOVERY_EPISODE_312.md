# Paired Replay Comparison

- Boundary step: 134
- Prefix decisions compared: 18
- Prefix identical: True
- Detector step (control/treatment): 134/134
- Recovery step: 134
- Treatment live decisions: 1
- Control complete: True
- Treatment complete: True

## First divergence

```json
{
  "control_event": "language_action_decision",
  "control_step": 164,
  "control_decision": {
    "action": "NAVIGATE",
    "direction": "left",
    "target": null
  },
  "treatment_event": "language_action_decision",
  "treatment_step": 164,
  "treatment_decision": {
    "action": "BACKTRACK",
    "direction": null,
    "target": null
  }
}
```

## First behavioral divergence

```json
{
  "control_event": "language_action_decision",
  "control_step": 164,
  "control_decision": {
    "action": "NAVIGATE",
    "direction": "left",
    "target": null
  },
  "treatment_event": "language_action_decision",
  "treatment_step": 164,
  "treatment_decision": {
    "action": "BACKTRACK",
    "direction": null,
    "target": null
  }
}
```

## Metrics

```json
{
  "control": {
    "steps_taken": 300.0,
    "distance_to_goal": 5.291263580322266,
    "success": 0.0,
    "oracle_success": 1.0,
    "path_length": 24.28081512451172,
    "spl": 0.0,
    "ndtw": 0.09039487432058266,
    "sdtw": 0.0
  },
  "treatment": {
    "steps_taken": 300.0,
    "distance_to_goal": 2.502314329147339,
    "success": 1.0,
    "oracle_success": 1.0,
    "path_length": 25.247133255004883,
    "spl": 0.2658366063500844,
    "ndtw": 0.09275571623265473,
    "sdtw": 0.09275571623265473
  }
}
```
