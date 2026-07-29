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
