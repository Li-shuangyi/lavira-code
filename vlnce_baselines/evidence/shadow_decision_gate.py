"""Pure R2 shadow policy scoped to instruction-mismatch evidence."""

from __future__ import annotations

from typing import Tuple

from .contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    GateDecision,
    GateMode,
    HypothesisLifecycle,
    HypothesisState,
    HypothesisType,
    SupportStatus,
)
from .landmark_conflict_assessor import LandmarkConflictAssessor


class InstructionMismatchShadowDecisionGate:
    """Recommend epistemic caution without changing the source proposal."""

    def __init__(
        self,
        *,
        policy_id: str = "instruction_mismatch_shadow_gate",
        policy_version: str = "1.1.0",
        conflict_assessor: LandmarkConflictAssessor = None,
    ) -> None:
        self.policy_id = str(policy_id)
        self.policy_version = str(policy_version)
        self.conflict_assessor = (
            conflict_assessor or LandmarkConflictAssessor()
        )

    def evaluate(
        self,
        *,
        proposal: ActionProposal,
        belief: BeliefSnapshot,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> DecisionGateResult:
        self._validate_references(
            proposal=proposal,
            belief=belief,
            evidence_items=evidence_items,
            hypotheses=hypotheses,
        )
        conflict_assessments = self.conflict_assessor.assess_each(
            evidence_items
        )
        conflict = (
            max(
                conflict_assessments,
                key=lambda item: (
                    item.quorum_reached,
                    item.observation_count,
                    item.source_count,
                    item.location_count,
                    item.subject or "",
                ),
            )
            if conflict_assessments
            else self.conflict_assessor.assess(())
        )
        aggregate_conflicts = tuple(
            item.evidence_id
            for item in evidence_items
            if item.evidence_level == EvidenceLevel.AGGREGATED
            and item.claim.get("predicate")
            == "not_visible_across_diverse_observations"
            and item.relation == EvidenceRelation.CONFLICTS
            and item.status == EvidenceStatus.CONFIRMED
        )
        preferred_conflicts = (
            aggregate_conflicts
            or conflict.conflicting_evidence_ids
        )
        validated_patch = any(
            item.claim.get("predicate") == "validates_instruction_patch"
            and item.relation == EvidenceRelation.SUPPORTS
            and item.status == EvidenceStatus.CONFIRMED
            for item in evidence_items
        )
        active_mismatch = any(
            hypothesis.hypothesis_type
            == HypothesisType.INSTRUCTION_MISMATCH
            and hypothesis.lifecycle == HypothesisLifecycle.ACTIVE
            for hypothesis in hypotheses
        )

        if proposal.decision_kind == DecisionKind.RECOVERY_ACTION:
            if (
                proposal.action.upper()
                != "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
            ):
                return self._result(
                    proposal,
                    decision=GateDecision.GATHER_EVIDENCE,
                    support_status=SupportStatus.INSUFFICIENT,
                    reason_codes=("unsupported_recovery_action",),
                    missing_evidence=(
                        "supported_recovery_action",
                    ),
                )
            recovery_conflicts, recovery_missing = (
                self._resolve_recovery_context(
                    proposal=proposal,
                    evidence_items=evidence_items,
                    hypotheses=hypotheses,
                )
            )
            if not recovery_missing:
                return self._result(
                    proposal,
                    decision=GateDecision.SUSPICIOUS,
                    support_status=SupportStatus.CONFLICTING,
                    reason_codes=(
                        "aggregated_landmark_conflict_supports_recovery",
                    ),
                    conflicting_evidence_ids=recovery_conflicts,
                )
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=(
                    "recovery_activation_lacks_grounded_context",
                ),
                missing_evidence=recovery_missing,
                conflicting_evidence_ids=(
                    recovery_conflicts
                    or conflict.conflicting_evidence_ids
                ),
            )

        if proposal.decision_kind == DecisionKind.INTERACTION_ACTION:
            return self._evaluate_interaction(
                proposal,
                evidence_items=evidence_items,
                hypotheses=hypotheses,
            )

        if proposal.action.upper() == "STOP":
            continuity_conflicts = tuple(
                item.evidence_id
                for item in evidence_items
                if (
                    item.producer == "terminal_continuity_producer"
                    and item.claim.get("predicate")
                    == "supports_terminal_transition"
                    and item.relation == EvidenceRelation.CONFLICTS
                )
            )
            if continuity_conflicts:
                return self._result(
                    proposal,
                    decision=GateDecision.GATHER_EVIDENCE,
                    support_status=SupportStatus.CONFLICTING,
                    reason_codes=("terminal_continuity_conflict",),
                    conflicting_evidence_ids=continuity_conflicts,
                )
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=("terminal_condition_not_grounded",),
                missing_evidence=("current_goal_region_observation",),
                conflicting_evidence_ids=(
                    preferred_conflicts
                ),
            )

        if validated_patch and not active_mismatch:
            return self._result(
                proposal,
                decision=GateDecision.ALLOW,
                support_status=SupportStatus.SUFFICIENT,
                reason_codes=("instruction_patch_confirmed",),
            )

        if active_mismatch:
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=(
                    "active_instruction_mismatch_requires_validation",
                ),
                missing_evidence=(
                    "confirmed_replacement_landmark_observation",
                ),
                conflicting_evidence_ids=(
                    preferred_conflicts
                ),
            )

        if aggregate_conflicts:
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.CONFLICTING,
                reason_codes=(
                    "aggregated_instruction_mismatch_requires_typed_recovery_context",
                ),
                missing_evidence=(
                    "typed_recovery_feasibility_context",
                ),
                conflicting_evidence_ids=aggregate_conflicts,
            )

        if conflict.conflicting_evidence_ids:
            reason = (
                "instruction_mismatch_quorum_requires_typed_recovery_context"
                if conflict.quorum_reached
                else "landmark_conflict_requires_more_diversity"
            )
            missing = (
                ("typed_recovery_feasibility_context",)
                if conflict.quorum_reached
                else conflict.missing_evidence
            )
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=(
                    SupportStatus.CONFLICTING
                    if conflict.quorum_reached
                    else SupportStatus.INSUFFICIENT
                ),
                reason_codes=(reason,),
                missing_evidence=missing,
                conflicting_evidence_ids=(
                    conflict.conflicting_evidence_ids
                ),
            )

        return self._result(
            proposal,
            decision=GateDecision.ALLOW,
            support_status=SupportStatus.UNKNOWN,
            reason_codes=("no_registered_mismatch_signal",),
        )

    def _evaluate_interaction(
        self,
        proposal: ActionProposal,
        *,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> DecisionGateResult:
        action = proposal.action.upper()
        if action == "SKIP_HUMAN_CLARIFICATION":
            return self._result(
                proposal,
                decision=GateDecision.ALLOW,
                support_status=SupportStatus.UNKNOWN,
                reason_codes=("interaction_not_requested",),
            )
        if action != "REQUEST_HUMAN_CLARIFICATION":
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=("unsupported_interaction_action",),
                missing_evidence=("supported_interaction_action",),
            )
        required_flags = (
            "necessary",
            "answerable",
            "grounded",
            "useful_for_execution",
        )
        missing = tuple(
            f"query_gate:{name}"
            for name in required_flags
            if proposal.parameters.get(name) is not True
        )
        aggregate_conflicts, recovery_missing = (
            self._resolve_recovery_context(
                proposal=proposal,
                evidence_items=evidence_items,
                hypotheses=hypotheses,
            )
        )
        missing += recovery_missing
        information_source = proposal.parameters.get(
            "information_source"
        )
        if (
            not isinstance(information_source, str)
            or not information_source.strip()
        ):
            missing += ("query_gate:information_source",)
        question = proposal.parameters.get("question")
        if not isinstance(question, str) or not question.strip():
            missing += ("query_gate:question",)
        distinctions = proposal.parameters.get(
            "distinguishes_hypotheses"
        )
        if (
            not isinstance(distinctions, (tuple, list))
            or not distinctions
            or not all(
                isinstance(item, str) and item.strip()
                for item in distinctions
            )
        ):
            missing += ("query_gate:distinguishes_hypotheses",)
        question_index = proposal.parameters.get("question_index")
        if (
            not isinstance(question_index, int)
            or isinstance(question_index, bool)
            or question_index < 1
        ):
            missing += ("query_gate:question_index",)
        question_budget = proposal.parameters.get(
            "question_budget_remaining"
        )
        if (
            not isinstance(question_budget, int)
            or isinstance(question_budget, bool)
            or question_budget < 1
        ):
            missing += ("query_gate:question_budget_remaining",)
        if missing:
            return self._result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=("interaction_query_not_fully_grounded",),
                missing_evidence=missing,
                conflicting_evidence_ids=aggregate_conflicts,
            )
        return self._result(
            proposal,
            decision=GateDecision.ASK,
            support_status=SupportStatus.CONFLICTING,
            reason_codes=(
                "typed_interaction_query_gate_approved",
            ),
            conflicting_evidence_ids=aggregate_conflicts,
        )

    def _resolve_recovery_context(
        self,
        *,
        proposal: ActionProposal,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
        aggregate_evidence_id = proposal.parameters.get(
            "aggregate_evidence_id"
        )
        landmark = proposal.parameters.get("landmark")
        missing = ()
        if (
            not isinstance(aggregate_evidence_id, str)
            or not aggregate_evidence_id.strip()
        ):
            missing += ("proposal:aggregate_evidence_id",)
            aggregate_evidence_id = ""
        if not isinstance(landmark, str) or not landmark.strip():
            missing += ("proposal:landmark",)
            landmark = ""

        aggregate_conflicts = self._canonical_aggregate_conflicts(
            aggregate_evidence_id=aggregate_evidence_id,
            landmark=landmark,
            episode_id=proposal.episode_id,
            evidence_items=evidence_items,
        )
        if aggregate_evidence_id and not aggregate_conflicts:
            missing += (
                "proposal:matching_landmark_conflict_aggregate",
            )

        active_mismatch = tuple(
            hypothesis
            for hypothesis in hypotheses
            if hypothesis.hypothesis_type
            == HypothesisType.INSTRUCTION_MISMATCH
            and hypothesis.lifecycle == HypothesisLifecycle.ACTIVE
            and hypothesis.hypothesis_id
            == proposal.uncertainty_state_id
        )
        if not active_mismatch:
            missing += (
                "active_instruction_mismatch_hypothesis",
            )
        elif (
            aggregate_evidence_id
            not in active_mismatch[0].supporting_evidence_ids
        ):
            missing += (
                "hypothesis:aggregate_evidence_support",
            )
        return aggregate_conflicts, missing

    def _canonical_aggregate_conflicts(
        self,
        *,
        aggregate_evidence_id: str,
        landmark: str,
        episode_id: str,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> Tuple[str, ...]:
        candidates = tuple(
            item
            for item in evidence_items
            if item.evidence_id == aggregate_evidence_id
        )
        if len(candidates) != 1:
            return ()
        aggregate = candidates[0]
        if aggregate.producer == "landmark_belief_assessor":
            atomic_ids = tuple(
                aggregate.provenance.get("atomic_evidence_ids") or ()
            )
            negative_visual_ids = tuple(
                aggregate.provenance.get("negative_visual_evidence_ids") or ()
            )
            evidence_by_id = {
                item.evidence_id: item for item in evidence_items
            }
            beliefs = tuple(
                aggregate.observation.get("beliefs") or ()
            )
            belief_assessments = {
                item.get("belief_type"): item.get("assessment")
                for item in beliefs
                if isinstance(item, dict)
            }
            belief_refs = tuple(dict.fromkeys(
                evidence_id
                for item in beliefs
                if isinstance(item, dict)
                for evidence_id in (
                    *(item.get("supporting_evidence_ids") or ()),
                    *(item.get("conflicting_evidence_ids") or ()),
                )
            ))
            required_context = {
                "route_landmark_expected": "canonical_route_projection",
                "observation_frontier_grounded": (
                    "canonical_todo_grounding_projection"
                ),
                "replacement_answer_changes_executable_target": (
                    "represented_uncertainty_projection"
                ),
                "bounded_visual_coverage_closed": (
                    "canonical_coverage_projection"
                ),
            }
            if (
                aggregate.episode_id != str(episode_id)
                or aggregate.node_id
                != f"node:{episode_id}:landmark_belief_mismatch"
                or aggregate.evidence_level != EvidenceLevel.DERIVED
                or aggregate.claim.get("subject") != landmark
                or aggregate.claim.get("predicate")
                != "expected_landmark_mismatch"
                or aggregate.relation != EvidenceRelation.CONFLICTS
                or aggregate.status != EvidenceStatus.CONFIRMED
                or not atomic_ids
                or len(set(atomic_ids)) != len(atomic_ids)
                or any(item not in evidence_by_id for item in atomic_ids)
                or belief_refs != atomic_ids
                or not negative_visual_ids
                or any(item not in atomic_ids for item in negative_visual_ids)
                or any(
                    evidence_by_id[item].producer
                    != "legacy_landmark_observation_adapter"
                    or evidence_by_id[item].claim.get("subject") != landmark
                    or evidence_by_id[item].observation.get("visibility")
                    != "not_observed"
                    or evidence_by_id[item].provenance.get("objective_id")
                    != aggregate.provenance.get("objective_id")
                    or evidence_by_id[item].provenance.get("route_version")
                    != aggregate.provenance.get("route_version")
                    or evidence_by_id[item].provenance.get("spatial_revision")
                    != aggregate.provenance.get("spatial_revision")
                    for item in negative_visual_ids
                )
                or any(
                    not any(
                        evidence_by_id[item].claim.get("predicate") == predicate
                        and evidence_by_id[item].producer == producer
                        and evidence_by_id[item].provenance.get("objective_id")
                        == aggregate.provenance.get("objective_id")
                        and evidence_by_id[item].provenance.get("route_version")
                        == aggregate.provenance.get("route_version")
                        and evidence_by_id[item].provenance.get("spatial_revision")
                        == aggregate.provenance.get("spatial_revision")
                        for item in atomic_ids
                    )
                    for predicate, producer in required_context.items()
                )
                or belief_assessments.get("route_landmark_expected")
                != "supported"
                or belief_assessments.get("observation_frontier_grounded")
                != "supported"
                or belief_assessments.get(
                    "bounded_visual_verification_complete"
                ) != "supported"
                or belief_assessments.get("expected_landmark_mismatch")
                != "supported"
                or belief_assessments.get("action_relevant_ambiguity")
                != "supported"
                or belief_assessments.get(
                    "autonomous_discriminator_available"
                ) != "contradicted"
            ):
                return ()
            return (aggregate.evidence_id,)
        if (
            aggregate.episode_id != str(episode_id)
            or aggregate.node_id
            != f"node:{episode_id}:landmark_conflict_quorum"
            or aggregate.source_modality != EvidenceModality.VISION
            or aggregate.evidence_level != EvidenceLevel.AGGREGATED
            or aggregate.producer
            != "landmark_conflict_quorum_aggregator"
            or aggregate.claim.get("subject") != landmark
            or aggregate.claim.get("predicate")
            != "not_visible_across_diverse_observations"
            or aggregate.claim.get("object") != f"episode:{episode_id}"
            or aggregate.relation != EvidenceRelation.CONFLICTS
            or aggregate.status != EvidenceStatus.CONFIRMED
        ):
            return ()

        raw_atomic_ids = aggregate.provenance.get(
            "atomic_evidence_ids"
        )
        if (
            not isinstance(raw_atomic_ids, (tuple, list))
            or not raw_atomic_ids
            or not all(
                isinstance(evidence_id, str) and evidence_id
                for evidence_id in raw_atomic_ids
            )
        ):
            return ()
        atomic_ids = tuple(raw_atomic_ids)
        if len(set(atomic_ids)) != len(atomic_ids):
            return ()
        evidence_by_id = {
            item.evidence_id: item for item in evidence_items
        }
        if any(
            evidence_id not in evidence_by_id
            for evidence_id in atomic_ids
        ):
            return ()
        atomic_items = tuple(
            evidence_by_id[evidence_id] for evidence_id in atomic_ids
        )
        if any(
            item.episode_id != str(episode_id)
            or item.evidence_level != EvidenceLevel.ATOMIC
            or item.claim.get("subject") != landmark
            or item.claim.get("predicate") != "visible_at"
            or item.relation != EvidenceRelation.CONFLICTS
            or item.status
            in {EvidenceStatus.REJECTED, EvidenceStatus.SUPERSEDED}
            or item.observation.get("visibility") != "not_observed"
            or not isinstance(item.provenance.get("source"), str)
            or not item.provenance["source"].strip()
            or not isinstance(item.provenance.get("location_id"), str)
            or not item.provenance["location_id"].strip()
            for item in atomic_items
        ):
            return ()

        assessment = self.conflict_assessor.assess(
            atomic_items,
            subject=landmark,
        )
        expected_sources = sorted(
            {item.provenance["source"] for item in atomic_items}
        )
        expected_locations = sorted(
            {item.provenance["location_id"] for item in atomic_items}
        )
        expected_thresholds = {
            "minimum_observations": (
                self.conflict_assessor.minimum_observations
            ),
            "minimum_sources": self.conflict_assessor.minimum_sources,
            "minimum_locations": (
                self.conflict_assessor.minimum_locations
            ),
        }
        if (
            not assessment.quorum_reached
            or assessment.conflicting_evidence_ids != atomic_ids
            or aggregate.provenance.get("trigger_evidence_id")
            != atomic_ids[-1]
            or aggregate.provenance.get("thresholds")
            != expected_thresholds
            or aggregate.step != atomic_items[-1].step
            or aggregate.observation.get("observation_count")
            != assessment.observation_count
            or aggregate.observation.get("source_count")
            != assessment.source_count
            or aggregate.observation.get("location_count")
            != assessment.location_count
            or aggregate.observation.get("sources") != expected_sources
            or aggregate.observation.get("locations")
            != expected_locations
        ):
            return ()
        return (aggregate.evidence_id,)

    def fail_open(
        self,
        proposal: ActionProposal,
        error: Exception,
    ) -> DecisionGateResult:
        return self._result(
            proposal,
            decision=GateDecision.ALLOW,
            support_status=SupportStatus.UNKNOWN,
            reason_codes=(
                f"shadow_policy_error:{type(error).__name__}",
            ),
        )

    def _result(
        self,
        proposal: ActionProposal,
        *,
        decision: GateDecision,
        support_status: SupportStatus,
        reason_codes: Tuple[str, ...],
        missing_evidence: Tuple[str, ...] = (),
        conflicting_evidence_ids: Tuple[str, ...] = (),
    ) -> DecisionGateResult:
        return DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.SHADOW,
            decision=decision,
            support_status=support_status,
            reason_codes=reason_codes,
            missing_evidence=missing_evidence,
            conflicting_evidence_ids=conflicting_evidence_ids,
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            recommendation_applied=False,
        )

    @staticmethod
    def _validate_references(
        *,
        proposal: ActionProposal,
        belief: BeliefSnapshot,
        evidence_items: Tuple[EvidenceItem, ...],
        hypotheses: Tuple[HypothesisState, ...],
    ) -> None:
        if belief.belief_id != proposal.belief_id:
            raise ValueError("belief does not resolve proposal.belief_id")
        if belief.episode_id != proposal.episode_id:
            raise ValueError("proposal and belief episodes differ")
        if belief.step != proposal.step:
            raise ValueError("belief and proposal steps differ")
        if belief.evidence_ids != proposal.evidence_ids:
            raise ValueError(
                "belief evidence does not match proposal evidence"
            )
        if tuple(item.evidence_id for item in evidence_items) != (
            proposal.evidence_ids
        ):
            raise ValueError("evidence does not exactly resolve proposal refs")
        for item in evidence_items:
            if item.episode_id != proposal.episode_id:
                raise ValueError("cross-episode evidence is forbidden")
            if item.step > proposal.step:
                raise ValueError("future evidence is forbidden")
        if tuple(item.hypothesis_id for item in hypotheses) != (
            belief.active_hypotheses
        ):
            raise ValueError(
                "hypotheses do not exactly resolve belief refs"
            )
        for hypothesis in hypotheses:
            if hypothesis.episode_id != proposal.episode_id:
                raise ValueError("cross-episode hypothesis is forbidden")
            referenced_evidence_ids = set(
                hypothesis.supporting_evidence_ids
                + hypothesis.conflicting_evidence_ids
            )
            if not referenced_evidence_ids.issubset(
                set(proposal.evidence_ids)
            ):
                raise ValueError(
                    "hypothesis references evidence outside proposal"
                )
