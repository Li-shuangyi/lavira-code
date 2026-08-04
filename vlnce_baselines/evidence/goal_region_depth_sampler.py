"""L1 deterministic metric-depth sampling for a goal-region bbox."""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np

from .contracts import DepthSample


class GoalRegionDepthSampler:
    """Sample an inset fixed grid without depth repair or shortening."""

    def __init__(
        self,
        *,
        grid_size: int = 5,
        inset_fraction: float = 0.10,
        min_depth_m: float = 0.1,
        max_depth_m: float = 4.95,
    ) -> None:
        if grid_size < 2:
            raise ValueError("grid_size must be at least two")
        if inset_fraction < 0 or inset_fraction >= 0.5:
            raise ValueError("inset_fraction must be in [0, 0.5)")
        if min_depth_m < 0 or max_depth_m <= min_depth_m:
            raise ValueError("depth bounds are invalid")
        self.grid_size = int(grid_size)
        self.inset_fraction = float(inset_fraction)
        self.min_depth_m = float(min_depth_m)
        self.max_depth_m = float(max_depth_m)

    @staticmethod
    def _axis_samples(start: int, end: int, count: int) -> Tuple[int, ...]:
        return tuple(
            int(round(value))
            for value in np.linspace(start, end, count)
        )

    def sample(
        self,
        *,
        bbox: Tuple[int, int, int, int],
        depth_image_m: np.ndarray,
    ) -> Tuple[DepthSample, ...]:
        if depth_image_m.ndim != 2:
            raise ValueError("depth_image_m must be two-dimensional")
        image_height, image_width = depth_image_m.shape
        x1, y1, x2, y2 = (int(value) for value in bbox)
        x1 = max(0, min(x1, image_width))
        x2 = max(0, min(x2, image_width))
        y1 = max(0, min(y1, image_height))
        y2 = max(0, min(y2, image_height))
        if x2 <= x1 or y2 <= y1:
            raise ValueError("goal-region bbox must have positive area")

        inset_x = int(math.ceil((x2 - x1) * self.inset_fraction))
        inset_y = int(math.ceil((y2 - y1) * self.inset_fraction))
        sample_x1 = min(x2 - 1, x1 + inset_x)
        sample_x2 = max(sample_x1, x2 - 1 - inset_x)
        sample_y1 = min(y2 - 1, y1 + inset_y)
        sample_y2 = max(sample_y1, y2 - 1 - inset_y)
        xs = self._axis_samples(sample_x1, sample_x2, self.grid_size)
        ys = self._axis_samples(sample_y1, sample_y2, self.grid_size)

        samples = []
        for pixel_y in ys:
            for pixel_x in xs:
                depth_m = float(depth_image_m[pixel_y, pixel_x])
                if (
                    math.isfinite(depth_m)
                    and depth_m > self.min_depth_m + 1e-6
                    and depth_m < self.max_depth_m - 1e-6
                ):
                    samples.append(
                        DepthSample(
                            pixel_x=pixel_x,
                            pixel_y=pixel_y,
                            depth_m=depth_m,
                        )
                    )
        return tuple(samples)
