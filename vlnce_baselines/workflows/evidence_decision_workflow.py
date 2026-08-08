from vlnce_baselines.evidence.contracts import DecisionKind


class EvidenceDecisionWorkflow:
    """Own evidence construction and optional terminal authority at L2."""

    def __init__(self, *, builder, terminal_stop_workflow=None) -> None:
        self.builder = builder
        self.terminal_stop_workflow = terminal_stop_workflow
        self._terminal_stop_directives = {}

    def observe(self, **kwargs):
        kwargs["defer_terminal_authority"] = (
            self.terminal_stop_workflow is not None
        )
        decision, envelope = self.builder.observe(**kwargs)
        proposal = envelope.proposal
        if (
            self.terminal_stop_workflow is not None
            and proposal.decision_kind == DecisionKind.VISION_ACTION
            and proposal.action.upper() == "STOP"
        ):
            evidence_items = tuple(
                self.builder.evidence_store.get(evidence_id)
                for evidence_id in proposal.evidence_ids
            )
            directive = self.terminal_stop_workflow.evaluate_stop(
                proposal=proposal,
                evidence_items=evidence_items,
            )
            envelope = self.builder.apply_terminal_enforcement(
                proposal_id=proposal.proposal_id,
                gate_result=directive.gate_result,
                execution=directive.execution,
            )
            self._terminal_stop_directives[proposal.proposal_id] = directive
        return decision, envelope

    def terminal_stop_directive_for(self, proposal_id: str):
        return self._terminal_stop_directives.get(str(proposal_id))
