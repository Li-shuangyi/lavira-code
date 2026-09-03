"""Fuse multi-source evidence that an injected landmark is not observed."""

from dataclasses import asdict, dataclass, replace
from enum import Enum
from typing import Any, Dict, Iterable, Mapping, Optional, Set, Tuple


def _valid_positive_grounding(
    grounding: Optional[Mapping[str, Any]], landmark: str
) -> bool:
    if not isinstance(grounding, Mapping):
        return False
    if str(grounding.get("landmark_label", "")).strip().casefold() != landmark.casefold():
        return False
    if grounding.get("positive_semantically_verified") is not True:
        return False
    bbox = grounding.get("landmark_bbox_2d")
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return False
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in bbox):
        return False
    x1, y1, x2, y2 = bbox
    if not (x1 < x2 and y1 < y2):
        return False
    image_sha = str(grounding.get("source_image_sha256", ""))
    return len(image_sha) == 64 and all(
        character in "0123456789abcdef" for character in image_sha.lower()
    )


class LandmarkVisibility(str, Enum):
    OBSERVED = "observed"
    NOT_OBSERVED = "not_observed"
    UNKNOWN = "unknown"

    @classmethod
    def parse(cls, value: Any) -> "LandmarkVisibility":
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return cls.UNKNOWN


EvidenceKey = Tuple[str, str]


@dataclass(frozen=True)
class LandmarkObservation:
    landmark: str
    source: str
    location_id: str
    visibility: LandmarkVisibility
    negative_evidence_count: int
    negative_sources: Tuple[str, ...]
    negative_locations: Tuple[str, ...]
    positive_evidence_count: int
    positive_sources: Tuple[str, ...]
    positive_locations: Tuple[str, ...]
    evidence_threshold: int
    required_sources: int
    required_locations: int
    positive_confirmation_threshold: int
    positive_grounded: bool
    negative_quorum_met: bool
    positive_quorum_met: bool
    conflicting: bool
    newly_conflicting: bool
    verification_needed: bool
    missing_negative_observations: int
    missing_negative_sources: int
    missing_negative_locations: int
    detected: bool
    newly_detected: bool
    newly_cleared: bool
    episode_detected: bool
    positive_grounding: Optional[Mapping[str, Any]] = None

    def trace_metadata(self) -> Dict[str, Any]:
        value = asdict(self)
        value["visibility"] = self.visibility.value
        return value


