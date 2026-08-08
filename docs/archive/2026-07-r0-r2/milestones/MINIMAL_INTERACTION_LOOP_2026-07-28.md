---
principal_stated_goal: "你的探讨很有价值，你提出的方向应该作为我们最终要达成的重构的目标（记录下来），现在还是以完成最小闭环测试为目标，按你说的继续。"
phase: complete
progress: true
---

# Mis-VLN Minimal Interaction Loop

> Historical milestone record. Current project status and criteria live in
> [`../../../../../ISA.md`](../../../../../ISA.md).

## Goal

Record the evidence-driven action architecture as the long-term refactor target,
while completing and testing the smallest landmark-mismatch interaction loop.

## Claims

- [x] C1: Project consensus separates the long-term architecture target from
  the current minimal-loop milestone.
  - Falsifier: the consensus document omits either scope.
- [x] C2: A clarification remains provisional until execution validation.
  - Falsifier: an unvalidated answer is represented as confirmed.
- [x] C3: Failed validation rolls back the patch and deterministically selects
  `requery` only when another useful query is possible and budget remains;
  otherwise it selects `safe_terminate`.
  - Falsifier: a failed validation leaves no explicit next action, or re-query
  is selected after budget exhaustion.
- [x] C4: Existing detector, injection, replay, and dialogue behavior remains
  compatible with the updated state model.
  - Falsifier: the existing regression suite fails.

## Anti-claims

- Do not implement the full EvidenceLedger/BeliefState/DecisionGate refactor in
  this milestone.
- Do not alter unrelated user changes or third-party sources.

## Test Strategy

- Read back the consensus and implementation.
- Run focused interaction/dialogue tests, then the existing injection/replay
  regression suite.
- Run `git diff --check`.

## Decisions

- The episode boundary cannot meaningfully launch a new navigation attempt, so
  failed end-of-episode validation selects `safe_terminate`. The reusable
  dialogue state still supports `requery` before a terminal boundary.

## Evidence

- C1: `PROJECT_CONSENSUS.md` C-005 records both scopes.
- C2/C3: 41 tests pass, including confirm, rollback, re-query, budget
  exhaustion, and safe-terminate branches.
- C2/C3: episode 312 run `debug-ep312-0728-161949` produced a structured
  provisional patch, failed execution validation, changed it to `rolled_back`,
  and selected `safe_terminate`.
- C4: full test discovery passes 41/41; Python compilation and
  `git diff --check` pass.

## Learned

- Prefix replay is deterministic only before recovery. The post-recovery live
  model decision changed between runs: the earlier treatment succeeded, while
  `debug-ep312-0728-161949` failed. The interaction lifecycle is now verified;
  navigation benefit requires repeated trials or deterministic post-Ask replay
  and must not be inferred from a single treatment.
