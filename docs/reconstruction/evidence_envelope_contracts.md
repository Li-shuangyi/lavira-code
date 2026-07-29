# Evidence Envelope Data Contracts

Status: **stable v1 — confirmed 2026-07-29**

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
- `source`: producing component or information source.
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
- `decision_kind`: `language_action` or `vision_action`; each kind selects a
  validated typed parameters payload.
- `action`: normalized high-level action.
- `parameters`: direction, target, waypoint, or terminal reason.
- `evidence_ids`.
- `belief_id` and optional `uncertainty_state_id`.
- `expected_outcome`.
- `producer`: existing LaViRA, replay, recovery policy, or future policy.

### `DecisionGateResult`

A pre-execution assessment of an `ActionProposal`.

Required fields:

- `proposal_id`.
- `mode`: `observe_only`, `shadow`, or `enforced`.
- `decision`: `allow`, `gather_evidence`, `suspicious`, `ask`, or `terminate`.
- `support_status`: `sufficient`, `insufficient`, or `conflicting`.
- `reason_codes`.
- `missing_evidence`.
- `conflicting_evidence_ids`.

In the first prototype, `mode` must be `observe_only` and `decision` cannot
change the existing action.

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

## Compatibility policy

- Additive optional fields are backward compatible within a major version.
- Removing a field, changing its meaning, or tightening accepted values
  requires a major version.
- Producers must emit an explicit `schema_version`.
- Consumers must reject unsupported major versions instead of silently
  guessing.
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
