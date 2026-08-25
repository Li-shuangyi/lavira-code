"""L2 bounded verification and deferral workflow for STOP candidates."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from typing import Any, Dict, Optional, Tuple

from vlnce_baselines.evidence.contracts import (
    ActionExecution,
    ActionProposal,
    DecisionGateResult,
    EvidenceItem,
    GateDecision,
    SupportStatus,
    TerminalFinalDisposition,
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
    attempt_count: int = 0
    final_disposition: Optional[TerminalFinalDisposition] = None
    evidence_newness_basis: Tuple[str, ...] = ()
    supporting_evidence_ids: Tuple[str, ...] = ()
    corrective_action: Optional[str] = None


class TerminalStopEnforcementWorkflow:
    """Own the sticky, three-attempt STOP-v2 terminal protocol."""

    required_predicates = ("support_facts", "strong_contradictions")

    def __init__(
        self,
        *,
        gate: TerminalSelectiveDecisionGate,
        dispatcher: TerminalStopEnforcementDispatcher,
        max_verifications: int = 1,
        max_deferrals: int = 2,
        max_attempts: int = 3,
        benchmark_best_effort: bool = False,
    ) -> None:
        if max_verifications < 0 or max_deferrals <= 0:
            raise ValueError("terminal budgets must be nonnegative/positive")
        if max_attempts <= 0 or max_attempts > 3:
            raise ValueError("terminal attempt budget must be between 1 and 3")
        self.gate = gate
        self.dispatcher = dispatcher
        self.max_verifications = int(max_verifications)
        self.max_deferrals = int(max_deferrals)
        self.max_attempts = int(max_attempts)
        self.benchmark_best_effort = bool(benchmark_best_effort)
        self._counts: Dict[str, Dict[str, int]] = {}
        self._directives: Dict[str, TerminalStopDirective] = {}
        self._proposal_episodes: Dict[str, str] = {}
        self._evidence_signatures: Dict[str, set] = {}
        self._finalized_episodes: Dict[str, TerminalFinalDisposition] = {}

    def reset_episode(self, episode_id: str) -> None:
        episode_id = str(episode_id)
        self._counts.pop(episode_id, None)
        self._evidence_signatures.pop(episode_id, None)
        self._finalized_episodes.pop(episode_id, None)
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
        if episode_id in self._finalized_episodes:
            raise RuntimeError(
                "terminal episode already finalized as "
                f"{self._finalized_episodes[episode_id].value}"
            )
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
        final_disposition = None
        corrective_action = None
        terminal_predicates = (
            self.gate.support_predicates
            | self.gate.contradiction_predicates
            | set(self.gate.legacy_support_mapping)
            | {"proximity", "final_todo_pending", "terminal_completion_supported"}
        )
        relevant_evidence = tuple(
            item
            for item in evidence_items
            if item.evidence_id in proposal.evidence_ids
            and str(item.claim.get("predicate", "")) in terminal_predicates
        )
        evidence_signature = tuple(sorted(
            json.dumps(
                {
                    "claim": item.claim,
                    "relation": item.relation.value,
                    "observation": item.observation,
                    "source_image_sha256": item.provenance.get(
                        "source_image_sha256"
                    ),
                    "action_outcome_id": item.provenance.get(
                        "action_outcome_id"
                    ),
                },
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            )
            for item in relevant_evidence
        ))
        signatures = self._evidence_signatures.setdefault(episode_id, set())
        evidence_is_new = bool(evidence_signature) and evidence_signature not in signatures
        if evidence_is_new:
            signatures.add(evidence_signature)
        attempt_count = len(signatures)
        if result.decision == GateDecision.ALLOW:
            final_disposition = TerminalFinalDisposition.EVIDENCE_SUPPORTED
        elif result.decision == GateDecision.GATHER_EVIDENCE:
            if attempt_count >= self.max_attempts:
                contradicted = result.support_status == SupportStatus.CONFLICTING
                if self.benchmark_best_effort and not contradicted:
                    result = replace(
                        result,
                        decision=GateDecision.ALLOW,
                        reason_codes=("best_effort_residual_uncertainty",),
                    )
                    final_disposition = (
                        TerminalFinalDisposition
                        .BEST_EFFORT_RESIDUAL_UNCERTAINTY
                    )
                else:
                    terminal_reason = (
                        "terminal_verification_contradicted"
                        if contradicted
                        else "terminal_verification_safe_failure"
                    )
                    final_disposition = (
                        TerminalFinalDisposition.VERIFICATION_CONTRADICTED
                        if contradicted
                        else TerminalFinalDisposition.VERIFICATION_SAFE_FAILURE
                    )
                    result = replace(
                        result,
                        decision=GateDecision.TERMINATE,
                        support_status=(
                            SupportStatus.CONFLICTING
                            if contradicted
                            else SupportStatus.INSUFFICIENT
                        ),
                        reason_codes=(terminal_reason,),
                    )
            else:
                if evidence_is_new:
                    counts["deferrals"] += 1
                regenerate = True
                corrective_action = "directed_correction"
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
            attempt_count=attempt_count,
            final_disposition=final_disposition,
            evidence_newness_basis=evidence_signature,
            supporting_evidence_ids=result.supporting_evidence_ids,
            corrective_action=corrective_action,
        )
        self._directives[proposal.proposal_id] = directive
        self._proposal_episodes[proposal.proposal_id] = episode_id
        if final_disposition is not None:
            self._finalized_episodes[episode_id] = final_disposition
        return directive

    @staticmethod
    def apply_terminal_result(
        metrics: Dict[str, Any],
        *,
        directive: TerminalStopDirective,
    ) -> Dict[str, Any]:
        """Project only an exhausted terminal-evidence budget as failure."""
        if directive.terminal_reason not in {
            "terminal_evidence_budget_exhausted",
            "terminal_verification_contradicted",
            "terminal_verification_safe_failure",
        }:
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
