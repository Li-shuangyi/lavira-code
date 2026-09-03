"""Deterministic L1 assessment between landmark evidence and Ask authority."""

from __future__ import annotations

from typing import Iterable, Tuple

from vlnce_baselines.control.state_model import CanonicalTaskState

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    HypothesisAssessment,
    LandmarkBelief,
    LandmarkBeliefSet,
    LandmarkBeliefType,
)


class LandmarkBeliefAssessor:
    """Derive the small registered landmark belief set without model inference."""

    def assess(
        self,
        *,
        state: CanonicalTaskState,
        evidence_items: Iterable[EvidenceItem],
    ) -> LandmarkBeliefSet:
        if state.visual_coverage_objective_id != state.objective_id:
            raise RuntimeError("stale visual coverage objective")
        coverage_id = str(state.visual_coverage_id or "").strip()
        if not coverage_id:
            raise ValueError("landmark belief assessment requires active coverage")
        landmark = str(state.visual_coverage_landmark or "").strip()
        if not landmark:
            raise ValueError("landmark belief assessment requires active coverage")

        atomic = tuple(
            item
            for item in evidence_items
            if item.episode_id == state.episode_id
            and item.evidence_level is EvidenceLevel.ATOMIC
            and item.source_modality is EvidenceModality.VISION
            and item.claim.get("subject") == landmark
            and item.claim.get("predicate") == "visible_at"
            and item.provenance.get("objective_id") == state.objective_id
            and item.provenance.get("route_version") == state.route_version
            and item.provenance.get("visual_coverage_id") == coverage_id
            and item.status not in {
                EvidenceStatus.REJECTED,
                EvidenceStatus.SUPERSEDED,
            }
        )
        negative_ids = tuple(
            item.evidence_id
            for item in atomic
            if item.relation is EvidenceRelation.CONFLICTS
            and item.observation.get("visibility") == "not_observed"
        )
        positive_ids = tuple(
            item.evidence_id
            for item in atomic
            if item.relation is EvidenceRelation.SUPPORTS
            and item.observation.get("visibility") == "observed"
            and (
                item.observation.get("positive_grounded") is True
                or item.observation.get("positive_quorum_met") is True
            )
        )
        context = tuple(
            item
            for item in evidence_items
            if item.episode_id == state.episode_id
            and item.evidence_level is EvidenceLevel.ATOMIC
            and item.claim.get("subject") == landmark
            and item.provenance.get("objective_id") == state.objective_id
            and item.provenance.get("route_version") == state.route_version
            and item.provenance.get("visual_coverage_id") == coverage_id
            and item.provenance.get("spatial_revision") == state.spatial_revision
            and item.status not in {
                EvidenceStatus.REJECTED,
                EvidenceStatus.SUPERSEDED,
            }
        )

        def context_ids(predicate: str) -> Tuple[str, ...]:
            return tuple(
                item.evidence_id
                for item in context
                if item.claim.get("predicate") == predicate
                and item.relation is EvidenceRelation.SUPPORTS
            )

        route_ids = context_ids("route_landmark_expected")
        frontier_ids = context_ids("observation_frontier_grounded")
        uncertainty_ids = context_ids(
            "replacement_answer_changes_executable_target"
        )
        coverage_ids = context_ids("bounded_visual_coverage_closed")
        route_landmark_expected = bool(route_ids)
        observation_frontier_grounded = bool(frontier_ids)
        coverage = tuple(state.visual_coverage_observations)
        negative_positions = {
            tuple(item["position_bucket"])
            for item in coverage
            if item["visibility"] == "not_observed"
        }
        bounded_complete = (
            state.visual_coverage_disposition == "exhausted"
            and state.visual_coverage_extra_position_used
            and len(negative_positions) >= 2
            and len(negative_ids) >= 2
            and not positive_ids
            and bool(coverage_ids)
        )
        mismatch_supported = (
            route_landmark_expected
            and observation_frontier_grounded
            and bounded_complete
        )
        autonomous_available = (
            state.visual_coverage_disposition == "gathering"
            and state.visual_coverage_pending_request is not None
        )

        def belief(
            belief_type: LandmarkBeliefType,
            supported: bool,
            *,
            contradicted: bool = False,
            support_ids: Tuple[str, ...] = (),
            conflict_ids: Tuple[str, ...] = (),
        ) -> LandmarkBelief:
            assessment = (
                HypothesisAssessment.SUPPORTED
                if supported
                else HypothesisAssessment.CONTRADICTED
                if contradicted
                else HypothesisAssessment.INCONCLUSIVE
            )
            return LandmarkBelief(
                belief_type=belief_type,
                assessment=assessment,
                supporting_evidence_ids=support_ids if supported else (),
                conflicting_evidence_ids=conflict_ids,
            )

        beliefs = (
            belief(
                LandmarkBeliefType.ROUTE_LANDMARK_EXPECTED,
                route_landmark_expected,
                support_ids=route_ids,
            ),
            belief(
                LandmarkBeliefType.OBSERVATION_FRONTIER_GROUNDED,
                observation_frontier_grounded,
                support_ids=frontier_ids,
            ),
            belief(
                LandmarkBeliefType.BOUNDED_VISUAL_VERIFICATION_COMPLETE,
                bounded_complete,
                contradicted=bool(positive_ids),
                support_ids=(*coverage_ids, *negative_ids),
                conflict_ids=positive_ids,
            ),
            belief(
                LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH,
                mismatch_supported,
                contradicted=bool(positive_ids),
                support_ids=(
                    *route_ids, *frontier_ids, *coverage_ids, *negative_ids
                ),
                conflict_ids=positive_ids,
            ),
            belief(
                LandmarkBeliefType.ACTION_RELEVANT_AMBIGUITY,
                mismatch_supported and bool(uncertainty_ids),
                support_ids=(
                    *uncertainty_ids,
                    *route_ids,
                    *frontier_ids,
                    *coverage_ids,
                    *negative_ids,
                ),
            ),
            belief(
                LandmarkBeliefType.AUTONOMOUS_DISCRIMINATOR_AVAILABLE,
                autonomous_available,
                contradicted=(
                    state.visual_coverage_disposition in {"exhausted", "sufficient"}
                ),
                conflict_ids=(
                    coverage_ids
                    if state.visual_coverage_disposition
                    in {"exhausted", "sufficient"}
                    else ()
                ),
            ),
        )
        return LandmarkBeliefSet(
            belief_id=(
                f"belief:{state.episode_id}:{state.objective_id}:"
                f"{state.route_version}:{state.spatial_revision}:{landmark}"
            ),
            episode_id=state.episode_id,
            objective_id=state.objective_id,
            route_version=state.route_version,
            spatial_revision=state.spatial_revision,
            landmark=landmark,
            beliefs=beliefs,
        )

    @staticmethod
    def ask_ready(beliefs: LandmarkBeliefSet) -> bool:
        supported = HypothesisAssessment.SUPPORTED
        contradicted = HypothesisAssessment.CONTRADICTED
        return (
            beliefs.assessment(LandmarkBeliefType.ROUTE_LANDMARK_EXPECTED)
            is supported
            and beliefs.assessment(
                LandmarkBeliefType.OBSERVATION_FRONTIER_GROUNDED
            ) is supported
            and beliefs.assessment(
                LandmarkBeliefType.BOUNDED_VISUAL_VERIFICATION_COMPLETE
            ) is supported
            and beliefs.assessment(
                LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH
            ) is supported
            and beliefs.assessment(
                LandmarkBeliefType.ACTION_RELEVANT_AMBIGUITY
            ) is supported
            and beliefs.assessment(
                LandmarkBeliefType.AUTONOMOUS_DISCRIMINATOR_AVAILABLE
            ) is contradicted
        )

    @staticmethod
    def aggregate_evidence(
        beliefs: LandmarkBeliefSet,
        *,
        evidence_items: Iterable[EvidenceItem],
        step: int,
        sequence: int,
    ) -> EvidenceItem:
        mismatch = next(
            belief
            for belief in beliefs.beliefs
            if belief.belief_type is LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH
        )
        if mismatch.assessment is not HypothesisAssessment.SUPPORTED:
            raise ValueError("cannot aggregate an unsupported landmark mismatch")
        evidence_by_id = {
            item.evidence_id: item for item in evidence_items
        }
        referenced_ids = tuple(dict.fromkeys(
            evidence_id
            for belief in beliefs.beliefs
            for evidence_id in (
                *belief.supporting_evidence_ids,
                *belief.conflicting_evidence_ids,
            )
        ))
        if any(evidence_id not in evidence_by_id for evidence_id in referenced_ids):
            raise ValueError("belief aggregate references missing evidence")
        negative_visual_ids = tuple(
            evidence_id
            for evidence_id in referenced_ids
            if evidence_by_id[evidence_id].source_modality
            is EvidenceModality.VISION
            and evidence_by_id[evidence_id].observation.get("visibility")
            == "not_observed"
        )
        return EvidenceItem(
            evidence_id=(
                f"evidence:{beliefs.episode_id}:{step}:"
                f"landmark_belief_mismatch:{sequence}"
            ),
            episode_id=beliefs.episode_id,
            step=int(step),
            node_id=f"node:{beliefs.episode_id}:landmark_belief_mismatch",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.DERIVED,
            producer="landmark_belief_assessor",
            claim={
                "subject": beliefs.landmark,
                "predicate": "expected_landmark_mismatch",
                "object": beliefs.objective_id,
            },
            relation=EvidenceRelation.CONFLICTS,
            status=EvidenceStatus.CONFIRMED,
            observation={
                "beliefs": tuple(
                    item.to_dict() for item in beliefs.beliefs
                ),
            },
            provenance={
                "belief_id": beliefs.belief_id,
                "objective_id": beliefs.objective_id,
                "route_version": beliefs.route_version,
                "spatial_revision": beliefs.spatial_revision,
                "atomic_evidence_ids": referenced_ids,
                "negative_visual_evidence_ids": negative_visual_ids,
            },
        )
