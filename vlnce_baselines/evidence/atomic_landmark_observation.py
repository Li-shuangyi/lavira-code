"""Navigation-free landmark observation contract."""

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from .contracts import NormalizedBoundingBox


class AtomicLandmarkObservationError(ValueError):
    pass


@dataclass(frozen=True)
class AtomicLandmarkObservation:
    visibility: str
    unknown_reason: Optional[str]
    reasoning: str
    landmark_bbox: Optional[NormalizedBoundingBox] = None
    source_image_sha256: Optional[str] = None
    positive_semantically_verified: bool = False
    positive_verification_status: Optional[str] = None
    crop_image_sha256: Optional[str] = None

    @property
    def determinate(self) -> bool:
        return self.visibility in {"observed", "not_observed"}

    @property
    def positive_grounded(self) -> bool:
        return (
            self.visibility == "observed"
            and self.landmark_bbox is not None
            and bool(self.source_image_sha256)
            and self.positive_semantically_verified
        )


def parse_atomic_landmark_grounding(
    payload: Mapping[str, Any],
    *,
    expected_landmark: str,
) -> Optional[NormalizedBoundingBox]:
    """Return a strict same-frame bbox, or None when the claim is withdrawn."""
    if not isinstance(payload, Mapping):
        raise AtomicLandmarkObservationError(
            "atomic landmark grounding must be an object"
        )
    allowed = {"landmark_label", "landmark_bbox_2d"}
    unknown_fields = set(payload) - allowed
    if unknown_fields:
        raise AtomicLandmarkObservationError(
            f"atomic landmark grounding cannot contain fields: {sorted(unknown_fields)}"
        )
    bbox = payload.get("landmark_bbox_2d")
    label = payload.get("landmark_label")
    if bbox is None:
        return None
    if str(label).strip().casefold() != str(expected_landmark).strip().casefold():
        raise AtomicLandmarkObservationError(
            "atomic landmark grounding label does not match expected landmark"
        )
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise AtomicLandmarkObservationError(
            "atomic landmark grounding requires four bbox coordinates"
        )
    if any(isinstance(value, bool) or not isinstance(value, int) for value in bbox):
        raise AtomicLandmarkObservationError(
            "atomic landmark grounding bbox coordinates must be integers"
        )
    try:
        return NormalizedBoundingBox(*bbox)
    except (TypeError, ValueError) as error:
        raise AtomicLandmarkObservationError(
            "invalid atomic landmark grounding bbox"
        ) from error


def parse_atomic_landmark_observation(
    payload: Mapping[str, Any],
) -> AtomicLandmarkObservation:
    allowed = {"visibility", "unknown_reason", "reasoning"}
    unknown_fields = set(payload) - allowed
    if unknown_fields:
        raise AtomicLandmarkObservationError(
            f"atomic visual observation cannot contain fields: {sorted(unknown_fields)}"
        )
    visibility = str(payload.get("visibility", "")).strip().lower()
    if visibility not in {
        "observed", "not_observed", "unknown"
    }:
        raise AtomicLandmarkObservationError("invalid atomic visibility")
    reason = payload.get("unknown_reason")
    reason = None if reason is None else str(reason).strip().lower()
    if visibility == "unknown":
        if reason not in {"not_testable", "ambiguous", "parse_failure"}:
            raise AtomicLandmarkObservationError(
                "unknown atomic observation requires a typed reason"
            )
    elif reason not in {None, "", "null"}:
        raise AtomicLandmarkObservationError(
            "determinate atomic observation cannot have an unknown reason"
        )
    return AtomicLandmarkObservation(
        visibility=visibility,
        unknown_reason=reason if visibility == "unknown" else None,
        reasoning=str(payload.get("reasoning", "")).strip(),
    )
