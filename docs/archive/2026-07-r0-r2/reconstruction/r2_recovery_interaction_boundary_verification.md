# R2 Recovery / Interaction Boundary Verification

Status: **verified experimental evidence — joint review completed**

Date: 2026-07-29

This is a derived verification report. The precommitted protocol and raw Run
remain immutable, and this report does not update the project ISA or declare
schema 1.2 stable.

## Registered Run

- Run: `reconstruction-r2-recovery-boundary-03`
- Experiment / protocol: `RECONSTRUCTION-R2`
- Trial: `5`
- Episode: `312`
- Source Run: `exp008-effective-loop-demo-02`
- Replay mode: `full`
- Gate mode: `shadow`
- Dialogue provider: `scripted`
- Base commit: `de882477daa3fbe15f1c9cae89c99bfc848087ff`
- Captured source-state SHA256:
  `0736236a6dcf1e66949a4aeb4b05637102bb84111ca01d8c8c685a1227e5d469`
- Protocol SHA256:
  `d595b56377ab142ec9796b3615fa7bf2605b8ef0ebf31696ac9940f418943967`
- Corrected frozen baseline SHA256:
  `f91f41dfd389c69e79cc1bfca552c04a3fb485791caebe5334a322e8162c8a4e`

Artifact identity at verification time:

- `manifest.json`:
  `fec38fd1012ee402dc96a47147b338efcbffb5af7b2025cf20961ec7ca74bc23`
- `traces/episode_trace.jsonl`:
  `e8cc7badc91af0de1f75d3d30ae65bf670158f7f5d192867f915d5cb12bb9117`
- episode metrics:
  `bef46f3fd1b4921a516f27178502fb66b72e5d0db7faf53dce35d47a4706e20f`
- merged model usage:
  `322490410eff98f01a72df0d46c81578ea5dbc0893ce66955facbb7a175bbacf`

## Pre-registered acceptance result

The independent artifact verifier accepted the Run:

| Check | Observed |
|---|---|
| Trace records | 997 |
| `language_action` proposals | 12 |
| `vision_action` proposals | 12 |
| `recovery_action` proposals | 1 |
| `interaction_action` proposals | 1 |
| Envelope schema 1.1.0 | 24 |
| Envelope schema 1.2.0 | 2 |
| Gate `allow` | 12 |
| Gate `gather_evidence` | 12 |
| Gate `suspicious` | 1 |
| Gate `ask` | 1 |
| Recommendation matches actual | 14 true / 12 false |
| Recommendation applied | 0 |
| Outcomes | 23 inconclusive / 3 matched |
| Recovery typed outcome | matched |
| Interaction typed outcome | matched |
| Frozen behavioral baseline | verified |
| LA / VA model usage | 0 calls / 0 tokens |

All 26 proposal, belief, GateResult, outcome, and finalized Envelope IDs were
unique and resolved. The verifier also checked exact per-proposal
recommendation semantics, causal order, evidence provenance, aggregate quorum
recalculation, injection identity, source provenance, and the registered
protocol.

## Behavioral preservation

The frozen 24 LA/VA decision signature and every terminal metric matched the
corrected EXP-008 baseline exactly:

- steps taken: `351.0`
- distance to goal: `2.6603522300720215`
- success: `1.0`
- oracle success: `1.0`
- path length: `20.46572494506836`
- SPL: `0.32794402556436975`
- nDTW: `0.2946098049576996`
- SDTW: `0.2946098049576996`

The two additional proposals represent recovery and interaction boundaries;
they do not replace or alter the 24 replayed navigation decisions. Every
Shadow recommendation remained unapplied.

## Recovery / interaction causal chain

At the step-157 boundary, the trace records:

1. current atomic landmark evidence;
2. a confirmed aggregate whose provenance reproduces the registered
   multi-source, multi-location quorum;
3. an opened `instruction_mismatch` hypothesis;
4. a recovery proposal with Shadow `suspicious`;
5. legacy recovery activation and a bounded matched recovery outcome;
6. side-effect-free preparation of the exact clarification question;
7. an interaction proposal with Shadow `ask`;
8. request, scripted answer, and provisional human EvidenceItem;
9. a completed RecoveryAttempt linked to the interaction proposal;
10. a bounded matched interaction outcome containing the produced human
    evidence.

The interaction proposal contains no future human evidence. That evidence is
introduced only after the provider answer and is referenced by the outcome
and RecoveryAttempt.

The later STOP requery path also follows prepare → proposal → request →
provider → evidence. Its decision-time Shadow recommendation disagrees with
the legacy action, but the recommendation remains unapplied; the frozen STOP
and episode-end outcome therefore remain unchanged.

## Verification ladder

- V1 static: JSON/compile checks and `git diff --check` passed.
- V2 deterministic tests: `120/120` tests passed.
- V3 registered replay: Run-03 exited successfully and the artifact verifier
  passed all pre-registered acceptance checks.
- The corrected EXP-008 behavioral baseline verifier passed independently.
- A separate read-only artifact audit found no blocker: 22 unique
  EvidenceItems and all 237 evidence references resolved without missing or
  future references, and every typed chain preserved
  `observed < shadow < decision < outcome < finalized`.
- Source provenance captured the dirty tracked patch and governed untracked
  source snapshots. The out-of-scope user-owned `third_party/` entry remained
  unsnapshotted and untouched.

The accepted command was:

```text
.venv/bin/python eval_scripts/verify_recovery_boundary.py \
  --project-root . \
  --run-dir artifacts/runs/reconstruction-r2-recovery-boundary-03
```

## Hypothesis result

- H1 is supported for this registered deterministic trace: the additive
  boundary is represented and the frozen behavior is preserved.
- H2 was not observed in this trace: no decision or metric perturbation
  occurred.
- H3 is constrained by negative unit cases and the artifact verifier, but one
  episode does not establish robustness over other episodes or failure modes.

## Non-blocking artifact notes

- `effective_config.yaml` retains the base dataset entry
  `EPISODES_ALLOWED: [701]`. The actual diagnostic episode is unambiguously
  fixed to 312 by the CLI invocation, manifest, console record, and trace.
  Consumers should treat the manifest Run identity as authoritative here.
- Manifest schema 2 does not itself store hashes of the candidate trace and
  metric files. Their verification-time hashes are therefore recorded in this
  derived report. A later reviewed artifact-layout revision may make those
  hashes canonical; the immutable Run is not retroactively modified.

## Permissible claim

Verified for registered episode 312: the schema-1.2 prototype represented the
recovery and interaction boundaries while preserving the frozen EXP-008
full-replay decisions and complete terminal metrics, with every Shadow
recommendation unapplied.

This N=1 deterministic replay supports representation and behavior
preservation for this trace only. It does not establish Data Contract
stability or mixed-version compatibility, diagnosis or answer correctness,
navigation benefit, robustness, or general effectiveness.

## Joint review result

The review retained schema 1.2 as experimental and confirmed exact
`hypothesis_id + through_transition_id` history, same-hypothesis reopen,
focused L1 builder plus L2 `RecoveryInteractionWorkflow`, authoritative
hard-reject versus observability skip-with-audit, producer assertions, and the
ISC-14 split. The corresponding implementation evidence is recorded in
`r2_contract_hardening_verification.md`.
