# Dialogue Recovery

## Confirmed direction

After a mismatch quorum, Mis-VLN asks a person for clarification instead of
relying on prompt-only autonomous recovery. The design borrows CoIN/AIUTA's
interaction history, limited question budget, and fact update, while changing
the reason for interaction from instance ambiguity to an incorrect or absent
instruction landmark.

## Minimal state machine

```text
mismatch confirmed
  -> autonomy assessment + query gate
  -> ask for help
  -> receive answer
  -> add provisional fact
  -> resume navigation
  -> validate execution
       -> success: confirm + continue
       -> failure: rollback
            -> useful query + source + budget: requery
            -> otherwise: safe_terminate
```

The first provider is a deterministic scripted human for controlled
experiments. Only this provider can read the injection's original landmark.
The navigator receives it only as a post-question answer.

Configuration:

```text
LANDMARK_MISMATCH_RECOVERY.ENABLED True
DIALOGUE_RECOVERY.ENABLED True
DIALOGUE_RECOVERY.PROVIDER scripted
DIALOGUE_RECOVERY.MAX_QUESTIONS 4
```

Trace events:

- `dialogue_help_requested`
- `dialogue_help_answered`
- `dialogue_facts_updated`
- `dialogue_execution_validated`

`dialogue_execution_validated.next_action` is one of `continue`, `requery`, or
`safe_terminate`. Episode-end failure is a terminal boundary and therefore
cannot start a new navigation attempt; it records `safe_terminate`. The
dialogue component supports `requery` at a non-terminal validation boundary
when another useful query is available and question budget remains.

### Non-terminal STOP validation

Before a VA `STOP` proposal is executed, the VA independently reports
`clarification_landmark_visibility` for the active provisional replacement:

- `observed`: confirm the patch and allow STOP to proceed;
- `not_observed` or `unknown`: rollback the patch;
- after rollback, if question budget remains, ask a different follow-up
  question, record `dialogue_requery_executed`, and cancel the current STOP;
- if budget is exhausted, record `safe_terminate` and allow the terminal action.

This closes the re-query branch inside navigation rather than waiting until the
episode-end metrics callback.

The original instruction is never overwritten. Each answer creates an
`instruction_patch` containing `unreliable_landmark`, `replacement_landmark`,
`source`, `provenance`, and `status`. Its status moves from `provisional` to
`confirmed` after successful execution, or to `rolled_back` after failed
validation.

## Complete paired replay: episode 312

- Canonical control: `debug-ep312-0728-143839`
- Dialogue treatment: `debug-ep312-0728-151130`
- Detector and dialogue boundary: step 134
- Identical prefix: 18 high-level decisions
- Questions asked: 1
- Human answer: use `lounge chairs` as the reliable landmark
- First behavioral divergence at step 164:
  - control: navigate left;
  - dialogue treatment: backtrack to waypoint 4 and resume toward the lounge
    chairs.

| Metric | Control | Dialogue recovery |
|---|---:|---:|
| Success | 0 | 1 |
| Distance-to-goal | 5.2913 | 2.5023 |
| Path length | 24.2808 | 25.2471 |
| SPL | 0 | 0.2658 |
| nDTW | 0.0904 | 0.0928 |
| Questions | 0 | 1 |

This single episode verifies the full interaction mechanism and shows an
action-level benefit. It is not yet evidence of general effectiveness; the
same paired protocol must be repeated across episodes and mismatch types.

## Validation-failure replay

Run `debug-ep312-0728-161949` reused the same deterministic prefix but sampled
new live decisions after Ask. It created the structured provisional patch and
reached execution validation, but ended with:

```text
success: false
fact_status: rolled_back
next_action: safe_terminate
distance_to_goal: 5.2913
```

This verifies the failure half of the lifecycle in a real episode. It also
shows that prefix replay does not make the post-Ask treatment deterministic:
the earlier treatment succeeded, while this treatment did not. The evidence
supports the interaction state machine, not a general navigation-performance
claim.

## CoIN elements retained

- ask only after an explicit interaction trigger;
- preserve question/answer history;
- update task facts from the answer;
- use a finite question budget;
- measure navigation performance and number of questions.

## Deliberate differences from CoIN

- the target landmark may be false or absent;
- the question asks for correction, not merely more instance attributes;
- detector evidence precedes interaction;
- paired replay fixes the trajectory before Ask;
- future providers must support missing, conflicting, and uncertain answers.
