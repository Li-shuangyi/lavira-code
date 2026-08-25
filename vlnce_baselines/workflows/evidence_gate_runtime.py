"""L2 construction of mutually exclusive evidence-gate runtime modes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from vlnce_baselines.evidence.selective_enforcement import (
    InstructionMismatchSelectiveDecisionGate,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from .terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)


@dataclass(frozen=True)
class EvidenceGateRuntime:
    mode: str
    gate_policy: object
    terminal_stop_workflow: Optional[
        TerminalStopEnforcementWorkflow
    ]


def build_evidence_gate_runtime(
    *,
    mode: str,
    terminal_continuity_enabled: bool,
    policy_id: str,
    policy_version: str,
    terminal_continuity_policy_id: str,
    terminal_continuity_policy_version: str,
    terminal_max_verifications: int,
    terminal_max_deferrals: int,
    conflict_assessor=None,
    terminal_benchmark_best_effort: bool = False,
) -> EvidenceGateRuntime:
    normalized_mode = str(mode).strip().lower()
    if terminal_continuity_enabled and normalized_mode != "shadow":
        raise ValueError(
            "terminal continuity requires EVIDENCE_GATE.MODE=shadow"
        )
    if normalized_mode == "observe_only":
        gate_policy = None
    elif normalized_mode == "shadow":
        gate_policy = InstructionMismatchShadowDecisionGate(
            policy_id=(
                terminal_continuity_policy_id
                if terminal_continuity_enabled
                else policy_id
            ),
            policy_version=(
                terminal_continuity_policy_version
                if terminal_continuity_enabled
                else policy_version
            ),
            conflict_assessor=conflict_assessor,
        )
    elif normalized_mode in {
        "selective_enforced",
        "terminal_enforced",
    }:
        gate_policy = InstructionMismatchSelectiveDecisionGate(
            shadow_policy=InstructionMismatchShadowDecisionGate(
                conflict_assessor=conflict_assessor,
            )
        )
    else:
        raise ValueError(
            "EVIDENCE_GATE.MODE must be observe_only, shadow, "
            "selective_enforced, or terminal_enforced"
        )
    terminal_workflow = None
    if normalized_mode == "terminal_enforced":
        terminal_workflow = TerminalStopEnforcementWorkflow(
            gate=TerminalSelectiveDecisionGate(),
            dispatcher=TerminalStopEnforcementDispatcher(),
            max_verifications=int(terminal_max_verifications),
            max_deferrals=int(terminal_max_deferrals),
            benchmark_best_effort=terminal_benchmark_best_effort,
        )
    return EvidenceGateRuntime(
        mode=normalized_mode,
        gate_policy=gate_policy,
        terminal_stop_workflow=terminal_workflow,
    )
