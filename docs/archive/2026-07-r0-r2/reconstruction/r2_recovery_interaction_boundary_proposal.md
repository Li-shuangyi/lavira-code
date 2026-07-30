# R2 Recovery / Interaction ActionProposal Boundary

Status: **verified experimental extension — joint review completed**

Date: 2026-07-29

## Decision supported

The existing LaViRA recovery and human-interaction actions should cross the
same auditable `ActionProposal → DecisionGateResult → OutcomeObservation`
boundary as LA/VA decisions, without changing which recovery or interaction
the legacy runtime executes.

This extension is limited to the currently enabled
`instruction_mismatch` path. It does not activate the other six reserved
hypothesis types and does not make the Shadow recommendation enforceable.

## Competing hypotheses

- **H1 — additive boundary:** the new records expose the causal chain while
  the frozen 24-decision EXP-008 behavior and terminal metrics remain exact.
- **H2 — integration perturbation:** same-step proposal/outcome bookkeeping or
  question preparation changes legacy timing, action selection, or navigation
  results.
- **H3 — happy-path illusion:** episode 312 passes, but unrelated landmarks,
  forged aggregate evidence, stale beliefs, or STOP requery produce invalid
  `SUSPICIOUS` / `ASK` decisions or broken references.

Unit-level negative cases discriminate H3. A deterministic full replay
discriminates H1 from H2 for the registered episode only.

## Proposed contract delta

Recovery and interaction use Envelope schema `1.2.0`. LA/VA Shadow Envelopes
remain `1.1.0`, so a Run may contain both versions. This does **not** by itself
prove consumer compatibility: a 1.1-only consumer must explicitly skip or
reject a 1.2 record, while a 1.2 consumer must dispatch on
`schema_version + decision_kind`. Silent interpretation of a 1.2 record as
1.1 is forbidden.

`DecisionKind` adds:

- `recovery_action`
- `interaction_action`

The two boundaries remain separate because `suspicious` and `ask` answer
different questions:

| Boundary | Existing runtime action | Shadow recommendation |
|---|---|---|
| Recovery | `ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY` | `suspicious` |
| Interaction | `REQUEST_HUMAN_CLARIFICATION` | `ask` |

Recovery parameters include:

- `landmark`
- `source`
- `location_id`
- `negative_evidence_count`
- `aggregate_evidence_id`

The only supported recovery action in this prototype is
`ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY`; an unknown action produces
`gather_evidence`.

Interaction parameters include:

- `question_index`
- the exact prepared `question`
- `landmark`
- `aggregate_evidence_id`
- Necessary / Answerable / Grounded / Useful flags
- `information_source`
- `distinguishes_hypotheses`
- `question_budget_remaining`

The supported interaction actions are `REQUEST_HUMAN_CLARIFICATION` and
`SKIP_HUMAN_CLARIFICATION`. The request requires every field above; the skip
does not. An unknown interaction action is not treated as a skip and produces
`gather_evidence`.

`RecoveryAttempt.proposal_id` is additive at the L0 shape level for backward
compatibility. The schema-1.2 canonical producer requires it for every
completed human clarification and validates that it resolves to a
same-episode `interaction_action / REQUEST_HUMAN_CLARIFICATION` proposal with
the same question index and exact prepared question. A canonical attempt also
carries `schema_name=mis_vln.recovery_attempt` and
`schema_version=1.2.0`; older unversioned attempt records remain historical
inputs rather than being silently upgraded.

## Proposed policy delta

`instruction_mismatch_shadow_gate@1.1.0` preserves the accepted LA/VA policy
and adds typed recovery/interaction behavior.

`SUSPICIOUS` requires all of:

- the supported recovery action;
- an exact `aggregate_evidence_id` present in proposal evidence;
- `evidence_level=aggregated`;
- producer `landmark_conflict_quorum_aggregator`;
- the canonical diverse-observation conflict predicate;
- `relation=conflicts` and `status=confirmed`;
- aggregate subject equal to the proposal landmark;
- provenance whose atomic IDs, trigger, thresholds, counts, sources, and
  locations reproduce the same categorical quorum when recalculated;
