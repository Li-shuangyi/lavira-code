"""L1 categorical assessment of canonical landmark-conflict evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .contracts import (
    EvidenceItem,
    EvidenceRelation,
    EvidenceStatus,
)


@dataclass(frozen=True)
class LandmarkConflictAssessment:
    subject: Optional[str]
    conflicting_evidence_ids: Tuple[str, ...]
    observation_count: int
    source_count: int
    location_count: int
    quorum_reached: bool
    missing_evidence: Tuple[str, ...]


class LandmarkConflictAssessor:
    """Assess diversity without interpreting legacy trace dictionaries."""

    def __init__(
        self,
        minimum_observations: int = 3,
        minimum_sources: int = 2,
        minimum_locations: int = 2,
    ) -> None:
        self.minimum_observations = int(minimum_observations)
        self.minimum_sources = int(minimum_sources)
        self.minimum_locations = int(minimum_locations)

    def assess(
        self,
        evidence_items: Tuple[EvidenceItem, ...],
        *,
        subject: Optional[str] = None,
    ) -> LandmarkConflictAssessment:
        subjects = {
            str(item.claim.get("subject"))
            for item in evidence_items
            if item.claim.get("predicate") == "visible_at"
            and item.relation == EvidenceRelation.CONFLICTS
            and item.claim.get("subject") is not None
        }
        if subject is None and len(subjects) > 1:
            raise ValueError(
                "landmark conflicts must be assessed per subject"
            )
        resolved_subject = (
            str(subject)
            if subject is not None
            else next(iter(subjects), None)
        )
        conflicts = tuple(
            item
            for item in evidence_items
            if item.claim.get("predicate") == "visible_at"
            and item.relation == EvidenceRelation.CONFLICTS
            and (
                resolved_subject is None
                or str(item.claim.get("subject")) == resolved_subject
            )
            and item.status
            not in {EvidenceStatus.REJECTED, EvidenceStatus.SUPERSEDED}
        )
        sources = {
            str(item.provenance.get("source"))
            for item in conflicts
            if item.provenance.get("source") is not None
        }
        locations = {
            str(item.provenance.get("location_id"))
            for item in conflicts
            if item.provenance.get("location_id") is not None
        }
        missing = []
        if len(conflicts) < self.minimum_observations:
            missing.append(
                f"minimum_negative_observations:{self.minimum_observations}"
            )
        if len(sources) < self.minimum_sources:
            missing.append(
                f"minimum_distinct_sources:{self.minimum_sources}"
            )
        if len(locations) < self.minimum_locations:
            missing.append(
                f"minimum_distinct_locations:{self.minimum_locations}"
            )
        return LandmarkConflictAssessment(
            subject=resolved_subject,
            conflicting_evidence_ids=tuple(
                item.evidence_id for item in conflicts
            ),
            observation_count=len(conflicts),
            source_count=len(sources),
            location_count=len(locations),
            quorum_reached=not missing,
            missing_evidence=tuple(missing),
        )

    def assess_each(
        self,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> Tuple[LandmarkConflictAssessment, ...]:
        subjects = sorted(
            {
                str(item.claim.get("subject"))
                for item in evidence_items
                if item.claim.get("predicate") == "visible_at"
                and item.relation == EvidenceRelation.CONFLICTS
                and item.claim.get("subject") is not None
            }
        )
        return tuple(
            self.assess(evidence_items, subject=subject)
            for subject in subjects
        )
