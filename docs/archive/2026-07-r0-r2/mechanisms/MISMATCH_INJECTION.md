# Controlled Mismatch Injection

## Purpose

The injection interface creates controlled, repeatable instruction mismatches
without changing the underlying episode or hardcoding experiment cases inside
LaViRA.

The first case targets episode `312` and changes one landmark:

- Original: `lounge chairs`
- Injected: `red sofa`
- Type: `incorrect_landmark`

## Design

The implementation has three boundaries:

- `injection_configs/*.json` defines experiment records.
- `vlnce_baselines/injection/instruction_injection.py` validates and applies
  instruction overrides.
- `vlnce_baselines/lavira_main.py` calls the interface once after episode reset,
  before TODO generation and navigation reasoning.

Injection is disabled by default. A normal LaViRA run therefore keeps the
dataset instruction unchanged.

## Configuration

The initial config is:

```text
injection_configs/episode_312_incorrect_landmark.json
```

Each record contains:

- `injection_id`
- `episode_id`
- `mismatch_type`
- `original_instruction`
- `modified_instruction`
- `enabled`

The applicator requires an exact match with `original_instruction`. This makes
dataset drift visible instead of silently applying an injection to the wrong
instruction.

## Unit test

```bash
.venv/bin/python -m unittest tests.test_instruction_injection -v
```

## Episode 312 runs

Baseline:

```bash
./eval_scripts/debug_r2r_episode.sh 312 INJECTION.ENABLED False
```

Injected:

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json
```

The `episode_start` trace row records:

- effective `instruction`
- `instruction_injection.applied`
- `original_instruction`
- `effective_instruction`
- complete injection metadata when applied

## Verification record

### 2026-07-28

Unit tests:

```text
6 tests passed
```

Static checks:

```text
py_compile passed
git diff --check passed
```

End-to-end runs:

| Condition | Experiment | Applied | Success | Oracle success | SPL | nDTW | Path length |
|---|---|---:|---:|---:|---:|---:|---:|
| Baseline | `debug-ep312-0728-113355` | false | 0 | 0 | 0.000 | 0.173 | 17.82 m |
| Incorrect landmark | `debug-ep312-0728-112336` | true | 1 | 1 | 0.274 | 0.176 | 24.52 m |

The end-to-end traces verify that:

- Disabled mode preserves the dataset instruction and records `applied=false`.
- Enabled mode changes `lounge chairs` to `red sofa`, records `applied=true`,
  and propagates the modified instruction into TODO generation, language-action
  reasoning, and vision-action reasoning.
- The model repeatedly reasoned about the missing `red sofa`, so the injection
  reached the real decision path rather than only changing logging output.

These two runs do **not** establish an injection performance effect. The paired
result reversed the historical outcome: the new baseline run failed while the
injected run succeeded. LaViRA's online model calls introduce enough stochastic
variance that a single paired run cannot support a causal conclusion.

The next implementation step is the evidence-only
`landmark_not_observed` detector documented in
`docs/LANDMARK_NOT_OBSERVED_DETECTOR.md`. Repeated baseline/injected trials are
deferred while the detector and later recovery mechanism are developed.

The first recovery policy is documented in
`docs/LANDMARK_MISMATCH_RECOVERY.md`. It de-emphasizes a confirmed unreliable
landmark without exposing the original dataset landmark.

Strict replay for controlled detector/recovery comparison is documented in
`docs/DETERMINISTIC_DECISION_REPLAY.md`.
