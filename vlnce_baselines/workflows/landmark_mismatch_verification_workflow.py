"""L2 orchestration for gathering an incomplete landmark-mismatch quorum."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)


@dataclass(frozen=True)
class LandmarkMismatchVerificationDirective:
    reason_code: str
    prompt_context: str
    immediate_ask: bool
    conflict_id: Optional[str]
    missing_observations: int
    missing_sources: int
    missing_locations: int

    @property
    def signature(self) -> tuple:
        return (
            self.reason_code,
            self.conflict_id,
            self.missing_observations,
            self.missing_sources,
            self.missing_locations,
        )


class LandmarkMismatchVerificationWorkflow:
    """Expose a read-only verification request without inventing an action."""

    def __init__(self, detector: LandmarkNotObservedDetector) -> None:
        self.detector = detector

    def pending_directive(
        self,
    ) -> Optional[LandmarkMismatchVerificationDirective]:
        observation = self.detector.last_observation
        if observation is None or not observation.verification_needed:
            return None
        reason = (
            "landmark_evidence_conflicting"
            if observation.conflicting
            else "landmark_negative_quorum_incomplete"
        )
        context = (
            f"Landmark verification is pending for "
            f"'{observation.landmark}' because "
            f"{'the current evidence is in conflict' if observation.conflicting else 'the negative-evidence quorum is incomplete'}. "
            "Choose an ordinary navigation target that produces a different "
            "viewpoint and independently inspect the landmark; do not claim "
            "it is observed from task context alone. "
            f"Still required: {observation.missing_negative_observations} "
            f"negative observation(s), "
            f"{observation.missing_negative_sources} independent source(s), "
            f"and {observation.missing_negative_locations} distinct "
            "location(s)."
        )
        return LandmarkMismatchVerificationDirective(
            reason_code=reason,
            prompt_context=context,
            immediate_ask=bool(observation.conflicting),
            conflict_id=(
                f"landmark-conflict:{observation.landmark}"
                if observation.conflicting
                else None
            ),
            missing_observations=(
                observation.missing_negative_observations
            ),
            missing_sources=observation.missing_negative_sources,
            missing_locations=observation.missing_negative_locations,
        )
