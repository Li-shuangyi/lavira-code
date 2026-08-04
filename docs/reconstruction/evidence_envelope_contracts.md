# Evidence Envelope Data Contracts

Status: **stable v1 selection contract + bounded schema 2.0/3.0 authority — 2026-07-30**

## Terminology

A **Data Contract** is a versioned agreement between components about data
shape, field meaning, required invariants, and compatibility behavior. It is
stronger than an example JSON object: producers and consumers can be tested
against it independently.

An **Evidence Envelope** is the auditable record surrounding one high-level
decision. It links the decision proposal to the evidence and belief state
available at that moment, plus later outcome observations.

## Contract family

### `EvidenceItem`

One attributable observation or claim.

Required fields:

- `evidence_id`: stable unique identifier within a Run.
- `source_modality`: `language`, `vision`, `geometry`, `execution`, or
  `human_feedback`.
- `evidence_level`: `atomic`, `aggregated`, or `derived`. Temporal persistence
  is represented as aggregated/derived evidence, not as a source modality.
- `producer`: canonical component that produced the EvidenceItem. Source
  details from upstream observations remain in `provenance`.
- `episode_id`, `step`: temporal scope.
- `claim`: normalized proposition being supported or challenged.
- `relation`: `supports`, `conflicts`, or `unknown`.
- `status`: `provisional`, `confirmed`, `rejected`, or `superseded`.
- `provenance`: source event IDs, model/config version, or human turn ID.

### `BeliefSnapshot`

The task facts and hypotheses visible to a decision.

Required fields:

- `belief_id`, `episode_id`, `step`.
- `original_instruction`.
- `active_instruction_patches`.
- `active_hypotheses`.
- `evidence_ids`.
- `hypothesis_revision_refs`: one
  `hypothesis_id + through_transition_id` pair for every active hypothesis.
  The transition watermark identifies the exact append-only state visible to
  this decision, including when multiple transitions share one step.

### `HypothesisState`

A candidate explanation kept separate from observed evidence.

Required fields:

- `hypothesis_id`, `hypothesis_type`.
- `assessment`: `inconclusive`, `supported`, or `contradicted`.
- `lifecycle`: `active` or `resolved`.
- `supporting_evidence_ids`, `conflicting_evidence_ids`.
- append-only `transition_ids`.

Stable hypothesis vocabulary:

- `insufficient_observation`
- `intent_ambiguity`
- `instruction_mismatch`
- `wrong_route_branch`
- `path_obstruction`
- `navigation_stagnation`
- `capability_insufficiency`

Only `instruction_mismatch` is active in the current implementation and
controlled-injection scope. The other values are reserved for compatibility.

`weakened` is not a current state. Changes in support are represented by new
evidence and an `assessment_updated` transition. `reopened` is also a
transition; after it occurs, lifecycle returns to `active`.

### `HypothesisTransition`

An append-only lifecycle or assessment transition.

Required fields:

- `transition_id`, `hypothesis_id`, `step`.
- `transition_type`: `opened`, `assessment_updated`, `resolved`, or
  `reopened`.
- `evidence_ids`.
- `from_assessment`, `to_assessment`, `from_lifecycle`, and `to_lifecycle`
  when applicable.

### `RecoveryAttempt`

A validation or repair action already considered or executed.

Required fields:

- `recovery_attempt_id`, `episode_id`, `step`, `action`.
- `expected_information_or_recovery`.
- `status`: `proposed`, `completed`, `failed`, or `not_applicable`.
- `produced_evidence_ids`.

### `SuspiciousNodeState`

The path-level anomaly record required by the problem definition.

Required fields:

- `suspicious_node_id`, `node_id`, `episode_id`.
- `instruction_segment`.
- `expected_evidence`.
- `actual_evidence_ids`.
- temporal `persistence`.
- `hypothesis_ids`, `recovery_attempt_ids`.
- `last_reliable_node_id`.

### `ActionProposal`

The high-level action selected by existing LaViRA or proposed by a future
policy.

Required fields:

- `proposal_id`, `episode_id`, `step`.
- `decision_kind`: `language_action`, `vision_action`, `recovery_action`, or
  `interaction_action`; each kind selects a validated typed parameters
  payload.
- `action`: normalized high-level action.
- `parameters`: direction, target, waypoint, or terminal reason.
- `evidence_ids`.
- `belief_id` and optional `uncertainty_state_id`.
- `expected_outcome`.
- `producer`: existing LaViRA, replay, recovery policy, or future policy.

#### Evidence selection policy

Every proposal uses
`all_canonical_episode_evidence_at_decision_time@1.0.0`. The policy requires
every canonical `EvidenceItem` already present for the same episode whose
step is not later than the proposal step. It preserves append-only history,
prevents producer-specific cherry-picking, and excludes future or
cross-episode evidence.

