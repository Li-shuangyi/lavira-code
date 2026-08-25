"""L2 orchestration of the four R4 terminal evidence producers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import numpy as np

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    EvidenceItem,
    GoalRegionGeometryObservation,
    MapCell,
)
from vlnce_baselines.evidence.envelope_builder import EvidenceEnvelopeBuilder
from vlnce_baselines.evidence.goal_region_depth_sampler import (
    GoalRegionDepthSampler,
)
from vlnce_baselines.evidence.terminal_perception_parser import (
    ParsedTerminalPerception,
)


@dataclass(frozen=True)
class TerminalEvidenceBundle:
    visual_items: Tuple[EvidenceItem, ...]
    geometry_items: Tuple[EvidenceItem, ...]
    continuity_item: Optional[EvidenceItem]
    aggregate_item: EvidenceItem
    depth_sample_count: int


class TerminalVerificationWorkflow:
    """Coordinate visual, geometry, continuity, and aggregate evidence."""

    def __init__(
        self,
        *,
        builder: EvidenceEnvelopeBuilder,
        depth_sampler: GoalRegionDepthSampler = None,
    ) -> None:
        self.builder = builder
        self.depth_sampler = depth_sampler or GoalRegionDepthSampler()

    def record_stop_evidence(
        self,
        *,
        episode_id: str,
        step: int,
        stop_decision: Dict[str, Any],
        parsed_perception: ParsedTerminalPerception,
        depth_image_m: np.ndarray,
        camera_intrinsics: CameraIntrinsics,
        camera_pose: Tuple[float, float, float],
        current_agent_pose: Tuple[float, float, float],
        map_resolution_cm: int,
        map_shape: Tuple[int, int],
        traversable_cells: Tuple[MapCell, ...],
        decision_context: Dict[str, Any],
        agent_radius_m: float = 0.0,
        reliable_far_threshold_m: Optional[float] = None,
    ) -> TerminalEvidenceBundle:
        visual_items = self.builder.record_visual_goal_region(
            observation=parsed_perception.visual_observation,
            episode_id=str(episode_id),
            step=int(step),
        )
        region_item = next(
            item
            for item in visual_items
            if item.claim.get("predicate") == "identified_in_image"
        )
        depth_samples = self.depth_sampler.sample(
            bbox=parsed_perception.goal_region_bbox_pixels,
            depth_image_m=depth_image_m,
        )
        geometry_items = self.builder.record_goal_region_geometry(
            observation=GoalRegionGeometryObservation(
                observation_id=f"terminal-view:{episode_id}:{step}",
                goal_region_label=(
                    parsed_perception.visual_observation.goal_region_label
                ),
                source_visual_evidence_id=region_item.evidence_id,
                source_image_sha256=(
                    parsed_perception
                    .visual_observation.source_image_sha256
                ),
                depth_samples=depth_samples,
                camera_intrinsics=camera_intrinsics,
                camera_pose=camera_pose,
                current_agent_pose=current_agent_pose,
                map_resolution_cm=int(map_resolution_cm),
                map_shape=map_shape,
                traversable_cells=traversable_cells,
                agent_radius_m=float(agent_radius_m),
                reliable_far_threshold_m=reliable_far_threshold_m,
            ),
            episode_id=str(episode_id),
            step=int(step),
        )
        continuity_item = (
            self.builder.record_terminal_continuity_for_stop(
                decision=stop_decision,
                episode_id=str(episode_id),
                step=int(step),
                decision_context=decision_context,
            )
        )
        aggregate = self.builder.record_terminal_evidence_aggregate(
            episode_id=str(episode_id),
            step=int(step),
            goal_region_label=(
                parsed_perception.visual_observation.goal_region_label
            ),
        )
        return TerminalEvidenceBundle(
            visual_items=visual_items,
            geometry_items=geometry_items,
            continuity_item=continuity_item,
            aggregate_item=aggregate,
            depth_sample_count=len(depth_samples),
        )
