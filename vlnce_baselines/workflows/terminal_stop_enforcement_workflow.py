"""L2 bounded verification and deferral workflow for STOP candidates."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, Optional, Tuple

from vlnce_baselines.evidence.contracts import (
    ActionExecution,
    ActionProposal,
    DecisionGateResult,
    EvidenceItem,
    GateDecision,
    SupportStatus,
    TerminalVerificationRequest,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)


@dataclass(frozen=True)
class TerminalStopDirective:
    gate_result: DecisionGateResult
    execution: ActionExecution
    verification_request: Optional[TerminalVerificationRequest]
    regenerate_candidate: bool
    terminal_reason: Optional[str]
    deferral_count: int
    verification_count: int


class TerminalStopEnforcementWorkflow:
    """Enforce one verification and two unsupported STOP deferrals."""

    required_predicates = (
        "identified_in_image",
        "goal_region_reachable",
        "agent_in_goal_region",
        "supports_terminal_transition",
    )

    def __init__(
        self,
        *,
        gate: TerminalSelectiveDecisionGate,
        dispatcher: TerminalStopEnforcementDispatcher,
        max_verifications: int = 1,
        max_deferrals: int = 2,
    ) -> None:
        if max_verifications < 0 or max_deferrals <= 0:
            raise ValueError("terminal budgets must be nonnegative/positive")
        self.gate = gate
        self.dispatcher = dispatcher
        self.max_verifications = int(max_verifications)
        self.max_deferrals = int(max_deferrals)
        self._counts: Dict[str, Dict[str, int]] = {}
        self._directives: Dict[str, TerminalStopDirective] = {}
        self._proposal_episodes: Dict[str, str] = {}

    def reset_episode(self, episode_id: str) -> None:
        episode_id = str(episode_id)
        self._counts.pop(episode_id, None)
        for proposal_id, directive in tuple(self._directives.items()):
            if self._proposal_episodes.get(proposal_id) == episode_id:
                del self._directives[proposal_id]
                del self._proposal_episodes[proposal_id]

    def evaluate_stop(
        self,
        *,
        proposal: ActionProposal,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> TerminalStopDirective:
        cached = self._directives.get(proposal.proposal_id)
        if cached is not None:
            return cached
        episode_id = str(proposal.episode_id)
        counts = self._counts.setdefault(
            episode_id,
            {"deferrals": 0, "verifications": 0},
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=proposal,
            evidence_items=evidence_items,
        )
        verification = None
        regenerate = False
        terminal_reason = None
        if result.decision == GateDecision.GATHER_EVIDENCE:
            if counts["deferrals"] >= self.max_deferrals:
                result = replace(
                    result,
                    decision=GateDecision.TERMINATE,
                    support_status=SupportStatus.INSUFFICIENT,
                    reason_codes=(
                        "terminal_evidence_budget_exhausted",
                    ),
                )
                terminal_reason = "terminal_evidence_budget_exhausted"
            else:
                counts["deferrals"] += 1
                regenerate = True
                if counts["verifications"] < self.max_verifications:
                    counts["verifications"] += 1
                    verification = TerminalVerificationRequest(
                        request_id=(
                            f"terminal-verification:{episode_id}:"
                            f"{counts['verifications']}"
                        ),
                        proposal_id=proposal.proposal_id,
                        episode_id=episode_id,
                        step=int(proposal.step),
                        required_predicates=self.required_predicates,
                        reason_codes=result.reason_codes,
                    )
        execution = self.dispatcher.disposition(
            proposal=proposal,
            gate_result=result,
        )
        directive = TerminalStopDirective(
            gate_result=result,
            execution=execution,
            verification_request=verification,
            regenerate_candidate=regenerate,
            terminal_reason=terminal_reason,
            deferral_count=counts["deferrals"],
            verification_count=counts["verifications"],
        )
        self._directives[proposal.proposal_id] = directive
        self._proposal_episodes[proposal.proposal_id] = episode_id
        return directive

    @staticmethod
    def apply_terminal_result(
        metrics: Dict[str, Any],
        *,
        directive: TerminalStopDirective,
    ) -> Dict[str, Any]:
        """Project only an exhausted terminal-evidence budget as failure."""
        if (
            directive.terminal_reason
            != "terminal_evidence_budget_exhausted"
        ):
            return metrics
        metrics["success"] = 0.0
        metrics["spl"] = 0.0
        metrics["sdtw"] = 0.0
        metrics["terminal_reason"] = directive.terminal_reason
        metrics["terminal_stop_deferral_count"] = (
            directive.deferral_count
        )
        metrics["terminal_verification_count"] = (
            directive.verification_count
        )
        return metrics
