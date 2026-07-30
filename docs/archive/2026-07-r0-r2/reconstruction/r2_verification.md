# R2 Shadow Decision Gate Verification

Status: **verified — accepted 2026-07-29**

## Accepted experimental Run

- Run: `reconstruction-r2-shadow-02`
- Protocol: `RECONSTRUCTION-R2`
- Trial: 2
- Source decisions: `exp008-effective-loop-demo-02`
- Replay mode: `full`
- Gate mode: `shadow`
- Policy: `instruction_mismatch_shadow_gate@1.0.0`
- Envelope schema: `mis_vln.evidence_envelope@1.1.0`

## Behavioral isolation

- 24/24 high-level decisions matched the frozen EXP-008 signature;
- terminal metrics matched exactly;
- LA/VA model calls were zero;
- 24/24 recommendations had `recommendation_applied=false`;
- no shadow policy errors occurred.

Shadow recommendations therefore had no runtime effect.

## Pre-registered recommendation check

The observed result exactly matched the decision-time expectation in
`r2_shadow_gate_proposal.md`:

- `allow`: steps 12, 18, 48, 51, 77, 78, 172, 173, 179, 180, 181, 211;
- `gather_evidence`: steps 81, 82, 85, 86, 116, 119, 128, 129, 157, 160,
  169, 212.

There were 12 counterfactual interventions and 12 allows. None was applied.

## Temporal checks

- step 157 did not read the location-1 observation appended after its LA
  proposal;
- step 169 did not read the replacement validation appended after its LA
  proposal;
- step 172 used that now-prior confirmed validation;
- step 212 did not use its later STOP validation or episode-end success.

These checks rule out future-information leakage at the four critical
boundaries.

## Diagnostic predecessor

`reconstruction-r2-shadow-01` produced the same recommendations and behavior,
but emitted schema `1.0.0` after adding GateResult fields. It revealed the
missing semantic minor-version bump and is not the accepted R2 verification
Run. Trial 2 correctly emits schema `1.1.0`.

## Review result

The additive GateResult fields, conservative STOP rule, limited v1
recommendation vocabulary, and next-increment order were jointly confirmed on
2026-07-29 and adopted into the project ISA.

## Aggregated quorum EvidenceItem

Accepted Run `reconstruction-r2-aggregated-quorum-01` moved quorum
calculation into an attributable L1 evidence producer:

- one confirmed, aggregated EvidenceItem was emitted after the step-157
  location-1 observation;
- it referenced nine atomic EvidenceItems from two sources and two locations;
- its claim was `red sofa not_visible_across_diverse_observations
  episode:312`;
- the step-157 LA Envelope did not reference the later aggregate;
- the step-160 VA Envelope did reference it;
- the step-160 GateResult cited the single aggregate ID instead of copying
  nine atomic conflict IDs;
- the 12 allow / 12 gather recommendation set remained unchanged;
- all recommendations remained unapplied;
- the frozen behavioral signature and terminal metrics remained an exact
  EXP-008 match;
- 96 tests passed.

The aggregator isolates evidence by landmark subject and emits only the first
quorum record for that episode/landmark pair.
