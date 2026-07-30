# R2 Contract Hardening Verification

Status: **verified — R2 implementation complete, schema 1.2 experimental**

## Completed contract gaps

### Exact historical belief addressing

Each new BeliefSnapshot records typed
`HypothesisRevisionRef(hypothesis_id, through_transition_id)` values.
`HypothesisStore.get_through(...)` returns the immutable state at that exact
transition instead of the current projection.

A deterministic test creates `opened`, `resolved`, and `reopened` transitions
at the same step. All three share one hypothesis ID and step, but each
transition watermark resolves to its distinct historical state.

### Mixed-version consumer policy

`EnvelopeSchemaConsumer` implements two explicit policies:

- `authoritative`: unsupported schema name, exact version, or
  version/decision-kind combination raises `UnsupportedEnvelopeSchema`;
- `observability`: the same record is skipped and a
  `SchemaConsumptionAudit` is appended.

A 1.2 record is never interpreted using a 1.1 route. Schema 1.2 remains
experimental after these compatibility checks.

## Verification

Targeted contract suite:

```text
.venv/bin/python -m unittest \
  tests.test_evidence_envelope \
  tests.test_schema_consumer \
  tests.test_shadow_decision_gate -v

Ran 55 tests
OK
```

Full regression:

```text
.venv/bin/python -m unittest discover -s tests -v

Ran 130 tests
OK
```

Frozen Run-03 verifier:

```text
.venv/bin/python eval_scripts/verify_recovery_boundary.py \
  --run-dir artifacts/runs/reconstruction-r2-recovery-boundary-03

behavioral_baseline: verified
proposal counts: 12 LA / 12 VA / 1 recovery / 1 interaction
schema counts: 24 × 1.1.0 / 2 × 1.2.0
recommendation_applied: 0
model calls/tokens: 0/0
```

Structural:

```text
git diff --check

exit 0
```

These results complete the R2 representation and compatibility work. They do
not authorize enforcement, establish navigation benefit, or promote schema
1.2 to stable.
