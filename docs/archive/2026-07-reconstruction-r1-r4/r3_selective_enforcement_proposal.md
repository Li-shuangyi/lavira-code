# R3 Selective Enforcement Proposal

Status: **confirmed — R3.0/R3.1/R3.2 accepted**

Date: 2026-07-29

## Decision supported

R3 asks whether the verified Shadow Gate can become authoritative at the
`instruction_mismatch` recovery and human-interaction boundaries while normal
LaViRA LA/VA action selection remains unchanged.

Joint review was completed on 2026-07-29. R3.0 contracts, the registered
R3.1 deterministic parity replay, and the R3.2 negative-branch matrix are
accepted. No live navigation experiment is authorized.

## Goal

Make Gate recommendations causally effective only for:

1. activating typed `instruction_mismatch` recovery;
2. approving or rejecting a human clarification request;
3. selecting validation outcomes: continue, rollback/re-query, or
   `safe_terminate`.

The Gate must not select a direction, bbox, waypoint, navigation target, or
replacement LA/VA action.

## Why selective enforcement comes before full enforcement

If recovery/interaction and LA/VA action selection become authoritative in the
same treatment, a trajectory difference has at least two competing causes:

- the evidence-driven recovery/Ask mechanism;
- a new navigation policy that changes ordinary movement.

Restricting authority to recovery/interaction keeps the primary intervention
identifiable. A later R4 experiment can separately test evidence-driven LA/VA
selection.

## Competing hypotheses

### H1 — Isolated selective enforcement

The Gate can control recovery/interaction while every LA/VA action remains the
exact LaViRA proposal, except that an unresolved clarification may defer a
terminal STOP and return control to LaViRA for a fresh proposal.

Refuted by any Gate-selected direction, bbox, waypoint, synthetic movement
target, or LA/VA `recommendation_applied=true`.

### H2 — Hidden navigation-policy coupling

Recovery enforcement cannot be isolated because the current STOP/re-query
path mutates a VA STOP into a synthetic NAVIGATE target or otherwise changes
ordinary action selection.

Supported if an enforced recovery branch executes movement not proposed by a
subsequent LaViRA LA/VA decision.

### H3 — Contract context is insufficient

The Gate lacks decision-time evidence, belief revision, query-gate, source, or
budget context needed to distinguish `suspicious`, `ask`, and
`gather_evidence` reliably.

Supported by a false Ask, false recovery activation, silent schema fallback,
future-evidence reference, or a valid boundary that cannot be classified.

### H4 — Enforcement failure handling is unsafe or unauditable

Policy exceptions, missing references, provider failure, or exhausted budget
can produce an unrecorded action, repeated Ask, or ambiguous terminal result.

Supported by any applied action without an authoritative GateResult, any Ask
after budget exhaustion, or any terminal failure without a stable reason.

## Proposed enforcement surface

| Decision kind / boundary | R3 mode | May affect runtime? | Allowed effect |
|---|---|---:|---|
| `language_action` | `shadow` | no | record recommendation only |
| `vision_action` | `shadow` | no | record recommendation only |
| `recovery_action` | `enforced` | yes | activate or skip registered mismatch recovery |
| `interaction_action` | `enforced` | yes | Ask or skip/gather evidence |
| clarification validation | L2 enforced workflow | yes | continue, rollback/re-query, safe terminate |
| ordinary planner action | existing LaViRA | no Gate authority | execute LaViRA-selected movement |

### STOP deferral boundary

An unresolved provisional clarification may prevent the proposed STOP from
executing. This is a validation guard, not permission for the Gate to invent a
replacement movement.

After deferral:

1. the STOP candidate receives `deferred`;
2. recovery/interaction executes;
3. control returns to LaViRA;
4. the next movement must come from a new LA/VA proposal.

The current transitional behavior that rewrites STOP to a synthetic NAVIGATE
target must not be retained in R3.

## Blocking Data Contract issue

R2 confirmed that `EvidenceEnvelope.proposal` is the existing LaViRA action
and the action actually executed. Enforcement introduces valid candidates
that may be rejected or deferred. Reusing the same field while changing its
meaning would be an incompatible contract change.

### Recommended resolution: experimental schema 2.0

R3 enforced recovery/interaction Envelopes use an experimental 2.0 schema:

- `ActionProposal` explicitly means a candidate considered by the Gate;
- `DecisionGateResult.mode=enforced`;
- `recommendation_applied=true` means the Gate was authoritative, even when
  its selected result agrees with legacy behavior;
- `execution_disposition` is one of:
  - `executed`
  - `deferred`
  - `rejected`
  - `not_evaluated`
