# R3 Retrospective

Status: **root-cause evidence complete; corrective actions pending R4 review**

Date: 2026-07-30

This retrospective analyzes the accepted R3.3a operational smoke and the
registered deterministic and fixed-image root-cause experiments that followed
it. It does not change runtime behavior, promote LA/VA enforcement, or claim
that a different Gate decision or another movement would have produced
navigation success.

## Outcome in one sentence

R3 achieved its bounded authority-isolation objective, while the live Run
exposed a separate legacy terminal-decision failure: STOP-oriented prompt
guidance and missing LA-to-VA terminal-state consistency produced an
unsupported STOP, clarification validation deterministically admitted it as a
terminal action, and the Shadow Gate had neither a positive terminal policy
nor runtime authority to prevent it.

## Confirmed facts

### Operational and authority facts

- The 15-decision replay prefix was exact through recovery at step 157.
- Recovery and interaction each had one applied, executed schema-2
  disposition.
- The provider was contacted once and only after the applied Ask.
- All 13 post-recovery live LA/VA proposals remained schema 1.1, Shadow, and
  unapplied.
- No synthetic movement or policy error occurred.
- The final VA `STOP` was executed by legacy LaViRA authority.

### Evidence state before STOP

- The `red sofa` mismatch had already been supported by the registered
  multi-source, multi-location aggregate.
- Human clarification supplied `lounge chairs` as the replacement landmark.
- Direct replacement-landmark observation had confirmed the instruction
  patch at step 168.
- The step-252 BeliefSnapshot therefore contained a confirmed instruction
  patch and no active hypothesis.
- Its EvidenceItem references established landmark mismatch and patch
  validation. They did not include a typed claim that the agent currently
  occupied the goal region.

### Final decision facts

- At step 251, LA said the final TODO remained pending and proposed navigating
  forward toward the lounge chairs.
- At step 252, before another movement was executed, VA changed the decision
  to `STOP`.
- VA's target bbox covered the visible lounge-chair area. Its text described
  that bbox as the “platform at the end of the pool adjacent to the lounge
  chairs.”
- The image directly supports that lounge chairs were visible. It does not by
  itself establish the agent's current geodesic distance to the goal or prove
  that the selected chair pixels are the required standing region.
- The Shadow Gate returned `gather_evidence`,
  `terminal_condition_not_grounded`, and missing
  `current_goal_region_observation`.
- The simulator ended the episode with `distance_to_goal=3.5664`, outside the
  configured 3.0-metre success radius, so `success=0`.

## Registered root-cause experiments

### Deterministic terminal-contract matrix

`eval_scripts/verify_r3_terminal_root_cause.py` replayed the registered
step-251/252 trace facts and varied the inputs to the legacy STOP validator:

- the step-251 LA decision was `NAVIGATE`, its final TODO was `pending`, and
  the pose was unchanged before the step-252 VA `STOP`;
- after the instruction patch was confirmed, all twelve tested combinations
  admitted STOP;
- changing final TODO status between `pending` and `completed` did not change
  the result;
- adding or removing a synthetic `goal_region_supported` field did not change
  the result;
- changing current replacement visibility among `observed`, `not_observed`,
  and `unknown` did not change the result after patch confirmation.

The class sweep found one runtime STOP-admission path. Its
`validate_stop_proposal()` call validates clarification execution, not
terminal completion. A confirmed patch returns `next_action=continue`, while
the caller treats every non-`requery` result as permission to execute the
terminal action. This deterministically upgrades “the replacement fact
remains valid” into “STOP is admissible.”

### Fixed-image VA terminal ablation

The precommitted
`RECONSTRUCTION-R3-VA-TERMINAL-ABLATION` experiment held the derived
step-252 RGB image, model (`qwen3-vl-32b-instruct`), and temperature (`0`)
fixed. It ran four conditions with three replicates each:

- A, reconstructed original prompt: 3/3 `STOP`;
- B, remove only the two guidelines suggesting STOP when the destination is
  visible or the robot appears close: 3/3 `NAVIGATE`;
- C, retain the original prompt and add that the final LA TODO is pending, no
  movement occurred, and landmark visibility does not prove occupancy: 3/3
  `NAVIGATE`;
- D, perception only: 3/3 identified lounge chairs and a poolside standing
  surface, while 3/3 said that the image alone did not prove the agent occupied
  the goal region.

The independent verifier accepted all twelve results. This supports explicit
STOP suggestion and missing terminal-state consistency as causal factors for
this fixed reconstructed input. Condition D shows that the model can separate
the visible object, standing surface, and occupancy proposition when the task
asks for that distinction; it does not prove that visual ambiguity played no
role under the original action prompt.

The historical API request body was not retained. Condition A was reconstructed
from the registered trace and source prompt implementation, so this is not a
byte-exact historical prompt replay and does not support a general claim about
the model.

## What the current Gate actually knows

The current STOP branch in `InstructionMismatchDecisionPolicy` is
unconditional:

```text
if action == STOP:
    return gather_evidence(
        missing=current_goal_region_observation
    )
```

It does not search the EvidenceStore for a positive goal-region observation,
evaluate geometry, or distinguish a well-grounded STOP from an unsupported
STOP. Therefore:

