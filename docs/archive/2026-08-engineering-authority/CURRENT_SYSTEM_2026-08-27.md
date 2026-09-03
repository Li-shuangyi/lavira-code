# Mis-VLN current system

Status: **active implementation index — 2026-08-27**

Project direction and claims are authoritative in [`../../ISA.md`](../../ISA.md).
Field-level architecture lives under [`reconstruction/`](reconstruction/README.md).

## Active research slice

Mis-VLN currently evaluates controlled `incorrect_landmark` injection on top
of LaViRA. Normal, injected, and injected-plus-mechanism conditions start
independently. Habitat Success remains original-goal success.

The current population result is EXP-092: 90/90 canonical Runs, 30/30 paired
units, Normal 12/30 Success, Injected 3/30, and Mechanism 12/30. This supports
only a directional signal on the frozen cohort, not repeatability, statistical
significance, other mismatch types, or population-wide effectiveness.

EXP-095 then completed three fixed-sequence mechanism Runs for the repaired
immediate-Ask conflict branch. ep531 delivered the registered ordinary-mismatch
recovery lifecycle, while ep1092 and ep447 were operationally complete but did
not deliver the required conflict lifecycle. Its scientific verdict is
therefore `gate_failed`. EXP-096 verified that this complete negative verdict
exits successfully and closes Harness operationally complete; it does not
strengthen the scientific claim.

EXP-127 established the typed visual-indeterminacy boundary: `parse_failure`,
`not_testable`, and `ambiguous` remain evidence-neutral, parsing gets exactly
one same-frame structural repair, new viewpoints are requested, and the third
consecutive indeterminate result emits one `visual_source_unavailable` edge.
EXP-128 then passed its three-sequence live Level-1 gate under unchanged 3/2/2.
All three Runs produced determinate visual results; ep643 and ep1148 reached
quorum and passed the complete Ask→canonical replacement→STOP-v2 lifecycle,
while ep454 remained one-source-only and correctly did not Ask. This is a
conditional-delivery result, not a trigger-quality or population claim.

EXP-144 passed the exact same frozen three-sequence cohort with navigation
decisions separated from atomic landmark evidence. Every sequence produced
authorized determinate atomic observations; the observed position counts were
2/1/2 and local next-best-view requests were 1/0/1. Coupled LA/VA visibility
remained audit-only, route versions stayed unchanged, and exhausted coverage
closed immediately on ep454 and ep1148. ep643 reused its existing panorama and
observed the landmark without an extra position. Success was 2/3. This proves
the registered Level-1 mechanism on these three sequences only, not population
effectiveness, trigger quality, generalization, or production readiness.

EXP-148 then passed the same frozen cohort with deterministic
Evidence→Belief→Gate authorization. ep454 and ep1148 each formed one current
version-bound supported mismatch belief, produced one derived aggregate, Asked
exactly once, and completed confirmed replacement through evidence-supported
STOP-v2. ep643's positive atomic observation contradicted the mismatch belief,
so it produced no Ask. All three Runs passed binding, bounded-coverage,
transaction, deduplication, and authority gates. Success was 2/3 and Oracle
Success 3/3; the ep643 navigation failure is descriptive evidence that correct
Ask authorization does not itself guarantee navigation success. This is a
three-sequence lifecycle result, not a population trigger-quality or relative
navigation-benefit claim.

The completion audit then required every categorical assessment to identify
its own atomic provenance rather than inheriting generic visual negatives.
EXP-149 verified the resulting route-expectation, grounded-frontier,
coverage-closure, represented-uncertainty, and visual-observation facts on all
three sequences. Every non-inconclusive belief carried exact supporting or
conflicting IDs; both mismatch aggregates referenced context and visual facts;
the registered Ask/no-Ask labels and complete downstream lifecycles held.
Its aggregate is nevertheless `limited_existence`: Success was only 1/3
despite Oracle Success 3/3, below the frozen 2/3 navigation threshold. Thus the
belief-mediated mechanism and provenance contract are Level-1 verified, while
stable navigation effectiveness remains unresolved.

EXP-154 is the current Level-1 admission result. It completed 3/3 frozen Runs
under systemd with every operational, provenance, conditional-Ask, Canonical,
terminal-conflict, geometry, and authority gate true. ep454 and ep1148 each
formed a ready belief, Asked once, completed the confirmed replacement and
evidence-supported STOP lifecycle, and succeeded; ep643 directly observed the
landmark, contradicted mismatch, produced zero Ask, and later failed only in
baseline navigation. Aggregate Success was 2/3 and Oracle Success 3/3.
EXP-155 then passed 6/6 deterministic trigger-isolation tests for `no_ask`,
`first_negative`, and `belief_gate`, with bounded atomic evidence acquisition
held common and downstream drift rejected. The system is therefore ready to
pre-register the frozen unseen population comparison; population trigger
quality and relative effectiveness are not yet results.

## Runtime architecture

```text
instruction + controlled injection
  → LA/VA observations and proposals
  → route-frontier-gated atomic landmark judgment
  → existing panorama, then at most one local next-best view
  → canonical coverage disposition: sufficient or unavailable
  → append-only atomic evidence
  → deterministic current-bound landmark belief assessment
  → Decision Gate validates belief freshness, query utility, source and budget
  → supported action-relevant mismatch with no bounded discriminator: Ask
  → positive observation or incomplete verification: do not Ask
  → confirmed instruction patch
  → versioned objective and route replacement
  → authorized command/outcome transaction
  → terminal snapshot and STOP decision
```