The L1 coverage oracle compares required and selected IDs before the proposal
is stored. Missing or unexpected IDs reject construction. Every runtime
proposal emits an `evidence_selection_audit` with the policy identity,
required IDs, selected IDs, missing IDs, unexpected IDs, and exact-coverage
result. This policy governs evidence references only; it does not select,
replace, reject, or execute an action.

### `DecisionGateResult`

A pre-execution assessment of an `ActionProposal`.

Required fields:

- `proposal_id`.
- `mode`: `observe_only`, `shadow`, or `enforced`.
- `decision`: `allow`, `gather_evidence`, `suspicious`, `ask`, or `terminate`.
- `support_status`: `sufficient`, `insufficient`, `conflicting`, or `unknown`.
- `reason_codes`.
- `missing_evidence`.
- `conflicting_evidence_ids`.
- `policy_id`, `policy_version`.
- `recommendation_applied`.

In observe-only mode, `decision` must be `allow`. In both observe-only and
shadow mode, `recommendation_applied` must be false. In shadow mode,
`decision` is a counterfactual recommendation; `EvidenceEnvelope.proposal`
remains the existing LaViRA action and the runtime action.

In enforced mode, `recommendation_applied` means the Gate had authority over
the candidate disposition. It does not mean the Gate disagreed with legacy
behavior.

### `ActionExecution` (experimental schema 2.0)

The runtime disposition of one enforced candidate.

Required fields:

- `proposal_id`.
- `disposition`: `executed`, `deferred`, `rejected`, or `not_evaluated`.
- `executed_action`, present only for `executed`.
- `reason_codes`.

An `executed_action` contains the candidate `proposal_id`, exact `action` and
`parameters`, and the runtime `executor`. Schema 2.0 rejects an executed
identity that differs from the candidate. Non-executed dispositions cannot
contain an executed action.

`executed`, `deferred`, and `rejected` require
`recommendation_applied=true`. `not_evaluated` is reserved for contained
policy/contract errors, requires `recommendation_applied=false`, and rejects
the candidate Run.

### `OutcomeObservation`

A post-execution comparison between expected and observed outcome.

Required fields:

- `proposal_id`, `episode_id`, `start_step`, `end_step`.
- `observations`.
- `outcome_status`: `matched`, `violated`, `inconclusive`, or `not_evaluated`.
- `evidence_ids`.

### `EvidenceEnvelope`

The top-level compatibility unit.

Required fields:

- `schema_name`: `mis_vln.evidence_envelope`.
- `schema_version`: semantic contract version.
- `run_id`, `experiment_id`, `episode_id`, `step`.
- `proposal`.
- `belief_ref`.
- `evidence_refs`.
- `gate_result`.
- `outcome_ref`, nullable until validation.

The existing `EvidenceEnvelope` class retains schema-1 semantics and rejects
an enforced GateResult.

### `EnforcedEvidenceEnvelope` (experimental schema 2.0)

Schema 2.0 represents an enforced candidate, not a historical action already
executed by LaViRA. It adds the required `execution` record and accepts only
`recovery_action` or `interaction_action`. LA/VA remain schema-1 shadow
records and cannot enter this contract.

## Compatibility policy

- Additive optional fields are backward compatible within a major version.
- Removing a field, changing its meaning, or tightening accepted values
  requires a major version.
- Producers must emit an explicit `schema_version`.
- Correctness-sensitive consumers must hard-reject every unsupported exact
  version; they may not interpret 1.2 as 1.1.
- Non-authoritative observability consumers may skip an unsupported record
  only when they append an audit containing schema name, version,
  decision kind, action, and reason.
- Supported records dispatch on exact `schema_version + decision_kind`.
- Unknown optional fields must be preserved by pass-through adapters.
- Legacy trace events remain valid inputs through explicit adapters; they are
  not silently reinterpreted as native contract records.

Canonical envelopes contain references only; Dashboard and exporters must not
change this storage contract by embedding fully resolved records.

## Deferred v1 refinements

The following are additive refinements, not permission to change confirmed
semantics silently:

1. Final identifier encoding while preserving Run-wide uniqueness.
2. Typed predicate details for `claim`.
3. Calibrated numeric confidence, after a calibration protocol exists.
4. Expansion of normalized actions beyond current LA/VA decisions.
5. Additional provenance fields for new producers.

## R2 experimental extensions

Schema 1.2 remains experimental. R2 verifies its exact historical belief
addressing and mixed-version consumer policy without promoting 1.2 to the
stable v1 contract. Promotion requires the separately reviewed R3 gate.

## R3.0 experimental extension

Schema 2.0 is intentionally a separate major-version dataclass rather than an
in-place reinterpretation of schema 1.x. Its current scope is local contract
and policy-error tests only:

- exact candidate → GateResult → execution linkage;
- enforced authority restricted to recovery/interaction;
- LA/VA remain shadow and unapplied;
- policy errors do not Ask, apply a patch, or claim execution;
- bounded gather is preferred, otherwise safe termination, and the Run is
  rejected.

This does not authorize runtime enforcement, deterministic parity replay, or
a live navigation experiment.
