# EXP-008 Effective Closed-Loop Demo

## Demo gate

The demo is accepted only when one complete real run contains:

1. an exact canonical pre-Ask prefix;
2. incorrect-landmark detector activation;
3. an approved Ask and structured provisional patch;
4. direct replacement-landmark observation and patch confirmation;
5. grounded post-Ask navigation;
6. an accepted STOP executed as STOP;
7. final `Success=1`.

## Accepted run

- Run: `exp008-effective-loop-demo-02`
- Episode: 312
- Injection: `lounge chairs → red sofa`
- Canonical source: `exp006-source-0728-174305`
- Source trace SHA256:
  `64f8c2523ba665fa78c69907c63616c6d3b9fe050931b383a07c0418cf0cd4da`
- Environment action budget: 500

The first EXP-008 attempt was excluded because its first post-Ask vision API
call did not return and the incomplete process was stopped. It produced no
episode metrics.

## Trace audit

- Prefix: 15/15 high-level decisions identical.
- Detector boundary: step 157 in both canonical source and treatment.
- Ask boundary: step 157.
- First behavioral divergence: treatment targets the platform and
  `lounge chairs`; control continues toward the expected `red sofa` area.
- Step 169: direct panorama observation reports:
  - `red sofa=not_observed`;
  - `lounge chairs=observed`;
  - patch transition `provisional → confirmed`;
  - `next_action=continue`.
- Step 212: the confirmed replacement is observed at the STOP proposal.
- Step 212: `stop_action_queued` records the accepted terminal decision.
- No `visual_target_projected` event occurs after the accepted STOP.
- Step 213: episode terminates normally.

## Metrics

| Metric | Canonical detector-only source | Effective loop demo |
|---|---:|---:|
| Action budget | 300 | 500 |
| Success | 0 | 1 |
| Oracle Success | 0 | 1 |
| Distance-to-goal | 4.77441 | 2.66035 |
| SPL | 0 | 0.32794 |
| nDTW | 0.19385 | 0.29461 |
| SDTW | 0 | 0.29461 |

## Claim boundary

EXP-008 verifies that the implemented mismatch-recovery loop can complete the
controlled episode successfully and emit an auditable end-to-end trace.

It is not a budget-matched causal comparison: interaction uses additional
environment actions, while the canonical detector-only source retains the
original 300-step budget. It therefore does not overturn the EXP-006
N=5 result or establish general effectiveness.

## Regression

- 58 `unittest` tests pass.
- Modified modules pass `py_compile`.
- `git diff --check` passes.
