"""L1 containment for policy evaluation at enforced boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from typing import Callable, Tuple

from .contracts import (
    ActionExecution,
    ActionProposal,
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    EvidenceItem,
    ExecutedAction,
    ExecutionDisposition,
    GateDecision,
    GateMode,
    HypothesisState,
    SupportStatus,
)
from .shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)


@dataclass(frozen=True)
class EnforcementPolicyError:
    proposal_id: str
    error_code: str
    error_type: str
    stage: str = "policy_evaluation"


@dataclass(frozen=True)
class EnforcementEvaluation:
    gate_result: DecisionGateResult
    execution: ActionExecution | None
    run_rejected: bool
    policy_error: EnforcementPolicyError | None = None


class SelectiveEnforcementEvaluator:
    """Evaluate a Gate policy without performing runtime side effects."""

    ERROR_CODE = "enforcement_policy_error"

    def evaluate(
        self,
        *,
        proposal: ActionProposal,
        policy: Callable[[ActionProposal], DecisionGateResult],
        bounded_observation_available: bool,
    ) -> EnforcementEvaluation:
        try:
            self._validate_boundary(proposal)
            result = policy(proposal)
            self._validate_result(proposal=proposal, result=result)
        except Exception as error:
            return self._contained_error(
                proposal=proposal,
                error=error,
                bounded_observation_available=(
                    bounded_observation_available
                ),
            )

        return EnforcementEvaluation(
            gate_result=result,
            execution=None,
            run_rejected=False,
        )

    @staticmethod
    def _validate_boundary(proposal: ActionProposal) -> None:
        if proposal.decision_kind not in {
            DecisionKind.RECOVERY_ACTION,
            DecisionKind.INTERACTION_ACTION,
        }:
            raise ValueError(
                "selective enforcement cannot evaluate an LA/VA proposal"
            )

    @staticmethod
    def _validate_result(
        *,
        proposal: ActionProposal,
        result: DecisionGateResult,
    ) -> None:
        if result.proposal_id != proposal.proposal_id:
            raise ValueError("policy result references another proposal")
        if result.mode != GateMode.ENFORCED:
            raise ValueError("enforced boundary returned a non-enforced mode")
        if not result.recommendation_applied:
            raise ValueError(
                "successful enforced evaluation must record Gate authority"
            )

    def _contained_error(
        self,
        *,
        proposal: ActionProposal,
        error: Exception,
        bounded_observation_available: bool,
    ) -> EnforcementEvaluation:
        decision = (
            GateDecision.GATHER_EVIDENCE
            if bounded_observation_available
            else GateDecision.TERMINATE
        )
        fallback_code = (
            "bounded_gather_after_policy_error"
            if bounded_observation_available
            else "safe_terminate_after_policy_error"
        )
        gate_result = DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.ENFORCED,
            decision=decision,
            support_status=SupportStatus.UNKNOWN,
            reason_codes=(self.ERROR_CODE, fallback_code),
            missing_evidence=(),
            conflicting_evidence_ids=(),
            policy_id="selective_enforcement_error_containment",
            policy_version="2.0.0",
            recommendation_applied=False,
        )
        return EnforcementEvaluation(
            gate_result=gate_result,
            execution=ActionExecution(
                proposal_id=proposal.proposal_id,
                disposition=ExecutionDisposition.NOT_EVALUATED,
                reason_codes=(self.ERROR_CODE, fallback_code),
            ),
            run_rejected=True,
            policy_error=EnforcementPolicyError(
                proposal_id=proposal.proposal_id,
                error_code=self.ERROR_CODE,
                error_type=type(error).__name__,
            ),
        )


class InstructionMismatchSelectiveDecisionGate:
    """Use one evidence policy with authority only at registered boundaries."""

    def __init__(
        self,
        *,
        shadow_policy: InstructionMismatchShadowDecisionGate = None,
        policy_id: str = "instruction_mismatch_selective_gate",
        policy_version: str = "2.0.0",
    ) -> None:
        self.shadow_policy = (
            shadow_policy or InstructionMismatchShadowDecisionGate()
        )
        self.policy_id = str(policy_id)
        self.policy_version = str(policy_version)

    def evaluate(
        self,
        *,
        proposal: ActionProposal,
        belief: BeliefSnapshot,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> DecisionGateResult:
        result = self.shadow_policy.evaluate(
            proposal=proposal,
            belief=belief,
            evidence_items=evidence_items,
            hypotheses=hypotheses,
        )
        if proposal.decision_kind not in {
            DecisionKind.RECOVERY_ACTION,
            DecisionKind.INTERACTION_ACTION,
        }:
            return result
        return replace(
            result,
            mode=GateMode.ENFORCED,
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            recommendation_applied=True,
        )

    def fail_open(
        self,
        proposal: ActionProposal,
        error: Exception,
    ) -> DecisionGateResult:
        if proposal.decision_kind not in {
            DecisionKind.RECOVERY_ACTION,
            DecisionKind.INTERACTION_ACTION,
        }:
            return self.shadow_policy.fail_open(proposal, error)
        return DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.ENFORCED,
            decision=GateDecision.GATHER_EVIDENCE,
            support_status=SupportStatus.UNKNOWN,
            reason_codes=(
                "enforcement_policy_error",
                f"policy_exception:{type(error).__name__}",
            ),
            missing_evidence=(),
            conflicting_evidence_ids=(),
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            recommendation_applied=False,
        )


class SelectiveEnforcementDispatcher:
    """Convert an authoritative GateResult into a side-effect disposition."""

    EXECUTOR = "lavira_selective_boundary"

    def disposition(
        self,
        *,
        proposal: ActionProposal,
        gate_result: DecisionGateResult,
    ) -> ActionExecution:
        if gate_result.proposal_id != proposal.proposal_id:
            raise ValueError("GateResult references another candidate")
        if gate_result.mode != GateMode.ENFORCED:
            raise ValueError(
                "dispatcher requires an enforced GateResult"
            )
        if not gate_result.recommendation_applied:
            return ActionExecution(
                proposal_id=proposal.proposal_id,
                disposition=ExecutionDisposition.NOT_EVALUATED,
                reason_codes=gate_result.reason_codes,
            )
        if not self._recommendation_selects_candidate(
            proposal=proposal,
            decision=gate_result.decision,
        ):
            return ActionExecution(
                proposal_id=proposal.proposal_id,
                disposition=ExecutionDisposition.REJECTED,
                reason_codes=gate_result.reason_codes,
            )
        return ActionExecution(
            proposal_id=proposal.proposal_id,
            disposition=ExecutionDisposition.EXECUTED,
            executed_action=ExecutedAction(
                proposal_id=proposal.proposal_id,
                action=proposal.action,
                parameters=proposal.parameters,
                executor=self.EXECUTOR,
            ),
            reason_codes=gate_result.reason_codes,
        )

    @staticmethod
    def _recommendation_selects_candidate(
        *,
        proposal: ActionProposal,
        decision: GateDecision,
    ) -> bool:
        action = proposal.action.upper()
        if (
            proposal.decision_kind == DecisionKind.RECOVERY_ACTION
            and action == "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
        ):
            return decision == GateDecision.SUSPICIOUS
        if proposal.decision_kind == DecisionKind.INTERACTION_ACTION:
            if action == "REQUEST_HUMAN_CLARIFICATION":
                return decision == GateDecision.ASK
            if action == "SKIP_HUMAN_CLARIFICATION":
                return decision == GateDecision.ALLOW
        return False
