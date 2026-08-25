"""Build a navigation policy context after landmark mismatch detection."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class LandmarkMismatchRecoveryActivation:
    landmark: str
    source: str
    location_id: str
    negative_evidence_count: int
    conflicting: bool = False

    def trace_metadata(self) -> Dict[str, Any]:
        return asdict(self)


class LandmarkMismatchRecovery:
    """De-emphasize an unreliable landmark without revealing ground truth."""

    def __init__(self, landmark: str) -> None:
        landmark = str(landmark).strip()
        if not landmark:
            raise ValueError("landmark must not be empty")
        self.landmark = landmark
        self.activation: Optional[LandmarkMismatchRecoveryActivation] = None

    @property
    def active(self) -> bool:
        return self.activation is not None

    def activate(
        self,
        source: str,
        location_id: Any,
        negative_evidence_count: int,
        *,
        conflicting: bool = False,
    ) -> bool:
        if self.active:
            return False
        self.activation = LandmarkMismatchRecoveryActivation(
            landmark=self.landmark,
            source=str(source),
            location_id=str(location_id),
            negative_evidence_count=int(negative_evidence_count),
            conflicting=bool(conflicting),
        )
        return True

    def prompt_context(self) -> str:
        if not self.active:
            return "No landmark mismatch has been confirmed."
        if self.activation.conflicting:
            return (
                f"Unresolved evidence conflict: independent observations "
                f"both support and contradict the expected landmark "
                f"'{self.landmark}'. Do not choose between those claims or "
                "stop from either one. Request clarification and use only "
                "the resulting canonical replacement objective."
            )
        return (
            f"Confirmed mismatch: the expected landmark '{self.landmark}' was "
            "not observed across independent models and viewpoints. Treat this "
            "landmark as unreliable. Do not keep searching solely for it and "
            "do not invent a visual substitute. Continue using only the "
            "remaining verified instruction constraints, scene geometry, and "
            "navigation progress. The unreliable landmark is not required for "
            "task completion."
        )


def create_landmark_mismatch_recovery(
    enabled: bool,
    injected_landmark: Optional[str],
) -> Optional[LandmarkMismatchRecovery]:
    if not enabled or not injected_landmark:
        return None
    return LandmarkMismatchRecovery(injected_landmark)
