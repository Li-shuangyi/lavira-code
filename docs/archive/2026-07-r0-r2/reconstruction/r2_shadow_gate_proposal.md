# R2 Shadow Decision Gate Proposal

Status: **stable v1 — confirmed 2026-07-29**

## Scope

R2 evaluates each existing LA/VA `ActionProposal` and records a
counterfactual gate recommendation. It never changes, delays, replaces, or
rejects the runtime action.

The first policy is deliberately scoped to `instruction_mismatch`. It is not a
general navigation-safety or goal-completion policy.

## Stable v1 contract clarification

`EvidenceEnvelope.proposal` remains the action selected by existing LaViRA and
the action actually executed.

`DecisionGateResult.decision` is only a recommendation when
`mode=shadow`. Three additive fields make that distinction auditable:

- `policy_id`
- `policy_version`
- `recommendation_applied`

For both `observe_only` and `shadow`, `recommendation_applied` must be false.
R2 does not implement `enforced`.

`support_status=unknown` is retained for a proposal with no registered signal
or for fail-open handling. This value should be added to the stable contract
document, where it is currently omitted despite already existing in the v1
code contract.

Shadow Envelopes use schema version `1.1.0`; observe-only Envelopes remain
`1.0.0`. The minor bump reflects additive, backward-compatible GateResult
fields without changing the stable major contract.

## Exact policy inputs

The policy receives only:

- the `ActionProposal`;
- the exact `BeliefSnapshot` referenced by `proposal.belief_id`;
- the exact ordered EvidenceItems referenced by `proposal.evidence_ids`;
- the exact active HypothesisStates referenced by the belief.

It rejects cross-episode references and evidence whose step is later than the
proposal step. It cannot read OutcomeObservations, episode metrics, Habitat,
legacy decision dictionaries, or unreferenced store contents.

## R2 v1 recommendations

The first policy emits only `allow` and `gather_evidence`.

| Decision-time condition | Recommendation | Support status |
|---|---|---|
| No registered mismatch signal | `allow` | `unknown` |
| Confirmed instruction patch, non-terminal proposal | `allow` | `sufficient` |
| Landmark conflicts lack count/source/location diversity | `gather_evidence` | `insufficient` |
| Conflict quorum exists but typed recovery feasibility is unavailable | `gather_evidence` | `conflicting` |
| Active instruction mismatch lacks confirmed replacement validation | `gather_evidence` | `insufficient` |
| STOP lacks current goal-region evidence | `gather_evidence` | `insufficient` |

`suspicious`, `ask`, and `terminate` remain reserved but are not emitted by
this LA/VA policy:

- `suspicious` occurs after an observation can establish quorum, not
  necessarily at the preceding decision boundary;
- `ask` additionally needs typed Necessary/Answerable/Grounded/Useful,
  source-availability, and question-budget inputs;
- `terminate` needs typed proof that no useful recovery or query remains.

Those recommendations require a separately reviewed recovery/interaction gate
boundary. They must not be inferred by reading future trace events.

## EXP-008 episode-312 pre-registered expectation

Using only evidence available before each proposal:

- `allow`: steps 12, 18, 48, 51, 77, 78, 172, 173, 179, 180, 181, 211;
- `gather_evidence`: steps 81, 82, 85, 86, 116, 119, 128, 129, 157, 160,
  169, 212.

Step 157 is intentionally `gather_evidence`: its LA proposal sees eight
conflicts from location 0. The location-1 observation that establishes quorum
is appended only after that proposal.

Step 169 remains `gather_evidence`: the current LA response reports the
replacement landmark, but canonical validation evidence is appended after the
gate. Step 172 can use that confirmed evidence.

Step 212 STOP remains `gather_evidence`: decision-time canonical evidence
confirms the instruction patch, not that the current pose satisfies the goal
region. Episode-end success is future information and cannot justify the
pre-execution gate.

## Safety and failure behavior

- Same canonical input produces the same recommendation.
- The policy is pure and does not mutate contracts or stores.
- Any policy exception fails open to `allow + unknown` with a stable
  `shadow_policy_error:<type>` reason code.
- `recommendation_applied` is always false.
- The original decision object must retain identity and value.
- EXP-008 behavioral signature and terminal metrics must remain exact.

## Confirmed review decisions

1. Add the three additive `DecisionGateResult` fields.
2. R2 v1 emits only `allow` and `gather_evidence`.
3. STOP requires current goal-region evidence.
4. Continue in this order:
   - aggregated quorum EvidenceItems;
   - a recovery/interaction ActionProposal boundary;
   - typed terminal-condition evidence.