- its objection in this Run is consistent with the missing contract data;
- the result must not be interpreted as proof that the Gate knew the agent was
  outside the success radius;
- if enabled unchanged, it would defer every STOP, including a potentially
  correct one.

This is a safe Shadow probe, not a production terminal policy.

## Diagnostic interpretation

### Experimentally supported causal chain

1. The original VA prompt explicitly suggested STOP when the destination was
   visible or the robot appeared close. Removing only those suggestions changed
   all three fixed-input responses from STOP to NAVIGATE.
2. The VA prompt carried the LA progress text but did not make its pending
   terminal state binding. Adding an explicit no-movement and pending-TODO
   consistency rule changed all three responses from STOP to NAVIGATE.
3. Under the original action prompt, VA described visible chairs as a platform
   and inferred that the robot was already close enough to finish. Under a
   perception-only prompt, the same model consistently separated chairs,
   standing surface, and unproven agent occupancy.
4. The runtime STOP validator did not test any terminal proposition. Because
   the replacement patch was already confirmed, clarification validation
   returned `continue`, which the caller deterministically interpreted as
   permission to queue STOP.
5. The Gate's unconditional STOP branch objected, but it could not recognize a
   positively supported STOP and remained unapplied by the confirmed R3
   authority boundary.

The Evidence Envelope could verify the replacement fact but could not verify
the terminal spatial relation. “The lounge chairs exist and are visible” and
“the agent is standing in the required goal region near them” are different
claims.

### Not supported

The Run does not show that:

- applying the Shadow recommendation would necessarily have succeeded;
- one more forward action was safe or sufficient;
- the Gate was more spatially accurate than VA;
- selective enforcement improves navigation;
- the 3.0-metre simulator threshold should be exposed to the model as oracle
  information.

## Root design gap

R3 has a typed contract for evidence-backed recovery and interaction, but not
yet for evidence-backed terminal completion. The missing abstraction is not
another landmark-confidence scalar. It is a typed, auditable distinction
between:

- `landmark_visible`;
- `goal_region_identified`;
- `goal_region_reachable`;
- `agent_in_goal_region`;
- `terminal_completion_supported`.

These claims require different producers and must not be inferred from one
another merely because they occur in the same image.

## R3 closure versus R4 responsibility

R3 remains accepted for its registered objective: recovery and interaction
authority were isolated, all LA/VA proposals remained Shadow, and no
unauthorized side effect or synthetic movement occurred. The failed navigation
outcome does not invalidate that authority-isolation result.

The retrospective nevertheless records one existing safety defect that should
not wait for broad R4 completion: a confirmed clarification patch must not by
itself authorize STOP. Correcting that legacy admission rule requires a
separately reviewed implementation and regression task; this retrospective
does not silently change runtime behavior.

R4 owns the architectural work needed to make terminal decisions evidence
driven:

- a typed terminal-evidence contract;
- LA-to-VA terminal-state continuity;
- a policy that distinguishes supported from unsupported STOP;
- typed evidence gathering and bounded deferral;
- a registered terminal-policy ablation separate from general navigation.

## Requirements proposed for R4 review

These are proposals, not accepted consensus.

1. **STOP is its own authority boundary.** Do not turn on general LA/VA
   enforcement merely to handle terminal decisions.
2. **A positive STOP policy must be evidence-sensitive.** It must allow a
   supported STOP as well as defer an unsupported one; the current
   unconditional rule is insufficient.
3. **No oracle leakage.** Simulator `distance_to_goal` is evaluation evidence
   available after the decision, not a decision-time input to the production
   Gate.
4. **Separate object from region.** Replacement-landmark visibility cannot
   satisfy `agent_in_goal_region`.
5. **Gate does not generate movement.** On `gather_evidence`, control returns
   to a registered LaViRA candidate-generation workflow with a typed evidence
   request.
6. **Bounded deferral.** Repeated unsupported STOP proposals need an explicit
   retry budget and ordinary failure semantics; the system must not loop
   forever.
7. **Outcome closes the loop.** Terminal metrics may label the preceding STOP
   outcome as matched or violated for audit and learning, but cannot
   retroactively justify the decision.
8. **Ablate the terminal policy separately.** A future registered comparison
   should isolate STOP handling from recovery activation, human interaction,
   and general movement selection.

## Open questions for joint review

1. What non-oracle evidence is sufficient to support
   `agent_in_goal_region`—visual region grounding, local map topology,
   navigation progress, motion history, or a registered combination?
2. Should terminal evidence be categorical only in v1, or include an optional
   geometric estimate with declared calibration provenance?
3. After an unsupported STOP, should LaViRA receive:
   - a request for another observation,
   - a request for a new candidate action,
   - or a typed `terminal_verification` subtask?
4. What retry budget and terminal reason should apply when completion remains
   ungrounded?
5. Should R4 first enforce only the STOP boundary while leaving all NAVIGATE
   proposals Shadow?

## Recommended next decision

Review and agree on the terminal-evidence contract before drafting broad R4
LA/VA enforcement. The smallest coherent R4 candidate is likely selective
STOP enforcement with a real evidence-sensitive policy and bounded deferral,
while ordinary NAVIGATE action selection remains LaViRA authority.
