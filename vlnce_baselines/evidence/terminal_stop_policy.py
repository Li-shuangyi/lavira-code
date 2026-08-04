"""L1 STOP-only selective Gate policy and disposition mapping."""

from __future__ import annotations

from typing import Optional, Tuple

from .contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceRelation,
    EvidenceStatus,
    GateDecision,
    GateMode,
    HypothesisState,
    SupportStatus,
)
from .shadow_decision_gate import InstructionMismatchShadowDecisionGate
from .terminal_evidence_aggregator import TerminalEvidenceAggregator


class TerminalSelectiveDecisionGate:
    """Apply authority only to vision STOP with typed terminal evidence."""

    policy_id = "terminal_stop_selective_gate"
    policy_version = "3.0.0-alpha.1"

    def __init__(
        self,
        shadow_policy: InstructionMismatchShadowDecisionGate = None,
        aggregator: TerminalEvidenceAggregator = None,
    ) -> None:
        self.shadow_policy = (
            shadow_policy or InstructionMismatchShadowDecisionGate()
        )
        self.aggregator = aggregator or TerminalEvidenceAggregator()

    @staticmethod
    def _latest_aggregate(
        *,
        proposal: ActionProposal,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> Optional[EvidenceItem]:
        matches = [
            (index, item)
            for index, item in enumerate(evidence_items)
            if item.episode_id == proposal.episode_id
            and item.step <= proposal.step
            and item.evidence_id in proposal.evidence_ids
            and item.producer == "terminal_evidence_aggregator"
            and item.evidence_level == EvidenceLevel.AGGREGATED
            and item.claim.get("predicate")
            == "terminal_completion_supported"
            and item.status
            in {EvidenceStatus.PROVISIONAL, EvidenceStatus.CONFIRMED}
        ]
        if not matches:
            return None
        return max(matches, key=lambda pair: (pair[1].step, pair[0]))[1]

    def _is_reproducible(
        self,
        *,
        proposal: ActionProposal,
        aggregate: EvidenceItem,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> bool:
        goal_region_label = str(aggregate.claim.get("object", ""))
        expected_region = str(
            proposal.parameters.get(
                "goal_region_label",
                proposal.parameters.get("target", ""),
            )
        )
        if not goal_region_label or goal_region_label != expected_region:
            return False
        recomputed = self.aggregator.aggregate(
            episode_id=proposal.episode_id,
            step=proposal.step,
            sequence=-1,
            goal_region_label=goal_region_label,
            evidence_items=tuple(
                item
                for item in evidence_items
                if item.producer != self.aggregator.producer_id
            ),
        )
        fields = (
            "contributing_evidence_ids",
            "conflicting_predicates",
            "unresolved_predicates",
        )
        return (
            aggregate.relation == recomputed.relation
            and all(
                tuple(aggregate.observation.get(field, ()))
                == tuple(recomputed.observation.get(field, ()))
                for field in fields
            )
            and tuple(
                aggregate.provenance.get("input_evidence_ids", ())
            )
            == tuple(
                recomputed.provenance.get("input_evidence_ids", ())
            )
        )

    def evaluate_terminal_stop(
        self,
        *,
        proposal: ActionProposal,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> DecisionGateResult:
        if (
            proposal.decision_kind != DecisionKind.VISION_ACTION
            or proposal.action.upper() != "STOP"
        ):
            raise ValueError("terminal authority requires a vision STOP")
        aggregate = self._latest_aggregate(
            proposal=proposal,
            evidence_items=evidence_items,
        )
        if aggregate is not None and not self._is_reproducible(
            proposal=proposal,
            aggregate=aggregate,
            evidence_items=evidence_items,
        ):
            aggregate = None
        if aggregate is None:
            decision = GateDecision.GATHER_EVIDENCE
            support = SupportStatus.INSUFFICIENT
            reasons = ("terminal_evidence_missing",)
            missing = ("terminal_completion_supported",)
            conflicting = ()
        elif aggregate.relation == EvidenceRelation.SUPPORTS:
            decision = GateDecision.ALLOW
            support = SupportStatus.SUFFICIENT
            reasons = ("terminal_evidence_supported",)
            missing = ()
            conflicting = ()
        elif aggregate.relation == EvidenceRelation.CONFLICTS:
            decision = GateDecision.GATHER_EVIDENCE
            support = SupportStatus.CONFLICTING
            reasons = ("terminal_evidence_conflicting",)
            missing = ()
            conflicting = (aggregate.evidence_id,)
        else:
            decision = GateDecision.GATHER_EVIDENCE
            support = SupportStatus.UNKNOWN
            reasons = ("terminal_evidence_unknown",)
            missing = tuple(
                aggregate.observation.get("unresolved_predicates", ())
            )
            conflicting = ()
        return DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.ENFORCED,
            decision=decision,
            support_status=support,
            reason_codes=reasons,
            missing_evidence=missing,
            conflicting_evidence_ids=conflicting,
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            recommendation_applied=True,
        )

    def evaluate(
        self,
        *,
        proposal: ActionProposal,
        belief: BeliefSnapshot,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> DecisionGateResult:
        if (
            proposal.decision_kind == DecisionKind.VISION_ACTION
            and proposal.action.upper() == "STOP"
        ):
            return self.evaluate_terminal_stop(
                proposal=proposal,
                evidence_items=evidence_items,
            )
        return self.shadow_policy.evaluate(
            proposal=proposal,
            belief=belief,
            evidence_items=evidence_items,
            hypotheses=hypotheses,
        )

