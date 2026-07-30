"""L1 producer for canonical aggregated landmark-conflict evidence."""

from __future__ import annotations

from typing import Optional, Tuple

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)
from .landmark_conflict_assessor import LandmarkConflictAssessor


class LandmarkConflictEvidenceAggregator:
    """Emit one immutable aggregate when a landmark first reaches quorum."""

    def __init__(
        self,
        assessor: LandmarkConflictAssessor = None,
    ) -> None:
        self.assessor = assessor or LandmarkConflictAssessor()

    def aggregate(
        self,
        *,
        trigger_item: EvidenceItem,
        evidence_items: Tuple[EvidenceItem, ...],
        episode_id: str,
        step: int,
        sequence: int,
    ) -> Optional[EvidenceItem]:
        if (
            trigger_item.claim.get("predicate") != "visible_at"
            or trigger_item.relation != EvidenceRelation.CONFLICTS
        ):
            return None
        subject = str(trigger_item.claim.get("subject"))
        assessment = self.assessor.assess(
            evidence_items,
            subject=subject,
        )
        if not assessment.quorum_reached:
            return None
        source_values = sorted(
            {
                str(item.provenance["source"])
                for item in evidence_items
                if item.evidence_id
                in assessment.conflicting_evidence_ids
                and "source" in item.provenance
            }
        )
        location_values = sorted(
            {
                str(item.provenance["location_id"])
                for item in evidence_items
                if item.evidence_id
                in assessment.conflicting_evidence_ids
                and "location_id" in item.provenance
            }
        )
        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:"
                f"landmark_conflict_quorum:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:landmark_conflict_quorum",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.AGGREGATED,
            producer="landmark_conflict_quorum_aggregator",
            claim={
                "subject": subject,
                "predicate": (
                    "not_visible_across_diverse_observations"
                ),
                "object": f"episode:{episode_id}",
            },
            relation=EvidenceRelation.CONFLICTS,
            status=EvidenceStatus.CONFIRMED,
            observation={
                "observation_count": assessment.observation_count,
                "source_count": assessment.source_count,
                "location_count": assessment.location_count,
                "sources": source_values,
                "locations": location_values,
            },
            provenance={
                "atomic_evidence_ids": (
                    assessment.conflicting_evidence_ids
                ),
                "trigger_evidence_id": trigger_item.evidence_id,
                "thresholds": {
                    "minimum_observations": (
                        self.assessor.minimum_observations
                    ),
                    "minimum_sources": self.assessor.minimum_sources,
                    "minimum_locations": (
                        self.assessor.minimum_locations
                    ),
                },
            },
        )
