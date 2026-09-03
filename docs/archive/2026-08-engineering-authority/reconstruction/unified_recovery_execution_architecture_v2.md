# Unified Recovery Execution Architecture v2

Status: **implemented after counterexample re-audit — deterministic code gates passed 2026-08-04; new-identity Level-1 experiment pending**

## Scope

Stable-v1 remains the verified Evidence/Authority Subarchitecture. V2 adds the
previously missing execution control plane from confirmed objective replacement
through grounding, navigation commands, outcomes, progress, and STOP. Historical
protocols and artifacts are not rewritten.

## Layer ownership

```text
L3 Habitat / VLM / trace adapters
  lavira_main.py
        ↓
L2 execution workflows
  RecoveryExecutionWorkflow
  EvidenceDecisionWorkflow
  ActionTransactionWorkflow
        ↓
L1 state and spatial building blocks
  CanonicalTaskStateStore
  SpatialSemanticsKernel
  EvidenceEnvelopeBuilder and evidence stores
        ↓
L0 immutable contracts
  FrozenMapping, ExecutableObjective, NavigationCommand, ActionOutcome,
  RecoveryPhase, TerminalSnapshot, BlockedNavigationTarget
```

`RecoveryExecutionWorkflow` is the only recovery state/action surface composed
by L3; its internal action transaction and state store remain below that
boundary. `EvidenceEnvelopeBuilder` no longer owns or calls a terminal workflow. L2 owns
terminal authority and supplies only L0 gate/execution results back to the
builder. Habitat action dispatch has exactly one L3 entry point.

## Canonical state

`CanonicalTaskStateStore` is the runtime authority for:

- instruction, committed TODO ledger and separate pending TODO proposal;
- executable objective, entity/instance identity, goal-region label and
  footprint;
- objective, route and state versions;
- current navigation target;
- recovery phase, aggregate evidence, hypothesis, authority, answer provenance
  and retry evidence watermark;
- terminal request, region, evidence references, proposal and immutable snapshot;
- obstacle/spatial revision and version-bound blocked navigation targets;
- pending command, dispatch status, last outcome and grounded progress status.

Compatibility fields in `LaViRA` and `VLMReasoningAgent` are read/write views
over the store; they are not independent authorities.

## Transactions

### Objective replacement

```text
validate both labels and instruction/TODO matches
→ construct replacement instruction and TODO ledger off-state
→ create unresolved executable objective
→ increment objective/route/state versions
→ clear old progress/proposal/outcome/grounding/navigation/terminal identity
→ commit once
```

Any failed validation leaves the original frozen state unchanged. Later
grounding must bind the current objective and route versions and supplies a
typed entity ID, instance ID, footprint, coordinate frame, and evidence IDs.

### Environment command

```text
validate without mutation
→ prepare command with objective_id/state_version/route_version/expected_outcome
→ authorize exact pending command
→ dispatch through the sole Habitat boundary
→ normalize environment output inside the same L2 transaction
→ record exactly one success/failure outcome and release pending state
```

A second command is rejected until the first outcome is recorded. Rejected,
unauthorized, stale, duplicated, dispatch-failed and normalization-failed paths
cannot silently execute another action. Prepare, authorize and outcome are all
observable versioned events, and `ActionOutcome` retains the command's
objective, route, expected-outcome and terminal-snapshot binding.

### TODO progress

LLM TODO updates enter a pending proposal and never mutate the trusted ledger.
Ordinary movement can update route progress but cannot ground a semantic TODO.
Trusted TODO progress advances only through exact proposal-bound semantic
evidence or through an accepted terminal proposal carrying evidence and applied
authority. Grounded completion is monotonic against stale pending claims.

### STOP

Before STOP is queued, L2 installs a recursively immutable `TerminalSnapshot`
containing proposal ID, evidence IDs, authority ID, objective/route/state
identity, goal-region label, bbox and digest. The command copies the proposal ID
and digest. Any objective, route, target, TODO, grounding, or terminal mutation
while it is pending fails closed. Only the exact frozen command can be
dispatched; a matched terminal outcome completes recovery.

## Recovery lifecycle

```text
inactive → detected → evidence_pending → hypothesis_active → authorized
→ answer_received → grounding → acting → terminal_candidate → completed
```

Failures move to `evidence_pending` or `failed`. L2 owns activation and answer
success/failure reduction. A retry requires a strictly larger canonical
evidence count and may re-enter from `failed`, preventing both the old one-shot
`newly_detected` dead end and same-evidence retry loops. L3 never reads or
advances the recovery phase.

## Spatial semantics

`SpatialSemanticsKernel` owns metric-pose to map-cell conversion, agent-radius
conversion, cell-area distance, runtime arrival and sensor-motion classification. Invalid,
non-finite, negative, or out-of-map poses return no spatial claim. Terminal
geometry, visual target projection, agent pose, arrival and action outcomes consume the
same rules. Ordinary and terminal targets share a canonical blocked-target
ledger keyed by obstacle signature/spatial revision; a blocked cell cannot be
selected again until an explicit revision change. Habitat goal/oracle data is not consumed by runtime decisions. The
historical EXP-050 protocol and artifacts remain intact, but its former online
oracle diagnostic entry point is intentionally unavailable to successor Runs.

## Verification boundary

The architecture kernel is code-complete only when deterministic tests prove:

- atomic replacement and rollback;
- route-bound grounding and navigation targets;
- one action dispatch owner and one finally-closed outcome per command;
- rejected dispatch has zero environment calls and zero mutation;
- retry from `FAILED` requires new evidence;
- STOP proposal/evidence/authority snapshot cannot drift;
- projector, body overlap, reachability, arrival and blocked exclusion share
  one spatial owner;
- no episode-specific repair exists in runtime code;
- the full regression suite remains green.

The final counterexample/state/spatial/fake-runtime set passed 90/90; the full
suite passed 424/424 with five expected historical-artifact skips. Compilation
and `git diff --check` passed. This establishes deterministic code-gate
correctness, not navigation effectiveness. A new successor experiment identity
must run the registered Level-1 feasibility制度 before any effectiveness or
production claim.
