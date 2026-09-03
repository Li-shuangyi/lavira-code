"""Atomic canonical context facts consumed by landmark belief assessment."""

from __future__ import annotations

from typing import Tuple

from vlnce_baselines.control.state_model import CanonicalTaskState

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)


class LandmarkContextEvidenceProducer:
    """Project current Canonical facts without deriving mismatch or Ask."""

    def produce(
        self,
        *,
        state: CanonicalTaskState,
        step: int,
        sequence_start: int,
        route_landmark_expected: bool,
        observation_frontier_grounded: bool,
    ) -> Tuple[EvidenceItem, ...]:
        landmark = str(state.visual_coverage_landmark or "").strip()
        if not landmark or not state.visual_coverage_id:
            raise ValueError("landmark context evidence requires active coverage")
        binding = {
            "visual_coverage_id": state.visual_coverage_id,
            "objective_id": state.objective_id,
            "route_version": state.route_version,
            "spatial_revision": state.spatial_revision,
        }
        facts = []

        def append(*, modality, producer, predicate, observation):
            sequence = sequence_start + len(facts)
            facts.append(EvidenceItem(
                evidence_id=(
                    f"evidence:{state.episode_id}:{int(step)}:"
                    f"landmark_context:{sequence}"
                ),
                episode_id=state.episode_id,
                step=int(step),
                node_id=f"node:{state.episode_id}:landmark_context",
                source_modality=modality,
                evidence_level=EvidenceLevel.ATOMIC,
                producer=producer,
                claim={
                    "subject": landmark,
                    "predicate": predicate,
                    "object": state.objective_id,
                },
                relation=EvidenceRelation.SUPPORTS,
                status=EvidenceStatus.CONFIRMED,
                observation=observation,
                provenance=dict(binding),
            ))

        if route_landmark_expected:
            append(
                modality=EvidenceModality.LANGUAGE,
                producer="canonical_route_projection",
                predicate="route_landmark_expected",
                observation={"instruction": state.instruction},
            )
        if observation_frontier_grounded:
            prerequisites = tuple(
                {
                    "content": item.get("content", ""),
                    "result": item.get("result", ""),
                }
                for item in state.todo_list()[:-1]
            )
            append(
                modality=EvidenceModality.EXECUTION,
                producer="canonical_todo_grounding_projection",
                predicate="observation_frontier_grounded",
                observation={"grounded_prerequisites": prerequisites},
            )
        if route_landmark_expected and state.todo_list():
            append(
                modality=EvidenceModality.LANGUAGE,
                producer="represented_uncertainty_projection",
                predicate="replacement_answer_changes_executable_target",
                observation={
                    "pending_todo": state.todo_list()[-1].get("content", ""),
                    "decision_variable": "replacement_landmark",
                },
            )
        if state.visual_coverage_disposition in {"exhausted", "sufficient"}:
            append(
                modality=EvidenceModality.VISION,
                producer="canonical_coverage_projection",
                predicate="bounded_visual_coverage_closed",
                observation={
                    "disposition": state.visual_coverage_disposition,
                    "determinate_count": state.visual_coverage_determinate_count,
                    "extra_position_used": (
                        state.visual_coverage_extra_position_used
                    ),
                },
            )
        return tuple(facts)
