# R1 Observe-Only Evidence Envelope Verification

Status: **verified 2026-07-29**

## Deterministic behavioral equivalence

- Baseline: `EXP-008/exp008-effective-loop-demo-02/episode-312`
- Verification Run: `reconstruction-r1-full-replay-01`
- Replay mode: `full`
- Replayed decisions: 24/24
- LA/VA API calls: 0
- Frozen behavioral signature excludes replay provenance and compares only
  event, step, selected action, direction, and target.
- Behavioral signature:
  `84d4cfe55dfdeafd7ffc5fb22d53ad38fbec0caacc6a652be4cd3913de4a3b34`
- Result: exact match

Terminal metrics also match exactly:

- `steps_taken=351`
- `distance_to_goal=2.6603522300720215`
- `success=1`
- `oracle_success=1`
- `path_length=20.46572494506836`
- `spl=0.32794402556436975`
- `ndtw=0.2946098049576996`
- `sdtw=0.2946098049576996`

Every high-level decision emitted one Evidence Envelope. All 24 envelopes used
`mode=observe_only` and `decision=allow`.

The initial baseline schema incorrectly included `_decision_replay.index`.
That field describes decision provenance, not selected navigation behavior, and
differs by construction between a live post-Ask run and a full replay. Baseline
schema 1.1 excludes replay provenance; provenance remains available for a
separate audit.

## Live stochastic check

Run `reconstruction-r1-equivalence-02` preserved the exact 15-decision
pre-Ask prefix and the step-157 interaction boundary. Its first live post-Ask
VA decision diverged at step 160, which is expected because the accepted
EXP-008 post-Ask decisions were sampled rather than replayed. The run still
completed successfully at step 223.

This live divergence is model sampling variance, not evidence of a
reconstruction regression. Deterministic full replay is the blocking
behavior-equivalence check.

## Evidence ID grounding

Verification Run `reconstruction-r1-evidence-replay-01` added append-only
EvidenceItems for relevant landmark observations:

- 18 EvidenceItems recorded;
- 18/18 Evidence IDs unique;
- 24/24 high-level decisions emitted Envelopes;
- 24/24 gate results remained `observe_only + allow`;
- frozen behavior signature remained unchanged;
- terminal metrics remained an exact EXP-008 match.

Ordering prevents future-information leakage:

- step 157 LA Envelope references the 8 EvidenceItems available before that
  decision;
- the step 157 landmark observation becomes the ninth EvidenceItem only after
  the decision;
- step 160 VA Envelope references all 9 prior EvidenceItems;
- step 212 VA Envelope references 17 prior EvidenceItems, while its own
  observation is appended afterward as item 18.

Unknown or instruction-irrelevant legacy observations remain in the legacy
trace but are not promoted to EvidenceItems.

## Human clarification and hypothesis grounding

Verification Run `reconstruction-r1-hypothesis-replay-01` connected the
existing dialogue boundary to canonical evidence and hypothesis contracts:

- the step-157 answer became one atomic `human_feedback` EvidenceItem;
- its normalized claim states that `lounge chairs`
  `replaces_unreliable_landmark` `red sofa`;
- the adapter opened one `instruction_mismatch` HypothesisState with one
  append-only `opened` HypothesisTransition;
- the hypothesis referenced all 10 EvidenceItems available after the
  clarification: nine prior landmark observations and the human answer;
- the step-157 LA proposal preceded the clarification and therefore had no
  `uncertainty_state_id`;
- the step-160 VA proposal and every later proposal referenced
  `hypothesis:312:instruction_mismatch`;
- 19 EvidenceItems, one hypothesis transition, and 24 Envelopes were recorded;
- all 24 gates remained `observe_only + allow`;
- all 24 decisions and terminal metrics remained an exact EXP-008 match;
- LA/VA model calls remained zero under deterministic full replay.

Only `instruction_mismatch` is activated. The other six stable hypothesis
types are represented in the contract vocabulary but cannot yet be opened by
the current adapter.

## Belief snapshots and validated lifecycle

Verification Run `reconstruction-r1-belief-lifecycle-replay-02` made every
Envelope belief reference resolvable and connected execution validation to
the hypothesis lifecycle:

- 24 immutable BeliefSnapshots were recorded for 24 Envelopes;
- 24/24 `belief_ref` values resolved to a stored BeliefSnapshot;
- every snapshot captured the decision-time instruction, active instruction
  patches, active hypothesis IDs, and evidence IDs;
- step 157 opened `instruction_mismatch` as `active + supported`;
- step 169 replacement-landmark observation appended confirmed supporting
  evidence and resolved it as `resolved + supported`;
- step 212 STOP validation supplied another confirmed supporting EvidenceItem
  and appended `assessment_updated` while preserving the resolved lifecycle;
- 21 EvidenceItems and three HypothesisTransitions were recorded in total;
- all 24 gates remained `observe_only + allow`;
- the frozen behavior signature and terminal metrics remained an exact
  EXP-008 match;
- LA/VA model calls remained zero.

The preceding probe `reconstruction-r1-belief-lifecycle-replay-01` stopped at
step 212 before action execution because the first implementation attempted
to resolve an already-resolved hypothesis. The corrected rule treats repeated
successful validation as an append-only `assessment_updated` transition on
the resolved state. The failed probe is diagnostic evidence, not an accepted
verification Run.

## Outcome and recovery closure

Verification Run `reconstruction-r1-envelope-final-replay-01` completed the
R1 reference graph:

- 24 initial Envelopes retained `outcome_ref=null` at decision time;
- 24 OutcomeObservations closed the 24 sequential proposal execution
  intervals;
- 24 append-only finalized Envelope projections referenced those outcomes;
- 24/24 `outcome_ref → outcome_id → proposal_id` chains resolved exactly;
- the final STOP proposal produced a `matched` episode-end outcome;
- the other 23 outcomes remained `inconclusive` because the legacy producer
  did not declare a falsifiable expected navigation result;
- one completed `request_human_clarification` RecoveryAttempt referenced the
  human-feedback EvidenceItem it produced and the affected
  `instruction_mismatch` hypothesis;
- the frozen behavior signature and terminal metrics remained an exact
  EXP-008 match;
- LA/VA model calls remained zero.

Finalization is append-only: it does not overwrite the decision-time
Envelope. Consumers reconstruct current state by selecting the finalized
projection when one exists.
