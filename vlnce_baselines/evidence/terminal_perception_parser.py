"""L1 parser for the optional VA terminal-perception payload."""

from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from typing import Any, Dict, Optional, Tuple

from .contracts import (
    NormalizedBoundingBox,
    VisualGoalRegionObservation,
)


@dataclass(frozen=True)
class ParsedTerminalPerception:
    visual_observation: VisualGoalRegionObservation
    goal_region_bbox_pixels: Tuple[int, int, int, int]


def canonicalize_terminal_stop_target(
    decision: Dict[str, Any],
) -> Dict[str, Any]:
    """Project the redundant STOP target from its canonical evidence label."""
    normalized = deepcopy(decision)
    if str(normalized.get("action", "")).upper() != "STOP":
        return normalized
    payload = normalized.get("terminal_evidence")
    if isinstance(payload, dict):
        label = payload.get("goal_region_label")
        if isinstance(label, str) and label.strip():
            normalized["target"] = label.strip()
    return normalized


def terminal_stop_target_matches_goal_region(decision: Dict[str, Any]) -> bool:
    """Require every STOP target to name its declared goal region exactly."""
    if str(decision.get("action", "")).upper() != "STOP":
        return True
    payload = decision.get("terminal_evidence")
    return (
        isinstance(payload, dict)
        and decision.get("target") == payload.get("goal_region_label")
    )


def terminal_stop_payload_contract_error(
    decision: Dict[str, Any],
    *,
    image_width: int,
    image_height: int,
) -> Optional[str]:
    """Return the strict STOP payload error without authorizing STOP."""
    if str(decision.get("action", "")).upper() != "STOP":
        return None
    try:
        TerminalPerceptionParser().parse(
            payload=decision.get("terminal_evidence"),
            image_width=image_width,
            image_height=image_height,
            source_image_sha256="preflight-only",
        )
    except (TypeError, ValueError) as error:
        return str(error)
    if not terminal_stop_target_matches_goal_region(decision):
        return (
            "STOP target must exactly equal "
            "terminal_evidence.goal_region_label"
        )
    return None


class TerminalPerceptionParser:
    """Parse strict normalized terminal fields without inferred defaults."""

    @staticmethod
    def _boolean(payload: Dict[str, Any], key: str) -> bool:
        value = payload.get(key)
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be boolean")
        return value

    @staticmethod
    def _bbox(
        payload: Dict[str, Any],
        key: str,
        *,
        visible: bool,
    ) -> Optional[NormalizedBoundingBox]:
        value = payload.get(key)
        if value is None:
            if visible:
                raise ValueError(f"{key} is required when visible")
            return None
        if (
            not isinstance(value, (list, tuple))
            or len(value) != 4
        ):
            raise ValueError(f"{key} must contain four coordinates")
        return NormalizedBoundingBox(*value)

    @staticmethod
    def _label(payload: Dict[str, Any], key: str) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be a nonempty string")
        return value.strip()

    @staticmethod
    def _to_pixels(
        bbox: NormalizedBoundingBox,
        *,
        image_width: int,
        image_height: int,
    ) -> Tuple[int, int, int, int]:
        if image_width <= 0 or image_height <= 0:
            raise ValueError("image dimensions must be positive")
        x1 = int(round(bbox.x1 * image_width / 1000.0))
        y1 = int(round(bbox.y1 * image_height / 1000.0))
        x2 = int(round(bbox.x2 * image_width / 1000.0))
        y2 = int(round(bbox.y2 * image_height / 1000.0))
        x1 = max(0, min(x1, image_width - 1))
        y1 = max(0, min(y1, image_height - 1))
        x2 = max(x1 + 1, min(x2, image_width))
        y2 = max(y1 + 1, min(y2, image_height))
        return (x1, y1, x2, y2)

    def parse(
        self,
        *,
        payload: Dict[str, Any],
        image_width: int,
        image_height: int,
        source_image_sha256: str,
    ) -> ParsedTerminalPerception:
        if not isinstance(payload, dict):
            raise ValueError("terminal perception payload must be an object")
        landmark_visible = self._boolean(payload, "landmark_visible")
        goal_region_visible = self._boolean(
            payload,
            "goal_region_visible",
        )
        occupancy = self._boolean(
            payload,
            "image_alone_proves_agent_in_goal_region",
        )
        landmark_bbox = self._bbox(
            payload,
            "landmark_bbox_2d",
            visible=landmark_visible,
        )
        goal_region_bbox = self._bbox(
            payload,
            "goal_region_bbox_2d",
            visible=goal_region_visible,
        )
        if goal_region_bbox is None:
            raise ValueError("visible goal region is required for geometry")
        landmark_label = self._label(payload, "landmark_label")
        goal_region_label = self._label(payload, "goal_region_label")
        if landmark_label.casefold() == goal_region_label.casefold():
            raise ValueError(
                "goal region must be a navigable standing surface distinct "
                "from the landmark"
            )
        if (
            landmark_bbox is not None
            and landmark_bbox.to_tuple() == goal_region_bbox.to_tuple()
        ):
            raise ValueError(
                "goal-region bbox must not duplicate the landmark bbox"
            )
        visual = VisualGoalRegionObservation(
            landmark_label=landmark_label,
            landmark_visible=landmark_visible,
            landmark_bbox=landmark_bbox,
            goal_region_label=goal_region_label,
            goal_region_visible=goal_region_visible,
            goal_region_bbox=goal_region_bbox,
            image_alone_proves_agent_in_goal_region=occupancy,
            source_image_sha256=str(source_image_sha256),
        )
        return ParsedTerminalPerception(
            visual_observation=visual,
            goal_region_bbox_pixels=self._to_pixels(
                goal_region_bbox,
                image_width=image_width,
                image_height=image_height,
            ),
        )
