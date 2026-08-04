"""L1 binder for persistent goal-region geometry evidence."""

from __future__ import annotations

from collections import defaultdict
import math
from typing import Dict, List, Set, Tuple

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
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
    ) -> dict:
        """Inspect current occupancy against retained evidence without mutation."""
        if map_resolution_cm <= 0:
            raise ValueError("map resolution must be positive")
        if len(current_agent_pose) != 3 or not all(
            math.isfinite(value) for value in current_agent_pose
        ):
            raise ValueError("agent pose must contain three finite values")
        scale = 100.0 / map_resolution_cm
        agent_cell = MapCell(
            row=int(current_agent_pose[1] * scale),
            column=int(current_agent_pose[0] * scale),
        )
        footprint = self._footprints[
            (str(episode_id), goal_region_label)
        ]
        traversable = set(traversable_cells)
        candidates = footprint & traversable
        footprint_bounds = self._cell_bounds(footprint)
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
            "persistent_footprint_bounds": footprint_bounds,
            "traversable_bounds": traversable_bounds,
            "traversable_cell_count": len(traversable),
            "traversable_cells_in_footprint_bounds": (
                traversable_in_footprint_bounds
            ),
        }
        if (
            agent_cell.row >= map_shape[0]
            or agent_cell.column >= map_shape[1]
        ):
            return {
                "relation": "unknown",
                "reason": "agent_cell_outside_map",
                "agent_cell": None,
                "persistent_footprint_cell_count": len(
                    footprint
                ),
                **diagnostics,
            }
        inside = agent_cell in footprint
        return {
            "relation": "supports" if inside else "unknown",
            "reason": (
                "agent_cell_inside_persistent_footprint"
                if inside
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

        if not footprint:
            reachability_relation = EvidenceRelation.UNKNOWN
            occupancy_relation = EvidenceRelation.UNKNOWN
            reachability_reason = "insufficient_noncollinear_projection"
            occupancy_reason = "insufficient_noncollinear_projection"
        else:
            traversable = set(observation.traversable_cells)
            if footprint & traversable:
                reachability_relation = EvidenceRelation.SUPPORTS
                reachability_reason = (
                    "persistent_footprint_intersects_traversable_map"
                )
            else:
                reachability_relation = EvidenceRelation.CONFLICTS
                reachability_reason = (
                    "persistent_footprint_has_no_traversable_cell"
                )
            if agent_cell is not None and agent_cell in footprint:
                occupancy_relation = EvidenceRelation.SUPPORTS
                occupancy_reason = "agent_cell_inside_persistent_footprint"
            else:
                occupancy_relation = EvidenceRelation.UNKNOWN
                occupancy_reason = (
                    "agent_cell_outside_persistent_footprint"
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
        return tuple(items)
