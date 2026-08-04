"""L1 execution-disposition mapping for authoritative STOP results."""

from __future__ import annotations

from .contracts import (
    ActionExecution,
    ActionProposal,
    DecisionGateResult,
    DecisionKind,
    ExecutedAction,
    ExecutionDisposition,
    GateDecision,
    GateMode,
)


class TerminalStopEnforcementDispatcher:
    """Map an authoritative STOP result to an execution disposition."""

    executor = "lavira_terminal_stop_boundary"

    def disposition(
        self,
        *,
        proposal: ActionProposal,
        gate_result: DecisionGateResult,
    ) -> ActionExecution:
        if (
            proposal.decision_kind != DecisionKind.VISION_ACTION
            or proposal.action.upper() != "STOP"
        ):
            raise ValueError("terminal dispatcher requires a vision STOP")
        if gate_result.proposal_id != proposal.proposal_id:
            raise ValueError("GateResult references another STOP candidate")
        if gate_result.mode != GateMode.ENFORCED:
            raise ValueError("terminal dispatcher requires enforced mode")
        if not gate_result.recommendation_applied:
            return ActionExecution(
                proposal_id=proposal.proposal_id,
                disposition=ExecutionDisposition.NOT_EVALUATED,
                reason_codes=gate_result.reason_codes,
            )
        if gate_result.decision == GateDecision.ALLOW:
            return ActionExecution(
                proposal_id=proposal.proposal_id,
                disposition=ExecutionDisposition.EXECUTED,
                executed_action=ExecutedAction(
                    proposal_id=proposal.proposal_id,
                    action=proposal.action,
                    parameters=proposal.parameters,
                    executor=self.executor,
                ),
                reason_codes=gate_result.reason_codes,
            )
        disposition = (
            ExecutionDisposition.DEFERRED
            if gate_result.decision == GateDecision.GATHER_EVIDENCE
            else ExecutionDisposition.REJECTED
        )
        return ActionExecution(
            proposal_id=proposal.proposal_id,
            disposition=disposition,
            reason_codes=gate_result.reason_codes,
        )
