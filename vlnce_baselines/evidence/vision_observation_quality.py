"""Classify indeterminate vision evidence without inventing observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Mapping, Optional


class VisionUnknownReason(str, Enum):
    PARSE_FAILURE = "parse_failure"
    NOT_TESTABLE = "not_testable"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class VisionObservationQuality:
    visibility: str
    unknown_reason: Optional[str]
    determinate: bool
    consecutive_indeterminate: int
    requires_new_viewpoint: bool
    source_unavailable: bool
    newly_source_unavailable: bool

    def trace_metadata(self) -> dict:
        return asdict(self)


def vision_unknown_contract_error(
    decision: Mapping[str, Any], *, expected_landmark: Optional[str]
) -> Optional[str]:
    """Require an auditable reason whenever an active visual test is unknown."""
    if not expected_landmark:
        return None
    visibility = str(
        decision.get("expected_landmark_visibility", "unknown")
    ).strip().lower()
    if visibility not in {"observed", "not_observed", "unknown"}:
        return "expected_landmark_visibility must be observed, not_observed, or unknown"
    if visibility != "unknown":
        return None
    reason = str(decision.get("expected_landmark_unknown_reason", "")).strip().lower()
    if reason not in {
        VisionUnknownReason.NOT_TESTABLE.value,
        VisionUnknownReason.AMBIGUOUS.value,
    }:
        return "unknown vision result requires not_testable or ambiguous reason"
    return None


class VisionObservationQualityTracker:
    """Track bounded visual indeterminacy; never convert it into evidence."""

    def __init__(self, max_consecutive_indeterminate: int = 3) -> None:
        if max_consecutive_indeterminate < 1:
            raise ValueError("max_consecutive_indeterminate must be at least 1")
        self.max_consecutive_indeterminate = int(max_consecutive_indeterminate)
        self.consecutive_indeterminate = 0
        self.source_unavailable = False
        self.last_quality: Optional[VisionObservationQuality] = None

    def observe(self, decision: Mapping[str, Any]) -> VisionObservationQuality:
        visibility = str(
            decision.get("expected_landmark_visibility", "unknown")
        ).strip().lower()
        determinate = visibility in {"observed", "not_observed"}
        reason = None
        if determinate:
            self.consecutive_indeterminate = 0
            self.source_unavailable = False
        else:
            visibility = "unknown"
            reason = str(
                decision.get("expected_landmark_unknown_reason", "parse_failure")
            ).strip().lower()
            if reason not in {item.value for item in VisionUnknownReason}:
                reason = VisionUnknownReason.PARSE_FAILURE.value
            self.consecutive_indeterminate += 1
        unavailable = (
            not determinate
            and self.consecutive_indeterminate
            >= self.max_consecutive_indeterminate
        )
        newly_unavailable = unavailable and not self.source_unavailable
        self.source_unavailable = unavailable
        quality = VisionObservationQuality(
            visibility=visibility,
            unknown_reason=reason,
            determinate=determinate,
            consecutive_indeterminate=self.consecutive_indeterminate,
            requires_new_viewpoint=(
                reason
                in {
                    VisionUnknownReason.NOT_TESTABLE.value,
                    VisionUnknownReason.AMBIGUOUS.value,
                    VisionUnknownReason.PARSE_FAILURE.value,
                }
            ),
            source_unavailable=unavailable,
            newly_source_unavailable=newly_unavailable,
        )
        self.last_quality = quality
        return quality

    def prompt_context(self) -> Optional[str]:
        quality = self.last_quality
        if quality is None or quality.determinate:
            return None
        reason_action = {
            VisionUnknownReason.PARSE_FAILURE.value: (
                "the previous visual response remained structurally invalid after one repair"
            ),
            VisionUnknownReason.NOT_TESTABLE.value: (
                "the previous image could not test landmark presence"
            ),
            VisionUnknownReason.AMBIGUOUS.value: (
                "the previous image contained an identity-ambiguous candidate"
            ),
        }[quality.unknown_reason]
        unavailable = (
            " The vision source is currently marked unavailable; do not treat "
            "that state as negative evidence."
            if quality.source_unavailable
            else ""
        )
        return (
            f"Vision landmark verification remains indeterminate because {reason_action}. "
            "Choose an ordinary navigation target that yields a materially different "
            "orientation or location before the next visual assessment."
            f"{unavailable}"
        )