- executed action identity is explicit rather than inferred from proposal
  presence;
- rejected/deferred proposals receive typed outcomes and are never reported as
  executed.

LA/VA Shadow Envelopes remain schema 1.1 with
`recommendation_applied=false`. Schema 1.2 remains historical experimental
evidence and is not silently promoted or reinterpreted.

### Rejected alternative: silently reinterpret schema 1.2

Changing `proposal` from actual action to candidate while keeping 1.2 would
break correctness-sensitive consumers and contradict the confirmed
compatibility policy.

### Alternative for review: separate `ActionCandidate`

A new `ActionCandidate` contract could precede the existing actual-only
`ActionProposal`. This preserves R2 proposal semantics but introduces a second
action contract and a more complex candidate → Gate → proposal chain.

The recommended schema-2.0 approach is simpler, provided the major-version
boundary is explicit.

## Proposed authority semantics

`recommendation_applied` answers “Did this GateResult determine the runtime
disposition?”, not “Did the Gate disagree with legacy behavior?”

Therefore:

- LA/VA shadow result: always false;
- enforced recovery/interaction result: true whenever its disposition is
  executed, deferred, or rejected;
- policy error before an authoritative result: false, candidate Run rejected.

Agreement and authority are separate audit dimensions.

## Decision-time inputs

The enforced policy may consume only:

- the candidate `ActionProposal`;
- its exact BeliefSnapshot;
- exact `hypothesis_id + through_transition_id` revisions;
- referenced, non-future EvidenceItems;
- typed query-gate fields;
- source availability;
- clarification budget and failed-validation count;
- prior typed RecoveryAttempts and validation evidence explicitly referenced
  by the belief.

It may not read:

- future OutcomeObservations or episode metrics;
- unreferenced store contents;
- injection ground truth;
- raw legacy trace fields;
- Habitat internals;
- hidden scripted-provider replacement values.

## Proposed policy table

| Boundary condition | Authoritative decision | Runtime disposition |
|---|---|---|
| No confirmed hypothesis-specific quorum | `gather_evidence` | recovery candidate rejected |
| Confirmed quorum + supported active mismatch | `suspicious` | recovery candidate executed |
| Query not Necessary/Answerable/Grounded/Useful | `gather_evidence` | interaction candidate rejected |
| Query gates pass, source available, budget remains | `ask` | interaction candidate executed |
| Validation succeeds | `allow` | patch confirmed; navigation continues |
| Validation fails, useful query and budget remain | `ask` | patch rolled back; same hypothesis reopened by next answer |
| Third answer fails validation | `terminate` | `safe_terminate`; success=0; reason recorded |

The aggregate confirms only the landmark non-observation proposition. It may
support `instruction_mismatch`; it does not make the whole hypothesis
automatically true.

## Error and fallback policy

### LA/VA shadow

Retain R2 fail-open behavior:

- actual LaViRA action executes;
- recommendation becomes `allow + unknown`;
- stable policy-error reason is recorded;
- `recommendation_applied=false`.

### Enforced recovery/interaction

An exception or contract-integrity error must never silently execute Ask or
recovery:

- do not contact the human provider;
- do not apply a patch;
- emit a typed policy error and audit event;
- choose `gather_evidence` when another bounded observation is possible;
- otherwise choose `safe_terminate` with a stable terminal reason;
- reject the experimental Run regardless of fallback outcome.

This is operational containment, not evidence that the Gate worked.

## Minimum implementation increments

### R3.0 — Contract and policy tests

- experimental schema-2.0 disposition contract;
- mixed shadow/enforced mode invariants;
- no applied LA/VA recommendations;
- exact candidate/executed-action linkage;
- policy-error containment;
- no future or unresolved references.

No simulator or model calls.

### R3.1 — Deterministic parity replay

Replay accepted EXP-008 decisions and require:

- all 24 LA/VA proposals remain exact and shadow;
- only recovery/interaction boundaries are enforced;
- the expected recovery and Ask candidates are executed;
- zero synthetic movement is introduced;
- no recommendation is applied outside registered boundaries;
- behavior and terminal metrics match only if the enforced decisions agree
  with the accepted legacy path.

This supports boundary parity and isolation for one trace, not benefit.

### R3.2 — Controlled negative branch tests

Deterministic, non-GPU scenarios:

1. sub-quorum evidence → no recovery and no Ask;
2. quorum but failed query gates → recovery may activate, Ask rejected;
3. successful answer → confirm and continue;
4. first/second failed answer → rollback, progressively specific re-query;
5. third failed answer → ordinary failure with
   `clarification_budget_exhausted`;