- an active `instruction_mismatch` hypothesis whose support includes that
  aggregate.

`ASK` additionally requires:

- the supported human-clarification action;
- the exact question prepared before provider execution;
- all four QueryGate flags;
- a non-empty source identifier (`answerable=true` is the current producer's
  availability claim; the Gate does not independently probe that source);
- at least one non-empty hypothesis-distinction label; these labels are not
  resolvable HypothesisState IDs in v1.2;
- positive remaining question budget.

Missing or inconsistent context produces `gather_evidence`. A skipped
interaction produces `allow`. All recommendations remain
`recommendation_applied=false`.

## Causal workflow

The intended step-157 order is:

1. LA proposal and decision;
2. current atomic landmark observation;
3. canonical aggregated quorum EvidenceItem;
4. open `instruction_mismatch` from the aggregate;
5. recovery proposal and Shadow `suspicious`;
6. legacy recovery activation;
7. matched recovery outcome;
8. autonomous recovery assessment and QueryGate;
9. prepare the exact question without contacting the provider;
10. interaction proposal and Shadow `ask`;
11. trace the request;
12. contact the provider and trace the answer;
13. append human EvidenceItem and hypothesis assessment update;
14. append completed RecoveryAttempt linked to the interaction proposal;
15. append matched interaction outcome containing the produced human
    evidence.

These outcome words are deliberately bounded:

- recovery `matched` means the legacy recovery context was activated; it does
  not mean navigation recovered or that the diagnosis was correct;
- interaction `matched` means the provider returned an answer and the answer
  was recorded as provisional human evidence; it does not mean the answer was
  correct;
- `RecoveryAttempt.completed` means the request/answer recording lifecycle
  completed; it does not mean navigation succeeded;
- activation failure and requested-provider unavailability produce
  `violated`; an explicit skip produces `matched` only for the
  `interaction_skipped` boundary.

STOP requery must use the same prepare → proposal → request → provider →
evidence sequence. The Shadow Gate may disagree with that legacy requery when
the decision-time active-hypothesis context is insufficient; disagreement is
recorded and not applied.

## Four-layer placement and transitional debt

The confirmed target architecture remains unchanged:

- **L0:** versioned immutable record shapes and enums;
- **L1:** envelope builder, adapters, stores, conflict aggregator/assessor,
  pure Shadow policy, and side-effect-free question preparation;
- **L2:** navigation, validation, and recovery/interaction workflows;
- **L3:** experiment/runtime integration and trace emission.

The prototype is not yet a completed realization of that layering.
`envelope_builder.py` currently combines L1 construction/storage with some
workflow-like validation, while recovery and requery ordering still resides
mainly in L3 `lavira_main.py`. This experiment intentionally freezes that
transitional seam to measure behavior preservation. A later reviewed change
should retain a focused L1 builder and extract a separately named L2 workflow
coordinator; this proposal does not silently reclassify the confirmed L1
builder as L2.

## Pre-registered verification

ShuangYi confirmed the protocol lock on 2026-07-29.
`RECONSTRUCTION-R2` is registered in the canonical experiment registry and
the machine-readable protocol is
`experiment_protocols/reconstruction_r2_recovery_boundary.json`.

Candidate Run:

- Run ID: `reconstruction-r2-recovery-boundary-03`
- Experiment/protocol: `RECONSTRUCTION-R2`
- Trial index: `5`
- Source Run: `exp008-effective-loop-demo-02`
- Episode: `312`
- Replay: `full`
- Gate mode: `shadow`
- Control: immutable source trace and metrics from
  `exp008-effective-loop-demo-02`
- Treatment: additive recovery/interaction boundary instrumentation plus
  Shadow policy `1.1.0`; no recommendation is applied
- Sample size: one deterministic episode because the maximum claim is limited
  to representation and behavior preservation for that registered episode
- Missing data: any absent manifest, trace, metrics, usage, source snapshot,
  or required entity rejects the candidate rather than being imputed
