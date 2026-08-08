# R3.3 Live Navigation Experiment Proposal

Status: **R3.3a accepted as an operational smoke; R3.3b deferred**

Date: 2026-07-29

## Decision supported

R3.0–R3.2 established contract isolation, frozen-trace parity, and
deterministic negative-branch behavior. R3.3 asks two narrower questions:

1. can the accepted selective-enforcement path complete a live
   post-recovery navigation Run with fully auditable authority and side
   effects?
2. when Shadow legacy authority and selective enforcement actually disagree,
   does enforcement prevent the registered unsupported side effect without
   changing LA/VA action selection itself?

R3.3 does not authorize LA/VA enforcement and is not an R4 navigation-benefit
claim.

## Identifiability problem in the earlier draft

The earlier control/treatment sketch used:

- control: Shadow Gate plus legacy runtime authority;
- treatment: selective enforcement at recovery/interaction boundaries.

For the accepted episode-312 positive path, both policies activate the same
recovery and execute the same Ask. The nominal authority setting changes, but
the effective action does not. Post-Ask trajectories may then differ only
because of live LA/VA model sampling.

Repeating that pair cannot identify a Gate effect on navigation. It can serve
as an operational smoke test, but not as causal evidence for benefit.

## Recommended two-stage design

### R3.3a — Operational live smoke

Purpose: verify that the accepted R3 path works with live post-recovery LA/VA
decisions rather than full replay.

Fixed controls:

- episode: 312;
- injection: `lounge chairs → red sofa`;
- deterministic replay: the registered prefix only;
- replay mode: `prefix_until_recovery`;
- Gate mode: `selective_enforced`;
- dialogue provider and answer policy: fixed and versioned;
- question budget: 3;
- detector quorum: 3 observations, 2 sources, 2 locations;
- episode-step budget, model configuration, and source trace hash: fixed;
- one smoke Run only.

Acceptance:

- the deterministic prefix is exact;
- LA/VA envelopes remain Shadow and unapplied;
- recovery/interaction candidates use schema 2.0 and every runtime side effect
  follows `execution.disposition=executed`;
- provider contact occurs only after an applied Ask;
- no synthetic movement or policy error occurs;
- terminal metrics and failure reason are complete;
- the Run is reported regardless of navigation success.

Maximum claim:

> Selective enforcement completed one auditable live post-recovery Run for
> the registered episode-312 case.

It cannot establish improvement, robustness, or general effectiveness.

### R3.3b — Registered disagreement pair

Purpose: test authority causally only where Shadow legacy authority and the
Gate produce different effective interaction decisions.

A valid pair must pre-register one naturally reachable, non-oracle condition
in which:

- legacy authority would contact the provider or apply a patch;
- the Gate rejects or cannot evaluate that interaction using only
  decision-time inputs;
- control and treatment share the exact source prefix, environment state,
  evidence history, provider availability, question budget, and model
  configuration up to the disagreement boundary.

Paired conditions:

- control: `shadow`; record the recommendation but preserve legacy authority;
- treatment: `selective_enforced`; apply the registered Gate disposition.

Primary outcomes:

- unauthorized provider-call count;
- unauthorized patch count;
- disposition/outcome referential integrity;
- first post-boundary LA/VA action identity, if both branches continue;
- terminal reason and complete navigation metrics.

The disagreement condition must not be manufactured by leaking injection
ground truth into the Gate or by forcing a policy exception. Policy-exception
containment is already covered by R3.2 and is not navigation evidence.

### Current reachability audit

The 2026-07-29 code audit found no naturally reachable disagreement in the
current episode-312 production path:

1. `LandmarkInteractionPolicy` computes the four query-gate flags;
2. legacy orchestration uses those flags to choose request versus skip;
3. the same flags and evidence context are copied into the
   `ActionProposal`;
4. selective enforcement validates that same decision and context.

Consequently, a well-formed positive request is approved by both paths and a
legacy query-gate failure is already converted to skip before the selective
Gate sees it. The only current disagreement sources are malformed/stale
contracts or policy errors, which R3.2 already tests deterministically.

R3.3b therefore has no valid current fixture and remains unregistered.
Creating an artificial policy failure merely to produce different behavior
would not be evidence of navigation benefit.

## Joint review checkpoint

On 2026-07-29, ShuangYi confirmed R3.3a as a single operational smoke rather
than an effect experiment. The frozen protocol is
`experiment_protocols/reconstruction_r3_live_smoke.json`.

R3.3b remains deferred. This confirmation does not authorize LA/VA
enforcement or expand the maximum claim.

### Pre-launch execution note

The first candidate ID, `reconstruction-r3-live-smoke-01`, was rejected
before simulator startup because the restricted execution context exposed
zero CUDA devices to PyTorch. It produced no episode trace, provider call, or
model call and is not a scientific sample. Its incomplete artifacts are
retained.

The protocol candidate ID is amended to
`reconstruction-r3-live-smoke-02`; all scientific controls and acceptance
rules remain unchanged.

## R3.3a result

The one valid attempted Run,
`reconstruction-r3-live-smoke-02`, completed on 2026-07-29 and passed the
independent operational verifier:

- all 15 replay-prefix decisions were identical through the step-157 recovery
  boundary;
- recovery and interaction each had one applied, executed schema-2
  disposition;
- the single provider call followed its applied Ask;
- all 13 live post-recovery LA/VA proposals remained Shadow and unapplied;
- no synthetic movement or policy error occurred;
- all terminal metrics and model-usage artifacts were complete.

The navigation task itself failed: `success=0`, `SPL=0`, and
`distance_to_goal=3.5664`. This does not reject the operational smoke because
the protocol explicitly required reporting the unique valid attempt
regardless of navigation success and prohibited a retry for navigation
failure.

At the final VA `STOP`, the Shadow Gate recommended `gather_evidence` with
`terminal_condition_not_grounded`. The recommendation remained unapplied, so
LaViRA retained action authority and executed `STOP`. This is useful authority
isolation evidence, not evidence that enforcing the recommendation would have
improved navigation.

Canonical result:
`artifacts/experiments/RECONSTRUCTION-R3-LIVE-SMOKE/summary.json`.

## Stop rules

- Stop before provider contact if an Ask lacks a prior applied disposition.
- Reject the Run if an LA/VA recommendation is applied or a movement action is
  synthesized by the Gate.
- Reject the pair if the pre-disagreement state or evidence history differs.
- Stop after R3.3a if the live smoke has a policy error, incomplete artifacts,
  or prefix mismatch.
- Do not run R3.3b until its concrete disagreement condition is jointly
  reviewed and registered.

## Recommendation

Approve R3.3a as an operational smoke only. Do not approve the earlier
positive-path Shadow-versus-Enforced repeated comparison as a navigation
benefit experiment. Keep R3.3b deferred until a future evidence policy or
controlled mismatch creates a real decision-time disagreement.

Before R3.3b, first inspect the current interaction gates and select a real,
decision-time disagreement condition. If no such condition is reachable
without artificial policy failure, record that the present episode cannot
identify an authority effect and move the causal comparison to a later
controlled mismatch case.

## Relationship to R4

R4 unifies contract consumption across LA/VA, recovery, interaction, belief
updates, and outcome validation. R3.3 does not grant the Gate authority over
LA/VA. Any R4 proposal must separately define:

- the LA/VA evidence-selection policy;
- what `allow`, `gather`, `reject`, and safe deferral mean for movement;
- how a rejected proposal obtains a replacement candidate without the Gate
  inventing an action;
- the registered fallback and failure semantics;
- an ablation capable of separating evidence-policy effects from model
  stochasticity.
