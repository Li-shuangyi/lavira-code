# EXP-007 Replacement-Observation Validation Smoke

## Purpose

EXP-007 checks the evidence lifecycle defect exposed by EXP-006:

1. original-landmark and replacement-landmark visibility must remain separate;
2. direct observation of the replacement must confirm the provisional patch;
3. later task failure must not rollback an already confirmed visual fact.

This is a mechanism smoke test, not an effectiveness experiment.

## Change

- Language and vision decisions now report
  `expected_landmark_visibility` and
  `clarification_landmark_visibility` independently.
- A direct `observed` result for the replacement landmark confirms the active
  provisional patch at a `replacement_observation` boundary.
- Episode-end success/failure validates only a still-provisional patch.
- Confirmed facts remain confirmed even if the overall navigation episode
  fails.

## Real-run evidence

- Run: `exp007-observation-validation-smoke-01`
- Canonical source: `exp006-source-0728-174305`
- Fixed source trace SHA256:
  `64f8c2523ba665fa78c69907c63616c6d3b9fe050931b383a07c0418cf0cd4da`
- Exact replay release: step 157.
- Step 169:
  - original `red sofa`: `not_observed`;
  - replacement `lounge chairs`: `observed`;
  - patch transition: `provisional → confirmed`;
  - validation boundary: `replacement_observation`;
  - next action: `continue`.
- Stop proposal at step 184 preserves `fact_status=confirmed`.
- Episode end contains no rollback event.

Navigation still failed: Success 0, SPL 0, nDTW 0.20197,
distance-to-goal 6.15284. This confirms lifecycle correctness only; it does
not establish navigation benefit.

## Verification

- 58 `unittest` tests passed after the evidence-channel change.
- `py_compile` passed for the modified Python modules.
- `git diff --check` passed.