6. policy exception / missing ref → no Ask side effect and Run rejection.

### R3.3 — Registered navigation experiment

Only after R3.0–R3.2 pass and a separate protocol is jointly approved.

## Experiment design

### Independent variable

Authority at recovery/interaction boundaries:

- control: R2 Shadow recommendations, legacy runtime authority;
- treatment: R3 enforced recovery/interaction authority.

LA/VA policy, model configuration, injection, evidence producers, question
budget, source, episode budget, and initial episode state remain controlled.

### Primary outcomes

For parity/isolation:

- count of applied recommendations by decision kind;
- LA/VA action identity and value equality;
- number of synthetic movement actions: required zero;
- candidate → GateResult → disposition → outcome referential integrity;
- provider calls only after an applied `ask`;
- policy errors: required zero.

For later navigation experiments:

- Success, SPL, nDTW/SDTW, distance-to-goal;
- detection-to-recovery latency;
- false recovery and false Ask counts;
- clarification count;
- rollback/re-query count;
- failure reason distribution.

### Confounders

- stochastic post-Ask LA/VA decisions;
- interaction consuming environment-step budget;
- scripted human answers leaking injection ground truth;
- STOP deferral changing timing;
- evidence producer assertions being mistaken for calibrated truth.

The parity replay controls stochasticity with full replay. A later live
experiment must register seeds/source decisions, interaction budget treatment,
and answer policy separately.

## Pre-registered acceptance for R3.0–R3.2

Confirmed only if:

- 100% LA/VA GateResults remain shadow and unapplied;
- 100% authoritative GateResults are recovery/interaction or typed validation
  boundaries;
- zero synthetic movement is selected by the Gate;
- every provider call has one prior applied `ask`;
- every executed/deferred/rejected candidate has one resolvable disposition;
- third failed clarification produces `success=0`,
  `safe_terminate`, and `clarification_budget_exhausted`;
- targeted tests, full regression, frozen baseline checks, and exact
  registered verifier pass.

Refuted if any LA/VA recommendation is applied, any candidate is reported as
executed when it was rejected/deferred, any unapproved provider call occurs,
or any future/unresolved reference affects a decision.

Inconclusive if required source artifacts are missing, a stochastic model call
occurs in the parity replay, or the run ends before the registered enforcement
boundary.

## Stopping rules

- Stop immediately on LA/VA mutation by the Gate.
- Stop immediately on provider contact without an applied `ask`.
- Stop immediately on future evidence, unresolved ID, silent schema fallback,
  or candidate/execution identity ambiguity.
- A failed candidate Run remains immutable diagnostic evidence; fixes use a
  new Run ID.
- Do not proceed to a live navigation experiment until R3.0–R3.2 pass.

## Maximum permissible claims

R3.0–R3.2 may establish only:

> Selective enforcement is correctly isolated to the registered
> recovery/interaction boundaries under deterministic tests and the accepted
> episode-312 parity trace.

They cannot establish navigation benefit, robustness, calibrated uncertainty,
human-answer correctness, or general effectiveness.

## Joint review questions

1. **Major-version boundary:** confirm experimental schema 2.0 for enforced
   candidates, or choose a separate `ActionCandidate` contract.
2. **STOP deferral:** confirm that validation may defer STOP but must return
   control to LaViRA without synthesizing a NAVIGATE target.
3. **Authority meaning:** confirm `recommendation_applied=true` means the Gate
   determined disposition, even when it agreed with legacy behavior.
4. **Error containment:** confirm enforced errors never Ask/apply patches and
   reject the Run; bounded gather is preferred before safe termination.
5. **Rollout gate:** confirm R3.0 contract tests → R3.1 parity replay → R3.2
   negative branches must pass before registering a live navigation
   experiment.

## Joint review resolution

ShuangYi confirmed all five recommendations on 2026-07-29:

1. enforced candidates use experimental schema 2.0;
2. STOP may defer but cannot synthesize a NAVIGATE target;
3. `recommendation_applied=true` records Gate authority, not disagreement;
4. enforced errors cannot Ask/apply patches and reject the candidate Run;
5. R3.0 → R3.1 → R3.2 must pass before any live experiment registration.

## R3.0 implementation checkpoint

Status: **implemented and locally verified — 2026-07-29**

Implemented:

- schema 2.0 `EnforcedEvidenceEnvelope`;
- explicit `ActionExecution` disposition and `ExecutedAction` identity;
- exact candidate/action/parameter linkage;
- schema-1 rejection of enforced results;
- schema-2 rejection of LA/VA authority;
- exact schema-2 consumer routing;
- pre-policy LA/VA boundary rejection;
- contained policy errors with no Ask/execution claim, bounded gather or safe
  termination, and mandatory Run rejection.