The unified recovery execution architecture owns canonical objective, TODO,
grounding, route, command, outcome/progress, and STOP state. L3 adapts external
observations/actions but does not independently advance recovery state.
Every TODO transition must preserve a contiguous completed route prefix across
install, proposal, commit, grounding, and terminal authority. Callers cannot
disable this invariant. A decision may infer prior completion only by proposing
each prerequisite in order with an explicit result; the entire proposal remains
provisional until bound semantic evidence grounds it.

The same route identity and grounded-progress monotonicity rules apply to both
`install_todos` and `commit_todos`. Replay and other callers cannot select a
weaker transition path, roll completed work back to pending, or replace route
content. Normalized unchanged updates are no-ops and retain existing evidence.

## Evidence semantics

- `landmark_mismatch_opportunity` means the injected landmark first became
  testable; it does not mean mismatch was detected.
- Negative, positive, and unknown observations remain explicit and auditable.
- Visual unknowns are typed as parse failure, untestable view, or ambiguity;
  they never count as negative evidence. Only explicit `observed` and
  `not_observed` results enter landmark quorum.
- Atomic landmark judgment consumes one authorized landmark and one current
  view. It emits only observed/not-observed or a typed unknown and has no
  navigation target, route, TODO, Ask, or STOP authority.
- Coverage is keyed by objective, landmark, position bucket, heading sector,
  and spatial revision. It reuses the current panorama before permitting one
  nearby local view inside the Language Action search region. Exhaustion marks
  the visual source unavailable and ends that final-landmark attempt without
  recursively extending search.
- The landmark assessor derives only the registered categorical beliefs:
  route landmark expected, observation frontier grounded, bounded visual
  verification complete, expected landmark mismatch, action-relevant
  ambiguity, and autonomous discriminator available. Every snapshot is bound
  to objective, route and spatial revision and retains exact supporting or
  conflicting EvidenceItem IDs.
- Route expectation, grounded observation frontier, bounded coverage closure,
  and represented action uncertainty are separate atomic context EvidenceItems;
  L3 booleans are not assessor authority. A mismatch aggregate must reference
  these context facts as well as the qualifying negative visual observations.
- The historical 3/2/2 detector remains available as a frozen baseline and
  local coverage heuristic. Raw source count and any individual modality no
  longer directly authorize Ask; source remains provenance for correlation
  audit, conflict analysis and ablation.
- Ask is authorized only from a current supported route-critical mismatch,
  completed bounded verification, represented action-relevant uncertainty,
  exhausted bounded autonomous discrimination, Necessary/Answerable/Grounded/
  Useful query predicates, available information source, remaining budget and
  deduplication checks.
- Three consecutive visual indeterminate results emit one source-unavailable
  edge and request a materially different view. Source unavailability does not
  silently waive the configured source-diversity requirement.
- Positive and negative quorums may coexist as `conflicting` evidence.
- Recovery activation, Ask, answer consumption, objective replacement, and
  route invalidation are separate lifecycle events.
- Human/scripted answers create structured confirmed patches; they do not
  overwrite the original instruction.

## Authority and execution

- Ordinary navigation remains under the registered LaViRA/runtime boundary.
- Recovery mutations require typed evidence, hypothesis, and authority.
- Objective replacement invalidates stale route state and binds later commands
  to the new objective/version.
- Command preparation, dispatch, outcome, progress, and terminal snapshots are
  transaction-bound and auditable.
- Simulator oracle metrics are evaluation evidence, never production Gate
  inputs.

## Current known issues

1. ep1092 and ep447 in EXP-092 reached simultaneous positive/negative quorum;
   conflict remained unresolved and recovery did not activate in that frozen
   snapshot. Current code emits one `newly_conflicting` transition, enters the
   existing Ask transaction immediately, and rejects conflict-bound STOP before
   answer consumption. EXP-095 did not realize the required conflict lifecycle
   on either fixed sequence, so live treatment delivery remains unverified.
2. EXP-092 raw Runs contain valid `path_length`, while its historical summary
   reports zero because the old aggregator omitted the field. Current code
   preserves the metric and represents missing values as unavailable; the
   immutable EXP-092 artifact is not rewritten.
3. EXP-154 closes the conditional Level-1 admission gate, and EXP-155 closes
   deterministic three-policy isolation. ISC-34 remains open only for the
   frozen unseen population: precision/recall/false-Ask, navigation benefit
   over no-Ask, and question efficiency versus first-negative.
4. The population may reuse the outcome-blind EXP-088 30-episode cohort, but
   it must not reuse EXP-092's normal/injected/immediate-Ask treatment meaning.
   All three new conditions use the same incorrect instruction and bounded
   evidence acquisition; only Ask authorization differs.

See [EXP-092 validation follow-ups](reconstruction/exp092_validation_followups.md)
for the repair history, EXP-093–096 outcomes, and remaining Level-1 gate.

## Operation and evidence

- Run and monitor: [LAVIRA_RUNBOOK.md](LAVIRA_RUNBOOK.md)
- Artifact contract: [ARTIFACT_LAYOUT.md](ARTIFACT_LAYOUT.md)
- Active reconstruction: [reconstruction/README.md](reconstruction/README.md)
- Experiment registry: [`../../experiments/registry.md`](../../experiments/registry.md)
- Historical R1–R4 evidence:
  [archive collection](archive/2026-07-reconstruction-r1-r4/README.md)
