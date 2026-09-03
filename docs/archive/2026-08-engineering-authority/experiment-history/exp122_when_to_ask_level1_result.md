# EXP-122 current STOP-v2 When-to-Ask Level-1 result

## Outcome

EXP-122 failed its first precommitted integrated code gate and stopped before
ep643 or ep1148. This is a complete scientific failure result, not an
operationally incomplete Run and not a retry candidate under EXP-122.

## What passed

- The ep454 3 observations / 2 sources / 2 locations quorum formed before Ask.
- Exactly one mismatch activation and one help request occurred.
- The scripted answer replaced `billiards table` with `sink` atomically.
- Objective and route versions changed, and every recorded command outcome
  remained bound to the current replacement objective.
- Treatment, lifecycle, canonical-state, transaction, snapshot, and authority
  gates all passed.

## Failing chain

1. At step 280 the model proposed STOP for `floor space in front of sink`.
2. STOP-v2 found one support fact and the strong contradiction
   `required_route_action_missing`: `Take a right at the doll hutch` was still
   pending in canonical TODO state.
3. The gate correctly deferred the STOP and requested one directed terminal
   correction; it dispatched no environment STOP.
4. Terminal navigation oscillated between two cells, emitted one cycle replan,
   and reached the 500-action environment horizon without a new terminal
   disposition.
5. The episode closed with `Success=0`, `OracleSuccess=1`, distance 11.514 m,
   and no terminal command. The aggregate verdict is `code_gate_failed`.

## Interpretation boundary

The result does not refute the evidence-quorum trigger: its complete Ask and
answer-consumption lifecycle was delivered. It falsifies the stronger claim
that the current integrated chain already reaches the STOP-v2 terminal gate on
all three enriched sequences. Comparison with EXP-110 shows the same prior
route TODO was sometimes completed by later stochastic model updates; EXP-122
did not receive that update. Therefore the next intervention cannot be an
unregistered retry or a relaxed STOP veto. It must decide whether prior route
completion needs deterministic grounded state ownership or whether the Level-1
cohort/prefix contract should change under a new confirmed design.

## Confirmed successor correction

ShuangYi selected deterministic grounded state ownership. Canonical Task State
now enforces the ordered route prefix at install, preview, and commit boundaries;
the runtime opt-out and `terminal_progress_preserved` bypass were removed. A
single proposal may explicitly complete multiple prerequisites in order, but
each needs a non-empty result and remains provisional until proposal-bound
semantic evidence grounds it. This deterministic correction does not change the
EXP-122 verdict and has not yet been validated by a new-identity integrated Run.