class LandmarkNotObservedDetector:
    """Fuse independent negative and positive landmark observations."""

    def __init__(
        self,
        landmark: str,
        threshold: int = 3,
        required_sources: int = 2,
        required_locations: int = 2,
        positive_confirmation_threshold: int = 3,
    ) -> None:
        landmark = str(landmark).strip()
        if not landmark:
            raise ValueError("landmark must not be empty")
        for name, value in (
            ("threshold", threshold),
            ("required_sources", required_sources),
            ("required_locations", required_locations),
            ("positive_confirmation_threshold", positive_confirmation_threshold),
        ):
            if value < 1:
                raise ValueError(f"{name} must be at least 1")

        self.landmark = landmark
        self.threshold = int(threshold)
        self.required_sources = int(required_sources)
        self.required_locations = int(required_locations)
        self.positive_confirmation_threshold = int(
            positive_confirmation_threshold
        )
        self.negative_evidence: Set[EvidenceKey] = set()
        self.positive_evidence: Set[EvidenceKey] = set()
        self.detected = False
        self.conflicting = False
        self.episode_detected = False
        self.last_observation: Optional[LandmarkObservation] = None

    @staticmethod
    def _diversity(evidence: Set[EvidenceKey]) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
        sources = tuple(sorted({source for source, _ in evidence}))
        locations = tuple(sorted({location for _, location in evidence}))
        return sources, locations

    def _negative_quorum(self) -> bool:
        sources, locations = self._diversity(self.negative_evidence)
        return (
            len(self.negative_evidence) >= self.threshold
            and len(sources) >= self.required_sources
            and len(locations) >= self.required_locations
        )

    def _positive_quorum(self) -> bool:
        _, locations = self._diversity(self.positive_evidence)
        return (
            len(self.positive_evidence) >= self.positive_confirmation_threshold
            and len(locations) >= self.required_locations
        )

    def observe(
        self,
        visibility: Any,
        source: str = "vision_frame",
        location_id: Any = "unknown",
        *,
        positive_grounded: bool = False,
        positive_grounding: Optional[Mapping[str, Any]] = None,
    ) -> LandmarkObservation:
        parsed_visibility = LandmarkVisibility.parse(visibility)
        evidence_key = (str(source), str(location_id))
        previously_detected = self.detected
        previously_conflicting = self.conflicting
        authoritative_positive = bool(
            parsed_visibility is LandmarkVisibility.OBSERVED
            and positive_grounded
            and _valid_positive_grounding(positive_grounding, self.landmark)
        )

        if parsed_visibility is LandmarkVisibility.NOT_OBSERVED:
            self.negative_evidence.add(evidence_key)
        elif (
            parsed_visibility is LandmarkVisibility.OBSERVED
            and authoritative_positive
        ):
            self.positive_evidence.add(evidence_key)

        negative_quorum_met = self._negative_quorum()
        positive_quorum_met = self._positive_quorum()
        conflicting = negative_quorum_met and positive_quorum_met
        self.conflicting = conflicting
        self.detected = negative_quorum_met and not positive_quorum_met
        newly_cleared = previously_detected and not self.detected
        if self.detected:
            self.episode_detected = True

        negative_sources, negative_locations = self._diversity(
            self.negative_evidence
        )
        positive_sources, positive_locations = self._diversity(
            self.positive_evidence
        )
        missing_negative_observations = max(
            0, self.threshold - len(self.negative_evidence)
        )
        missing_negative_sources = max(
            0, self.required_sources - len(negative_sources)
        )
        missing_negative_locations = max(
            0, self.required_locations - len(negative_locations)
        )
        observation = LandmarkObservation(
            landmark=self.landmark,
            source=evidence_key[0],
            location_id=evidence_key[1],
            visibility=parsed_visibility,
            negative_evidence_count=len(self.negative_evidence),
            negative_sources=negative_sources,
            negative_locations=negative_locations,
            positive_evidence_count=len(self.positive_evidence),
            positive_sources=positive_sources,
            positive_locations=positive_locations,
            evidence_threshold=self.threshold,
            required_sources=self.required_sources,
            required_locations=self.required_locations,
            positive_confirmation_threshold=self.positive_confirmation_threshold,
            positive_grounded=authoritative_positive,
            negative_quorum_met=negative_quorum_met,
            positive_quorum_met=positive_quorum_met,
            conflicting=conflicting,
            newly_conflicting=(
                conflicting and not previously_conflicting
            ),
            verification_needed=(
                conflicting
                or (
                    not self.episode_detected
                    and bool(self.negative_evidence)
                )
            ),
            missing_negative_observations=missing_negative_observations,
            missing_negative_sources=missing_negative_sources,
            missing_negative_locations=missing_negative_locations,
            detected=self.detected,
            newly_detected=self.detected and not previously_detected,
            newly_cleared=newly_cleared,
            episode_detected=self.episode_detected,
            positive_grounding=(
                dict(positive_grounding)
                if authoritative_positive
                else None
            ),
        )
        self.last_observation = observation
        return observation

    def authorize_from_belief(self) -> LandmarkObservation:
        """Expose one recovery edge without changing the frozen quorum history."""
        if self.last_observation is None or not self.negative_evidence:
            raise RuntimeError("belief authorization requires negative evidence")
        if self.episode_detected:
            return replace(self.last_observation, newly_detected=False)
        self.detected = True
        self.episode_detected = True
        observation = replace(
            self.last_observation,
            detected=True,
            newly_detected=True,
            episode_detected=True,
            verification_needed=False,
        )
        self.last_observation = observation
        return observation


def create_landmark_not_observed_detector(
    enabled: bool,
    injected_landmark: Optional[str],
    threshold: int,
    required_sources: int = 2,
    required_locations: int = 2,
    positive_confirmation_threshold: int = 3,
) -> Optional[LandmarkNotObservedDetector]:
    if not enabled or not injected_landmark:
        return None
    return LandmarkNotObservedDetector(
        injected_landmark,
        threshold,
        required_sources,
        required_locations,
        positive_confirmation_threshold,
    )


def landmark_observation_is_relevant(
    todo_items: Optional[Iterable[Mapping[str, Any]]],
    landmark: str,
    *,
    require_immediate_predecessor: bool = False,
    allow_completed_target: bool = False,
) -> bool:
    """Require pending target work and observable progress along its route."""
    if not todo_items:
        return False

    normalized_landmark = str(landmark).strip().lower()
    items = list(todo_items)
    target_indexes = [
        index
        for index, item in enumerate(items)
        if normalized_landmark in str(item.get("content", "")).lower()
    ]
    if len(target_indexes) != 1:
        return False

    target_index = target_indexes[0]
    prior_items = items[:target_index]
    route_progressed = any(
        item.get("status") == "completed" for item in prior_items
    )
    if require_immediate_predecessor and prior_items:
        route_progressed = prior_items[-1].get("status") == "completed"
    return (
        allow_completed_target
        or items[target_index].get("status") != "completed"
    ) and (
        target_index == 0
        or route_progressed
    )


def landmark_observation_has_treatment_authority(
    relevant: bool, decision: Mapping[str, Any]
) -> bool:
    """Normal-derived replay outputs cannot testify about injected landmarks."""
    return bool(relevant) and "_decision_replay" not in decision
