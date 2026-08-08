# LaViRA Evidence-Driven Architecture Freeze v1

Status: **stable — verified 2026-07-30**

## Frozen boundary

The stable architecture is:

```text
L3 runtime and artifact coordination
  -> L2 recovery, interaction, and terminal workflows
    -> L1 evidence producers, stores, selection policy, builder, and gates
      -> L0 versioned contracts
```

The freeze covers versioned evidence contracts, append-only evidence and
hypothesis state, ActionProposal construction, BeliefSnapshot references,
selection coverage, selective recovery/interaction authority, and bounded
terminal STOP authority. Ordinary NAVIGATE remains LaViRA-selected.

## Evidence-selection completion

Every high-level proposal uses
`all_canonical_episode_evidence_at_decision_time@1.0.0`. Required evidence is
the complete ordered set of canonical items already in the store for the same
episode with `item.step <= proposal.step`.

Before storage, an independent coverage oracle compares required and selected
IDs. Missing or unexpected references reject proposal construction. Every
runtime proposal emits `evidence_selection_audit`. The negative test uses an
adapter that deliberately drops a required ID and verifies fail-closed
behavior.

## Verification

- evidence-selection and dependency tests: 7/7;
- full regression: 233/233;
- `git diff --check`: passed;
- frozen EXP-008 behavioral baseline: passed;
- R3 selective-enforcement parity: passed with 24/24 LA/VA identity, zero
  synthetic movement, and zero model calls;
- accepted R4 repair-6 verifier: passed with 28/28 frozen prefix, conflicting
  STOP deferral, later supporting STOP execution, and canonical metrics.

Canonical commands:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python eval_scripts/verify_behavioral_baseline.py
.venv/bin/python eval_scripts/verify_selective_enforcement_parity.py \
  --run-dir artifacts/runs/reconstruction-r3-selective-enforcement-parity-01
.venv/bin/python \
  eval_scripts/verify_r4_positive_verification_loop_live_repair_6.py
git diff --check
```

## Preserved limitation

The legacy R2 recovery-boundary verifier still rejects its historical Run
because that Run's source snapshot predates the corrected behavioral-baseline
file. The historical artifact is not rewritten. Stable-v1 reproduction uses
the current frozen baseline plus the accepted R3 and R4 verifiers above.

## Claim boundary

This freeze establishes a stable architecture and bounded mechanism
correctness. It does not establish cross-episode navigation benefit,
robustness across mismatch types, or general effectiveness. Those claims
require the separately pre-registered 10-episode incorrect-landmark
evaluation.
