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
    policy_version = "4.0.0-stop-v2"

    support_predicates = frozenset(
        {
            "target_visible",
            "terminal_relation_matches",
            "proximity_near",
            "terminal_action_complete",
            "approach_converged",
            "fresh_temporal_continuity",
        }
    )
    legacy_support_mapping = {
        "identified_in_image": "target_visible",
        "agent_in_goal_region": "proximity_near",
        "supports_terminal_transition": "fresh_temporal_continuity",
    }
    fresh_anchor_predicates = frozenset(
        {"target_visible", "terminal_relation_matches", "proximity_near"}
    )
    contradiction_predicates = frozenset(
        {
            "wrong_target",
            "clearly_far",
            "required_route_action_missing",
            "stale_or_unbound_proposal",
            "unresolved_objective_conflict",
        }
    )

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
        referenced_aggregate = self._latest_aggregate(
            proposal=proposal, evidence_items=evidence_items
        )
        if referenced_aggregate is not None and not self._is_reproducible(
            proposal=proposal,
            aggregate=referenced_aggregate,
            evidence_items=evidence_items,
        ):
            referenced_aggregate = None
            return DecisionGateResult(
                proposal_id=proposal.proposal_id,
                mode=GateMode.ENFORCED,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=("terminal_evidence_unreproducible",),
                missing_evidence=("reproducible_terminal_evidence",),
                conflicting_evidence_ids=(),
                policy_id=self.policy_id,
                policy_version=self.policy_version,
                recommendation_applied=True,
            )
        if (
            referenced_aggregate is not None
            and referenced_aggregate.relation == EvidenceRelation.CONFLICTS
            and set(
                referenced_aggregate.observation.get(
                    "conflicting_predicates", ()
                )
            )
            - {"supports_terminal_transition"}
        ):
            return DecisionGateResult(
                proposal_id=proposal.proposal_id,
                mode=GateMode.ENFORCED,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.CONFLICTING,
                reason_codes=("terminal_evidence_conflicting",),
                missing_evidence=(),
                conflicting_evidence_ids=(referenced_aggregate.evidence_id,),
                policy_id=self.policy_id,
                policy_version=self.policy_version,
                recommendation_applied=True,
            )
        v2 = self._evaluate_v2_facts(
            proposal=proposal, evidence_items=evidence_items
        )
        if v2 is not None:
            return v2
        aggregate = referenced_aggregate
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

    def _evaluate_v2_facts(self, *, proposal, evidence_items):
        """Evaluate explicit STOP-v2 facts; legacy aggregates remain readable."""
        selected = tuple(
            item
            for item in evidence_items
            if item.episode_id == proposal.episode_id
            and item.step <= proposal.step
            and item.evidence_id in proposal.evidence_ids
        )
        latest_by_predicate = {}
        for index, item in enumerate(selected):
            predicate = str(item.claim.get("predicate", ""))
            previous = latest_by_predicate.get(predicate)
            if previous is None or (item.step, index) > previous[0]:
                latest_by_predicate[predicate] = ((item.step, index), item)
        selected = tuple(value[1] for value in latest_by_predicate.values())
        predicates = {str(item.claim.get("predicate", "")) for item in selected}
        v2_vocabulary = (
            self.support_predicates
            | self.contradiction_predicates
            | set(self.legacy_support_mapping)
            | {"proximity", "final_todo_pending"}
        )
        if not predicates.intersection(v2_vocabulary):
            return None

        supports = set()
        supporting_ids = []
        fresh_anchors = set()
        contradictions = set()
        conflicting_ids = []
        for item in selected:
            predicate = str(item.claim.get("predicate", ""))
            mapped_support = self.legacy_support_mapping.get(predicate)
            if mapped_support is not None:
                if item.relation == EvidenceRelation.SUPPORTS:
                    supports.add(mapped_support)
                    supporting_ids.append(item.evidence_id)
                    if (
                        mapped_support in self.fresh_anchor_predicates
                        and (
                            item.step == proposal.step
                            or item.provenance.get("fresh") is True
                        )
                    ):
                        fresh_anchors.add(mapped_support)
                elif (
                    predicate == "supports_terminal_transition"
                    and item.relation == EvidenceRelation.CONFLICTS
                    and item.observation.get("reason")
                    == "required_route_action_missing"
                ):
                    contradictions.add("required_route_action_missing")
                    conflicting_ids.append(item.evidence_id)
                continue
            if predicate == "proximity":
                proximity = str(item.observation.get("proximity", "unknown"))
                if proximity == "near" and item.relation == EvidenceRelation.SUPPORTS:
                    supports.add("proximity_near")
                    supporting_ids.append(item.evidence_id)
                    if (
                        item.step == proposal.step
                        or item.provenance.get("fresh") is True
                    ):
                        fresh_anchors.add("proximity_near")
                elif (
                    proximity == "far"
                    and item.relation == EvidenceRelation.SUPPORTS
                    and item.observation.get("reliable") is True
                ):
                    contradictions.add("clearly_far")
                    conflicting_ids.append(item.evidence_id)
                continue
            if predicate in self.contradiction_predicates:
                contradictions.add(predicate)
                conflicting_ids.append(item.evidence_id)
            elif (
                predicate in self.support_predicates
                and item.relation == EvidenceRelation.SUPPORTS
            ):
                supports.add(predicate)
                supporting_ids.append(item.evidence_id)
                if (
                    predicate in self.fresh_anchor_predicates
                    and (
                        item.step == proposal.step
                        or item.provenance.get("fresh") is True
                    )
                ):
                    fresh_anchors.add(predicate)

        has_target_identity = "target_visible" in supports
        has_spatial_support = bool(
            supports.intersection(
                {"terminal_relation_matches", "proximity_near"}
            )
        )
        if contradictions:
            decision = GateDecision.GATHER_EVIDENCE
            support_status = SupportStatus.CONFLICTING
            reasons = tuple(sorted(contradictions))
        elif has_target_identity and has_spatial_support and fresh_anchors:
            decision = GateDecision.ALLOW
            support_status = SupportStatus.SUFFICIENT
            reasons = ("evidence_supported", *sorted(supports))
        else:
            decision = GateDecision.GATHER_EVIDENCE
            support_status = SupportStatus.INSUFFICIENT
            reasons = ("terminal_support_insufficient", *sorted(supports))
        missing = ()
        if not contradictions:
            missing = tuple(
                reason
                for absent, reason in (
                    (not has_target_identity, "target_visible"),
                    (not has_spatial_support, "spatial_terminal_support"),
                    (not fresh_anchors, "fresh_terminal_anchor"),
                )
                if absent
            )
        return DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.ENFORCED,
            decision=decision,
            support_status=support_status,
            reason_codes=reasons,
            missing_evidence=missing,
            conflicting_evidence_ids=tuple(conflicting_ids),
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            recommendation_applied=True,
            supporting_evidence_ids=tuple(dict.fromkeys(supporting_ids)),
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
