"""L1 binder for persistent goal-region geometry evidence."""

from __future__ import annotations

from collections import defaultdict
import math
from typing import Dict, List, Set, Tuple

import numpy as np
from scipy.ndimage import distance_transform_edt

from vlnce_baselines.control.spatial_semantics import SpatialSemanticsKernel

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    TerminalProximity,
    GoalRegionGeometryObservation,
    MapCell,
)
from .goal_region_projection import GoalRegionProjector


class GoalRegionGeometryBinder:
    """Project depth samples and retain per-episode region footprints."""

    producer_id = "goal_region_geometry_binder"

    def __init__(self) -> None:
        self.projector = GoalRegionProjector()
        self._footprints: Dict[Tuple[str, str], Set[MapCell]] = defaultdict(set)
        self._observation_ids: Dict[
            Tuple[str, str], List[str]
        ] = defaultdict(list)
        self._source_evidence_ids: Dict[
            Tuple[str, str], List[str]
        ] = defaultdict(list)
        self._source_image_hashes: Dict[
            Tuple[str, str], List[str]
        ] = defaultdict(list)

    @staticmethod
    def _distance_to_cell_area(agent_cell, footprint_cell) -> float:
        """Distance from an agent-cell center to the footprint cell square."""
        return SpatialSemanticsKernel.distance_to_cell_area(
            (agent_cell[0], agent_cell[1]),
            (footprint_cell.row, footprint_cell.column),
        )

    def reset_episode(self, episode_id: str) -> None:
        episode_id = str(episode_id)
        for key in tuple(self._footprints):
            if key[0] == episode_id:
                del self._footprints[key]
                self._observation_ids.pop(key, None)
                self._source_evidence_ids.pop(key, None)
                self._source_image_hashes.pop(key, None)

    def occupancy_status(
        self,
        *,
        episode_id: str,
        goal_region_label: str,
        current_agent_pose: Tuple[float, float, float],
        map_resolution_cm: int,
        map_shape: Tuple[int, int],
        traversable_cells=(),
        excluded_navigation_cells=(),
        agent_radius_m=0.0,
    ) -> dict:
        """Inspect current occupancy against retained evidence without mutation."""
        agent_cell_coordinates = SpatialSemanticsKernel.pose_to_grid_cell(
            current_agent_pose,
            map_resolution_cm=map_resolution_cm,
            map_shape=map_shape,
        )
        footprint = self._footprints[
            (str(episode_id), goal_region_label)
        ]
        if agent_cell_coordinates is None:
            return {
                "relation": "unknown",
                "classification": "invalid_pose",
                "reason": "agent_pose_invalid_or_outside_map",
                "agent_cell": None,
                "persistent_footprint_cell_count": len(footprint),
            }
        agent_cell = MapCell(*agent_cell_coordinates)
        agent_point = SpatialSemanticsKernel.pose_to_grid_point(
            current_agent_pose,
            map_resolution_cm=map_resolution_cm,
            map_shape=map_shape,
        )
        traversable = set(traversable_cells)
        navigation_traversable = traversable - set(excluded_navigation_cells)
        candidates = footprint & traversable
        navigation_candidates = footprint & navigation_traversable
        footprint_bounds = self._cell_bounds(footprint)
        nearest_footprint_distance_cells = (
            None
            if not footprint
            else min(
                math.hypot(
                    cell.row - agent_cell.row,
                    cell.column - agent_cell.column,
                )
                for cell in footprint
            )
        )
        nearest_footprint_boundary_distance_cells = (
            None
            if not footprint
            else min(
                self._distance_to_cell_area(agent_point, cell)
                for cell in footprint
            )
        )
        agent_radius_cells = SpatialSemanticsKernel.agent_radius_cells(
            agent_radius_m,
            map_resolution_cm=map_resolution_cm,
        )
        traversable_bounds = self._cell_bounds(traversable)
        traversable_in_footprint_bounds = (
            0
            if footprint_bounds is None
            else sum(
                footprint_bounds[0] <= cell.row <= footprint_bounds[1]
                and footprint_bounds[2] <= cell.column <= footprint_bounds[3]
                for cell in traversable
            )
        )
        nearest = (
            min(
                candidates,
                key=lambda cell: (
                    (cell.row - agent_cell.row) ** 2
                    + (cell.column - agent_cell.column) ** 2,
                    cell.row,
                    cell.column,
                ),
            )
            if candidates
            else None
        )
        navigation_nearest = (
            min(
                navigation_candidates,
                key=lambda cell: (
                    (cell.row - agent_cell.row) ** 2
                    + (cell.column - agent_cell.column) ** 2,
                    cell.row,
                    cell.column,
                ),
            )
            if navigation_candidates
            else None
        )
        approach = None
        approach_distance_cells = None
        approach_footprint_cell = None
        if (
            navigation_nearest is None
            and footprint
            and navigation_traversable
        ):
            distance_mask = np.ones(map_shape, dtype=bool)
            for cell in footprint:
                distance_mask[cell.row, cell.column] = False
            distances, nearest_indices = distance_transform_edt(
                distance_mask,
                return_indices=True,
            )
            approach = min(
                navigation_traversable,
                key=lambda cell: (
                    distances[cell.row, cell.column],
                    (cell.row - agent_cell.row) ** 2
                    + (cell.column - agent_cell.column) ** 2,
                    cell.row,
                    cell.column,
                ),
            )
            approach_distance_cells = float(
                distances[approach.row, approach.column]
            )
            approach_footprint_cell = MapCell(
                row=int(nearest_indices[0, approach.row, approach.column]),
                column=int(
                    nearest_indices[1, approach.row, approach.column]
                ),
            )
        navigation_cell = navigation_nearest or approach
        distance_cells = (
            None
            if nearest is None
            else math.hypot(
                nearest.row - agent_cell.row,
                nearest.column - agent_cell.column,
            )
        )
        diagnostics = {
            "nearest_traversable_footprint_cell": (
                None if nearest is None else (nearest.row, nearest.column)
            ),
            "nearest_traversable_footprint_distance_cells": distance_cells,
            "nearest_traversable_footprint_distance_m": (
                None
                if distance_cells is None
                else distance_cells * map_resolution_cm / 100.0
            ),
            # Navigation fallback only; it never changes occupancy relation.
            "nearest_terminal_navigation_cell": (
                None
                if navigation_cell is None
                else (navigation_cell.row, navigation_cell.column)
            ),
            "nearest_terminal_navigation_distance_cells": (
                0.0
                if navigation_nearest is not None
                else approach_distance_cells
            ),
            "nearest_footprint_cell_for_navigation": (
                None
                if approach_footprint_cell is None
                else (
                    approach_footprint_cell.row,
                    approach_footprint_cell.column,
                )
            ),
            "persistent_footprint_bounds": footprint_bounds,
            "traversable_bounds": traversable_bounds,
            "traversable_cell_count": len(traversable),
            "traversable_cells_in_footprint_bounds": (
                traversable_in_footprint_bounds
            ),
            "nearest_footprint_distance_cells": (
                nearest_footprint_distance_cells
            ),
            "nearest_footprint_boundary_distance_cells": (
                nearest_footprint_boundary_distance_cells
            ),
            "agent_radius_cells": agent_radius_cells,
        }
        center_inside = agent_cell in footprint
        body_overlaps = bool(
            nearest_footprint_boundary_distance_cells is not None
            and nearest_footprint_boundary_distance_cells
            <= agent_radius_cells
        )
        inside = center_inside or body_overlaps
        if center_inside:
            classification = "inside"
        elif body_overlaps:
            classification = "body_overlap"
        elif not footprint:
            classification = "no_footprint"
        elif (
            nearest_footprint_boundary_distance_cells is not None
            and nearest_footprint_boundary_distance_cells
            <= agent_radius_cells + 1.0
        ):
            classification = "near_boundary"
        elif navigation_cell is not None:
            classification = "approachable"
        else:
            classification = "unreachable"
        return {
            "relation": "supports" if inside else "unknown",
            "classification": classification,
            "reason": (
                "agent_cell_inside_persistent_footprint"
                if center_inside
                else "agent_body_overlaps_persistent_footprint"
                if body_overlaps
                else (
                    "no_persistent_footprint"
                    if not footprint
                    else "agent_cell_outside_persistent_footprint"
                )
            ),
            "agent_cell": (agent_cell.row, agent_cell.column),
            "persistent_footprint_cell_count": len(footprint),
            **diagnostics,
        }

    @staticmethod
    def _cell_bounds(cells):
        if not cells:
            return None
        rows = [cell.row for cell in cells]
        columns = [cell.column for cell in cells]
        return min(rows), max(rows), min(columns), max(columns)

    def bind(
        self,
        *,
        episode_id: str,
        step: int,
        sequence_start: int,
        observation: GoalRegionGeometryObservation,
    ) -> Tuple[EvidenceItem, EvidenceItem]:
        key = (str(episode_id), observation.goal_region_label)
        projected = {
            cell
            for sample in observation.depth_samples
            if (
                cell := self.projector.project_sample(sample, observation)
            ) is not None
        }
        polygon = self.projector.convex_hull(projected)
        if polygon:
            self._footprints[key].update(
                self.projector.rasterize(polygon)
            )
            if observation.observation_id not in self._observation_ids[key]:
                self._observation_ids[key].append(
                    observation.observation_id
                )
            if (
                observation.source_visual_evidence_id
                not in self._source_evidence_ids[key]
            ):
                self._source_evidence_ids[key].append(
                    observation.source_visual_evidence_id
                )
            if (
                observation.source_image_sha256
                not in self._source_image_hashes[key]
            ):
                self._source_image_hashes[key].append(
                    observation.source_image_sha256
                )
        footprint = self._footprints[key]
        agent_cell = self.projector.agent_cell(observation)
        agent_point = SpatialSemanticsKernel.pose_to_grid_point(
            observation.current_agent_pose,
            map_resolution_cm=observation.map_resolution_cm,
            map_shape=observation.map_shape,
        )

        if not footprint:
            reachability_relation = EvidenceRelation.UNKNOWN
            occupancy_relation = EvidenceRelation.UNKNOWN
            reachability_reason = "insufficient_noncollinear_projection"
            occupancy_reason = "insufficient_noncollinear_projection"
        else:
            traversable = set(observation.traversable_cells)
            agent_radius_cells = SpatialSemanticsKernel.agent_radius_cells(
                observation.agent_radius_m,
                map_resolution_cm=observation.map_resolution_cm,
            )
            nearest_footprint_distance_cells = (
                None
                if agent_cell is None
                else min(
                    math.hypot(
                        cell.row - agent_cell.row,
                        cell.column - agent_cell.column,
                    )
                    for cell in footprint
                )
            )
            nearest_footprint_boundary_distance_cells = (
                None
                if agent_cell is None
                else min(
                    self._distance_to_cell_area(agent_point, cell)
                    for cell in footprint
                )
            )
            if (
                nearest_footprint_boundary_distance_cells is not None
                and nearest_footprint_boundary_distance_cells
                <= agent_radius_cells
            ):
                occupancy_relation = EvidenceRelation.SUPPORTS
                occupancy_reason = (
                    "agent_cell_inside_persistent_footprint"
                    if nearest_footprint_distance_cells == 0
                    else "agent_body_overlaps_persistent_footprint"
                )
            else:
                occupancy_relation = EvidenceRelation.UNKNOWN
                occupancy_reason = (
                    "agent_cell_outside_persistent_footprint"
                )
            if footprint & traversable:
                reachability_relation = EvidenceRelation.SUPPORTS
                reachability_reason = (
                    "persistent_footprint_intersects_traversable_map"
                )
            elif occupancy_relation == EvidenceRelation.SUPPORTS:
                reachability_relation = EvidenceRelation.SUPPORTS
                reachability_reason = (
                    "agent_occupies_persistent_footprint"
                )
            else:
                reachability_relation = EvidenceRelation.CONFLICTS
                reachability_reason = (
                    "persistent_footprint_has_no_traversable_cell"
                )

        shared_observation = {
            "projected_cells": [
                (cell.row, cell.column) for cell in sorted(projected)
            ],
            "persistent_footprint_cells": [
                (cell.row, cell.column) for cell in sorted(footprint)
            ],
            "agent_cell": (
                None
                if agent_cell is None
                else (agent_cell.row, agent_cell.column)
            ),
            "observation_ids": tuple(self._observation_ids[key]),
            "source_visual_evidence_ids": tuple(
                self._source_evidence_ids[key]
            ),
            "source_image_sha256s": tuple(
                self._source_image_hashes[key]
            ),
            "map_resolution_cm": observation.map_resolution_cm,
            "agent_radius_m": observation.agent_radius_m,
            "nearest_footprint_distance_cells": (
                nearest_footprint_distance_cells
                if footprint
                else None
            ),
            "nearest_footprint_boundary_distance_cells": (
                nearest_footprint_boundary_distance_cells
                if footprint
                else None
            ),
        }
        provenance = {
            "producer": self.producer_id,
            "source_visual_evidence_id": (
                observation.source_visual_evidence_id
            ),
            "source_image_sha256": observation.source_image_sha256,
            "observation_id": observation.observation_id,
        }
        specifications = (
            (
                "goal_region_reachable",
                reachability_relation,
                reachability_reason,
            ),
            (
                "agent_in_goal_region",
                occupancy_relation,
                occupancy_reason,
            ),
        )
        items = []
        for offset, (predicate, relation, reason) in enumerate(specifications):
            is_occupancy = predicate == "agent_in_goal_region"
            items.append(
                EvidenceItem(
                    evidence_id=(
                        f"evidence:{episode_id}:{step}:"
                        f"goal_region_geometry:{sequence_start + offset}"
                    ),
                    episode_id=str(episode_id),
                    step=int(step),
                    node_id=f"node:{episode_id}:terminal_geometry",
                    source_modality=EvidenceModality.GEOMETRY,
                    evidence_level=EvidenceLevel.DERIVED,
                    producer=self.producer_id,
                    claim={
                        "subject": (
                            "agent"
                            if is_occupancy
                            else observation.goal_region_label
                        ),
                        "predicate": predicate,
                        "object": (
                            observation.goal_region_label
                            if is_occupancy
                            else f"episode:{episode_id}:step:{step}"
                        ),
                    },
                    relation=relation,
                    status=EvidenceStatus.PROVISIONAL,
                    observation={
                        **shared_observation,
                        "reason": reason,
                    },
                    provenance=provenance,
                )
            )
        boundary_distance_m = (
            None
            if shared_observation[
                "nearest_footprint_boundary_distance_cells"
            ] is None
            else shared_observation[
                "nearest_footprint_boundary_distance_cells"
            ] * observation.map_resolution_cm / 100.0
        )
        near_limit_m = observation.agent_radius_m + (
            observation.map_resolution_cm / 100.0
        )
        if occupancy_relation == EvidenceRelation.SUPPORTS or (
            boundary_distance_m is not None
            and boundary_distance_m <= near_limit_m
        ):
            proximity = TerminalProximity.NEAR
            proximity_relation = EvidenceRelation.SUPPORTS
            proximity_reason = "agent_within_terminal_boundary_margin"
            reliable = True
        elif (
            observation.reliable_far_threshold_m is not None
            and boundary_distance_m is not None
            and boundary_distance_m
            >= observation.reliable_far_threshold_m
        ):
            proximity = TerminalProximity.FAR
            proximity_relation = EvidenceRelation.SUPPORTS
            proximity_reason = "reliable_terminal_distance_exceeds_threshold"
            reliable = True
        else:
            proximity = TerminalProximity.UNKNOWN
            proximity_relation = EvidenceRelation.UNKNOWN
            proximity_reason = "terminal_proximity_not_resolved"
            reliable = False
        items.append(
            EvidenceItem(
                evidence_id=(
                    f"evidence:{episode_id}:{step}:"
                    f"goal_region_geometry:{sequence_start + 2}"
                ),
                episode_id=str(episode_id),
                step=int(step),
                node_id=f"node:{episode_id}:terminal_geometry",
                source_modality=EvidenceModality.GEOMETRY,
                evidence_level=EvidenceLevel.DERIVED,
                producer=self.producer_id,
                claim={
                    "subject": "agent",
                    "predicate": "proximity",
                    "object": observation.goal_region_label,
                },
                relation=proximity_relation,
                status=EvidenceStatus.PROVISIONAL,
                observation={
                    **shared_observation,
                    "proximity": proximity.value,
                    "reliable": reliable,
                    "reason": proximity_reason,
                    "distance_m": boundary_distance_m,
                    "near_limit_m": near_limit_m,
                    "far_threshold_m": (
                        observation.reliable_far_threshold_m
                    ),
                    "corrective_target": (
                        self.occupancy_status(
                            episode_id=str(episode_id),
                            goal_region_label=observation.goal_region_label,
                            current_agent_pose=(
                                observation.current_agent_pose
                            ),
                            map_resolution_cm=(
                                observation.map_resolution_cm
                            ),
                            map_shape=observation.map_shape,
                            traversable_cells=(
                                observation.traversable_cells
                            ),
                            agent_radius_m=observation.agent_radius_m,
                        ).get("nearest_terminal_navigation_cell")
                    ),
                },
                provenance=provenance,
            )
        )
        return tuple(items)