Verification:

- R3.0 targeted contract/schema tests: 15/15 passed;
- full local regression: 141/141 passed;
- frozen EXP-008 baseline verification passed within the full suite;
- `git diff --check` passed;
- zero simulator, GPU, provider, or model calls.

The initial full-suite attempt exposed a documentation-archive regression:
baseline v2 still referenced the deleted active-path baseline v1. The exact
v1 artifact was restored under the archive with its registered SHA-256
unchanged, and the provenance pointer was updated. This did not alter the
frozen behavior signature or metrics.

R3.0 establishes contract isolation only. ISC-28 remains open until R3.1
parity replay and R3.2 negative branches pass.

## R3.1 review checkpoint

A concrete deterministic parity protocol is precommitted at
`experiment_protocols/reconstruction_r3_selective_enforcement_parity.json`.
It authorizes implementation and local verification, but the GPU replay
still requires a separate execution permission.

The draft uses a full simulator replay rather than an offline rewrite of
Run-03 envelopes. Offline replacement of `shadow` with `enforced` would prove
only serialization, not runtime authority isolation. The proposed candidate
uses the current three-answer contract. This differs from the historical
Run-03 upper bound of four, but the registered path succeeds on answer one;
requesting another answer makes parity inconclusive and rejects the Run.

### R3.1 local implementation checkpoint

Historical checkpoint status: **superseded by the accepted R3.1 result below**

Implemented:

- one shared instruction-mismatch policy core;
- LA/VA shadow authority and schema-1 envelopes;
- recovery/interaction selective authority and schema-2 envelopes;
- runtime side effects gated by `execution.disposition=executed`;
- `enforced_gate_disposition` audit events before provider contact;
- an independent parity verifier that checks the frozen baseline, exact
  LA/VA identities, applied-authority counts, execution linkage, provider
  ordering, synthetic movement, policy errors, model usage, and complete
  terminal metrics.

Local verification:

- R3-focused integration tests: 45/45 passed;
- full regression: 149/149 passed;
- protocol JSON validation and `git diff --check`: passed;
- no simulator, GPU, API, provider, or model call was made.

### R3.1 registered result

Status: **accepted — 2026-07-29**

Run `reconstruction-r3-selective-enforcement-parity-01` completed in about
202 seconds and passed the independent verifier:

- 24/24 LA/VA actions were exact, shadow, and unapplied;
- one recovery and one interaction candidate were enforced and executed;
- schema distribution was 24 × 1.1.0 and 2 × 2.0.0;
- one provider call followed its prior applied Ask;
- synthetic movement, policy errors, model calls, and model tokens were zero;
- the complete EXP-008 terminal metric dictionary was exact.

Experiment-level evidence is stored at
`artifacts/experiments/RECONSTRUCTION-R3-PARITY/`.

This establishes R3.1 parity and isolation for the frozen episode-312 trace
only.

## R3.2 registered result

Status: **accepted — 2026-07-29**

The independent verifier accepted all six precommitted deterministic
negative branches through seven assertion tests:

- sub-quorum evidence produced neither recovery activation nor Ask;
- a rejected interaction produced no provider call or patch;
- successful validation confirmed the patch and continued;
- the first two failures rolled back their patches and produced
  progressively more specific questions;
- the third failure safe-terminated as ordinary failure with `success=0` and
  `terminal_reason=clarification_budget_exhausted`;
- initial and re-query policy errors produced `not_evaluated`, no
  unauthorized side effect, and candidate Run rejection.

The matrix exposed one real orchestration gap: the failed-validation re-query
path contacted the provider before checking the enforced interaction
disposition. R3.2 moved that provider contact behind the same
`execution.disposition=executed` boundary used by the initial Ask. It also
made the three-answer budget uniform in the production state object and
factory.

Verification:

- independent matrix verifier: 6/6 scenarios and 7/7 assertions accepted;
- full local regression: 156/156 passed;
- protocol JSON validation and `git diff --check`: passed;
- zero simulator, GPU, API, provider, or model calls were made by the
  verification command beyond deterministic in-process fixtures.

Experiment-level evidence is stored at
`artifacts/experiments/RECONSTRUCTION-R3-NEGATIVE/`.

R3.0–R3.2 establish selective-authority isolation for the registered
contracts, frozen replay, and deterministic branches only. They do not
establish navigation benefit, empirical branch frequency, or robustness
outside those cases. A live navigation experiment still requires a separate
jointly approved protocol.
