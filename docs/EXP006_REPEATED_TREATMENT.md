# EXP-006 Repeated Dialogue Treatment

## Purpose

EXP-006 tests whether the minimal Ask-based recovery loop produces a positive
navigation signal in the controlled episode-312 incorrect-landmark case. It
separates three questions:

1. Is the pre-Ask trajectory controlled?
2. Does the interaction lifecycle execute correctly?
3. Does the resulting navigation improve?

## Fixed source and protocol

- Protocol: `experiment_protocols/exp006_repeated_dialogue_treatment.json`
- Canonical source: `exp006-source-0728-174305`
- Source trace SHA256:
  `64f8c2523ba665fa78c69907c63616c6d3b9fe050931b383a07c0418cf0cd4da`
- Canonical metrics: Success 0, SPL 0, nDTW 0.19385,
  distance-to-goal 4.77441.
- Treatment sample size: 5.

Every treatment replays the same 15 high-level decisions through the recovery
trigger at step 157, then releases the model for live post-Ask decisions.

## Results

| Trial | Exact prefix | Ask / patch / validation | Success | nDTW | Distance | Outcome |
|---|---|---|---:|---:|---:|---|
| 1 | yes | complete | 0 | 0.22143 | 7.47929 | safe terminate |
| 2 | yes | complete | 0 | 0.18577 | 6.45998 | safe terminate |
| 3 | yes | complete | 0 | 0.22143 | 7.47929 | safe terminate |
| 4 | yes | complete | 0 | 0.11987 | 9.58293 | safe terminate |
| 5 | yes | complete | 0 | 0.22143 | 7.47929 | safe terminate |

Aggregate:

- exact-prefix valid: 5/5;
- lifecycle valid: 5/5;
- Success: 0/5;
- mean SPL: 0;
- mean nDTW: 0.19399;
- mean distance-to-goal: 7.69615;
- validation outcome: `safe_terminate` in 5/5.

## Interpretation

The interaction mechanism is operational and auditable: every run reaches the
same evidence boundary, asks one approved question, applies the scripted
clarification as provisional evidence, generates a different post-Ask target,
and validates before termination.

The navigation hypothesis is refuted for this controlled case under the
precommitted rule. No trial succeeds, SPL does not improve, and mean
distance-to-goal is 2.92174 worse than the canonical detector-only control.
The observed post-Ask variance therefore does not constitute beneficial
recovery.

This result does not show that interaction is generally ineffective. It shows
that the current simple implementation—especially its execution validation
and grounding of the replacement landmark—does not convert correct
clarification into useful navigation on this case.

## Evidence locations

- Aggregate report: `artifacts/experiments/EXP-006/summary.md`
- Machine-readable aggregate:
  `artifacts/experiments/EXP-006/summary.json`
- Per-trial records: `artifacts/experiments/EXP-006/trials.jsonl`
- Raw runs: `artifacts/runs/exp006-{source,t01,t02,t03,t04,t05}-*/`
- Regression: 55 `unittest` tests passed on 2026-07-28.
