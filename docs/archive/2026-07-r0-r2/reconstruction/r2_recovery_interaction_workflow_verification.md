# R2 Recovery Interaction Workflow Verification

Status: **verified implementation — no navigation experiment run**

## Scope

This increment implements the reviewed next-version clarification policy
without modifying the frozen Run-03 artifacts or protocol:

- default clarification budget is three answers;
- each failed execution validation rolls back the active provisional patch;
- the second and third questions request progressively more specific spatial
  information;
- after the third failed answer, execution selects `safe_terminate`;
- the episode remains an ordinary failure (`success=0`);
- `terminal_reason=clarification_budget_exhausted` and
  `failed_clarification_count=3` preserve the causal explanation;
- `OUT` is not a Data Contract state, Gate decision, or terminal enum.

## Architecture boundary

`vlnce_baselines/workflows/recovery_interaction_workflow.py` is the L2
coordinator. It sequences validation, re-query preparation, provider
interaction, and terminal metric projection using the focused dialogue
building block.

`LaViRA` retains the runtime boundary responsibilities: creating typed
ActionProposals, recording evidence and hypothesis transitions, emitting trace
events, and executing the simulator STOP action. The L2 workflow does not
interpret legacy trace fields.

The frozen `reconstruction-r2-recovery-boundary-03` protocol explicitly uses
`DIALOGUE_RECOVERY.MAX_QUESTIONS=4`; it remains immutable historical evidence.
The new default of three applies to next-version runs.

## Verification

Targeted:

```text
.venv/bin/python -m unittest \
  tests.test_dialogue_recovery \
  tests.test_recovery_interaction_workflow \
  tests.test_dialogue_stop_requery_integration -v

Ran 22 tests
OK
```

Full regression:

```text
.venv/bin/python -m unittest discover -s tests -v

Ran 123 tests
OK
```

Structural:

```text
git diff --check

exit 0
```

The tests establish workflow and integration behavior. They do not establish
navigation effectiveness or validate a new experimental Run.