- Artifact destination:
  `artifacts/runs/reconstruction-r2-recovery-boundary-03/`

Diagnostic predecessors remain visible:

- `reconstruction-r2-recovery-boundary-01` is incomplete after a sandbox/GPU
  startup failure and has no acceptance trace;
- `reconstruction-r2-recovery-boundary-02` is diagnostic only. It exposed
  typed-outcome, reference, requery, aggregate-authenticity, and policy-version
  gaps; its trace uses policy `1.0.0` and cannot satisfy this candidate's
  `1.1.0` acceptance rule.

Primary acceptance checks:

- 26 unique proposals, beliefs, GateResults, outcomes, and finalized
  Envelopes;
- DecisionKind counts: 12 LA, 12 VA, 1 recovery, 1 interaction;
- schema counts: 24 × `1.1.0`, 2 × `1.2.0`;
- Gate counts: 12 `allow`, 12 `gather_evidence`, 1 `suspicious`, 1 `ask`;
- 26/26 `recommendation_applied=false`, zero policy errors;
- recovery and interaction typed outcomes both `matched`;
- interaction proposal excludes future human evidence; its outcome and
  RecoveryAttempt include/reference it;
- all proposal, belief, evidence, outcome, hypothesis, and RecoveryAttempt
  links resolve with the registered causal order;
- the manifest resolves to an immutable source-state identity containing the
  base commit, tracked binary diff, and hashes/snapshots for untracked governed
  source files; the explicitly out-of-scope `third_party/` reference remains
  untouched;
- frozen 24-decision behavior hash and all source terminal metrics match
  exactly;
- zero LA/VA model calls and tokens;
- targeted tests, full regression suite, and `git diff --check` pass.

Failure rule: any behavior/metric drift, future-evidence reference, unresolved
ID, policy error, unapplied-count mismatch, non-matched typed outcome, or
unexpected proposal count rejects the Run. The Run remains immutable
diagnostic evidence; fixes require a new Run ID.

The strongest permissible claim is: **the prototype represents this
registered episode's recovery and interaction boundaries without changing its
replayed navigation behavior.** It cannot establish stability, comparative
navigation benefit, or general effectiveness.

## Observed verification result

Run `reconstruction-r2-recovery-boundary-03` completed successfully on
2026-07-29 and passed every pre-registered acceptance check:

- 26 typed proposal → GateResult → outcome chains resolved;
- the expected 24 × schema 1.1.0 and 2 × schema 1.2.0 records were present;
- Gate counts were 12 `allow`, 12 `gather_evidence`, 1 `suspicious`, and
  1 `ask`;
- all 26 recommendations remained unapplied;
- recovery and interaction typed outcomes were both `matched` under their
  bounded meanings;
- the frozen 24-decision signature and complete EXP-008 terminal metrics
  matched exactly;
- LA/VA model usage was zero;
- the full regression suite passed 120/120 tests.

The derived report is
`docs/reconstruction/r2_recovery_interaction_boundary_verification.md`.
This result moves the extension from awaiting verification to verified
experimental evidence. It does not make schema 1.2 stable and does not update
the project ISA without joint review.

## Joint review resolution

1. Schema 1.2 remains experimental through R2; verification does not silently
   promote it into the stable contract.
2. Historical belief addressing uses
   `hypothesis_id + through_transition_id`; same-step revisions are distinct.
3. Failed patch validation resolves the current revision with contradicting
   evidence, then the next human answer reopens the same
   `instruction_mismatch`.
4. The focused builder remains L1 and a separately named L2
   `RecoveryInteractionWorkflow` owns retry/termination sequencing.
5. Correctness-sensitive consumers hard-reject unsupported exact versions;
   non-authoritative observability consumers may skip only with audit.
6. `information_source` and hypothesis-distinction labels remain attributable
   producer assertions in this version.
7. ISC-14 is split into referential integrity and the stronger evidence
   selection-completeness property.

Confirmed for this protocol: the historical baseline artifact remains
immutable, and corrected revision
`docs/reconstruction/exp008_behavioral_baseline_v2.json` supersedes it with
explicit correction provenance.
