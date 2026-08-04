"""L1 producer for terminal landmark and goal-region image evidence."""

from __future__ import annotations

from typing import Tuple

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    VisualGoalRegionObservation,
)


class VisualGoalRegionProducer:
    """Keep landmark, region, and agent occupancy as separate claims."""

    producer_id = "visual_goal_region_producer"

    @staticmethod
    def _validate(observation: VisualGoalRegionObservation) -> None:
        if observation.image_alone_proves_agent_in_goal_region:
            raise ValueError(
                "visual evidence cannot establish agent occupancy"
            )
        for entity, visible, bbox in (
            (
                "landmark",
                observation.landmark_visible,
                observation.landmark_bbox,
            ),
            (
                "goal region",
                observation.goal_region_visible,
                observation.goal_region_bbox,
            ),
        ):
            if visible and bbox is None:
                raise ValueError(f"visible {entity} requires a bbox")
            if not visible and bbox is not None:
                raise ValueError(f"hidden {entity} cannot carry a bbox")

    def produce(
        self,
        *,
        episode_id: str,
        step: int,
        sequence_start: int,
        observation: VisualGoalRegionObservation,
    ) -> Tuple[EvidenceItem, ...]:
        self._validate(observation)
        common_provenance = {
            "producer": self.producer_id,
            "source_image_sha256": observation.source_image_sha256,
        }
        specifications = (
            (
                observation.landmark_label,
                "visible_in_image",
                observation.landmark_visible,
                observation.landmark_bbox,
                (
                    EvidenceRelation.SUPPORTS
                    if observation.landmark_visible
                    else EvidenceRelation.UNKNOWN
                ),
            ),
            (
                observation.goal_region_label,
                "identified_in_image",
                observation.goal_region_visible,
                observation.goal_region_bbox,
                (
                    EvidenceRelation.SUPPORTS
                    if observation.goal_region_visible
                    else EvidenceRelation.UNKNOWN
                ),
            ),
        )
        items = []
        for offset, (
            subject,
            predicate,
            visible,
            bbox,
            relation,
        ) in enumerate(specifications):
            items.append(
                EvidenceItem(
                    evidence_id=(
                        f"evidence:{episode_id}:{step}:"
                        f"visual_goal_region:{sequence_start + offset}"
                    ),
                    episode_id=str(episode_id),
                    step=int(step),
                    node_id=f"node:{episode_id}:terminal_visual",
                    source_modality=EvidenceModality.VISION,
                    evidence_level=EvidenceLevel.ATOMIC,
                    producer=self.producer_id,
                    claim={
                        "subject": subject,
                        "predicate": predicate,
                        "object": f"episode:{episode_id}:step:{step}:image",
                    },
                    relation=relation,
                    status=EvidenceStatus.PROVISIONAL,
                    observation={
                        "visible": visible,
                        "bbox": None if bbox is None else bbox.to_tuple(),
                    },
                    provenance=common_provenance,
                )
            )
        items.append(
            EvidenceItem(
                evidence_id=(
                    f"evidence:{episode_id}:{step}:"
                    f"visual_goal_region:{sequence_start + 2}"
                ),
                episode_id=str(episode_id),
                step=int(step),
                node_id=f"node:{episode_id}:terminal_visual",
                source_modality=EvidenceModality.VISION,
                evidence_level=EvidenceLevel.DERIVED,
                producer=self.producer_id,
                claim={
                    "subject": "agent",
                    "predicate": "agent_in_goal_region",
                    "object": observation.goal_region_label,
                },
                relation=EvidenceRelation.UNKNOWN,
                status=EvidenceStatus.PROVISIONAL,
                observation={
                    "reason": (
                        "visual_producer_does_not_assess_agent_occupancy"
                    ),
                },
                provenance=common_provenance,
            )
        )
        return tuple(items)
