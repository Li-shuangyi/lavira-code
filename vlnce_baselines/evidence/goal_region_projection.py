"""L1 metric projection and footprint construction for goal regions."""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Set

from .contracts import (
    DepthSample,
    GoalRegionGeometryObservation,
    MapCell,
)


class GoalRegionProjector:
    """Convert sampled image depths into a rasterized map polygon."""

    @staticmethod
    def project_sample(
        sample: DepthSample,
        observation: GoalRegionGeometryObservation,
    ) -> Optional[MapCell]:
        intrinsics = observation.camera_intrinsics
        local_x = (
            (sample.pixel_x - intrinsics.cx)
            * sample.depth_m
            / intrinsics.fx
        )
        heading = math.radians(observation.camera_pose[2])
        world_x = (
            observation.camera_pose[0]
            + sample.depth_m * math.cos(heading)
            + local_x * math.sin(heading)
        )
        world_y = (
            observation.camera_pose[1]
            + sample.depth_m * math.sin(heading)
            - local_x * math.cos(heading)
        )
        scale = 100.0 / observation.map_resolution_cm
        cell = MapCell(
            row=int(world_y * scale),
            column=int(world_x * scale),
        )
        if (
            cell.row >= observation.map_shape[0]
            or cell.column >= observation.map_shape[1]
        ):
            return None
        return cell

    @staticmethod
    def _cross(origin: MapCell, a: MapCell, b: MapCell) -> int:
        return (
            (a.column - origin.column) * (b.row - origin.row)
            - (a.row - origin.row) * (b.column - origin.column)
        )

    @classmethod
    def convex_hull(cls, cells: Iterable[MapCell]) -> List[MapCell]:
        points = sorted(set(cells), key=lambda cell: (cell.column, cell.row))
        if len(points) < 3:
            return []
        lower: List[MapCell] = []
        for point in points:
            while (
                len(lower) >= 2
                and cls._cross(lower[-2], lower[-1], point) <= 0
            ):
                lower.pop()
            lower.append(point)
        upper: List[MapCell] = []
        for point in reversed(points):
            while (
                len(upper) >= 2
                and cls._cross(upper[-2], upper[-1], point) <= 0
            ):
                upper.pop()
            upper.append(point)
        hull = lower[:-1] + upper[:-1]
        return hull if len(hull) >= 3 else []

    @staticmethod
    def _on_segment(point: MapCell, a: MapCell, b: MapCell) -> bool:
        cross = (
            (point.column - a.column) * (b.row - a.row)
            - (point.row - a.row) * (b.column - a.column)
        )
        return (
            cross == 0
            and min(a.row, b.row) <= point.row <= max(a.row, b.row)
            and min(a.column, b.column)
            <= point.column
            <= max(a.column, b.column)
        )

    @classmethod
    def contains(cls, point: MapCell, polygon: List[MapCell]) -> bool:
        inside = False
        previous = polygon[-1]
        for current in polygon:
            if cls._on_segment(point, previous, current):
                return True
            if (current.row > point.row) != (previous.row > point.row):
                intersection = (
                    (previous.column - current.column)
                    * (point.row - current.row)
                    / (previous.row - current.row)
                    + current.column
                )
                if point.column < intersection:
                    inside = not inside
            previous = current
        return inside

    @classmethod
    def rasterize(cls, polygon: List[MapCell]) -> Set[MapCell]:
        rows = range(
            min(cell.row for cell in polygon),
            max(cell.row for cell in polygon) + 1,
        )
        columns = range(
            min(cell.column for cell in polygon),
            max(cell.column for cell in polygon) + 1,
        )
        return {
            MapCell(row=row, column=column)
            for row in rows
            for column in columns
            if cls.contains(MapCell(row=row, column=column), polygon)
        }

    @staticmethod
    def agent_cell(
        observation: GoalRegionGeometryObservation,
    ) -> Optional[MapCell]:
        scale = 100.0 / observation.map_resolution_cm
        cell = MapCell(
            row=int(observation.current_agent_pose[1] * scale),
            column=int(observation.current_agent_pose[0] * scale),
        )
        if (
            cell.row >= observation.map_shape[0]
            or cell.column >= observation.map_shape[1]
        ):
            return None
        return cell
