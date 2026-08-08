import math
from typing import Optional, Sequence, Tuple


GridCell = Tuple[int, int]
GridPoint = Tuple[float, float]


class SpatialSemanticsKernel:
    """Canonical metric-pose, map-cell, footprint, and motion semantics."""

    @staticmethod
    def pose_to_grid_cell(
        pose: Sequence[float],
        *,
        map_resolution_cm: int,
        map_shape: Tuple[int, int],
    ) -> Optional[GridCell]:
        point = SpatialSemanticsKernel.pose_to_grid_point(
            pose,
            map_resolution_cm=map_resolution_cm,
            map_shape=map_shape,
        )
        if point is None:
            return None
        row, column = map(int, point)
        return row, column

    @staticmethod
    def pose_to_grid_point(
        pose: Sequence[float],
        *,
        map_resolution_cm: int,
        map_shape: Tuple[int, int],
    ) -> Optional[GridPoint]:
        if map_resolution_cm <= 0 or len(map_shape) != 2:
            raise ValueError("map geometry must be positive and two-dimensional")
        if pose is None or len(pose) != 3:
            return None
        values = tuple(float(value) for value in pose)
        if not all(math.isfinite(value) for value in values):
            return None
        scale = 100.0 / map_resolution_cm
        row = values[1] * scale
        column = values[0] * scale
        if (
            row < 0
            or column < 0
            or row >= int(map_shape[0])
            or column >= int(map_shape[1])
        ):
            return None
        return row, column

    @staticmethod
    def distance_to_cell_area(
        agent_cell: GridPoint,
        footprint_cell: GridCell,
    ) -> float:
        row_gap = max(abs(agent_cell[0] - footprint_cell[0]) - 0.5, 0.0)
        column_gap = max(
            abs(agent_cell[1] - footprint_cell[1]) - 0.5,
            0.0,
        )
        return math.hypot(row_gap, column_gap)

    @staticmethod
    def agent_radius_cells(
        agent_radius_m: float,
        *,
        map_resolution_cm: int,
    ) -> float:
        if map_resolution_cm <= 0:
            raise ValueError("map resolution must be positive")
        if not math.isfinite(agent_radius_m) or agent_radius_m < 0:
            raise ValueError("agent radius must be finite and nonnegative")
        return float(agent_radius_m) * 100.0 / map_resolution_cm

    @classmethod
    def navigation_target_reached(
        cls,
        agent_cell: GridCell,
        target_cell: GridCell,
        *,
        precision_navigation: bool,
        normal_threshold_cells: float,
    ) -> bool:
        threshold = (
            0.0
            if precision_navigation
            else float(normal_threshold_cells)
        )
        if not math.isfinite(threshold) or threshold < 0:
            raise ValueError("navigation arrival threshold must be nonnegative")
        return math.hypot(
            int(target_cell[0]) - int(agent_cell[0]),
            int(target_cell[1]) - int(agent_cell[1]),
        ) <= threshold

    @staticmethod
    def translation_observed(
        sensor_pose: Optional[Sequence[float]],
        *,
        minimum_translation_m: float = 1e-6,
    ) -> Optional[bool]:
        if sensor_pose is None or len(sensor_pose) < 2:
            return None
        x, y = float(sensor_pose[0]), float(sensor_pose[1])
        if not math.isfinite(x) or not math.isfinite(y):
            return None
        return math.hypot(x, y) > float(minimum_translation_m)
