#!/usr/bin/env python3
"""Verify R4 geometry binding against raw LaViRA depth projection."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DepthSample,
    EvidenceRelation,
    GoalRegionGeometryObservation,
    MapCell,
)
from vlnce_baselines.evidence.goal_region_geometry import (
    GoalRegionGeometryBinder,
)
from vlnce_baselines.utils.depth_utils import get_world_xz_from_pixel


def verify() -> dict:
    depth_image = np.zeros((3, 3), dtype=np.float64)
    depth_image[0, :] = (2.0, 3.0, 2.0)
    intrinsics_array = np.array(
        [[1.0, 0.0, 1.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    pose = np.array([10.0, 10.0, 0.0])
    samples = tuple(
        DepthSample(pixel_x=x, pixel_y=0, depth_m=float(depth_image[0, x]))
        for x in range(3)
    )
    raw_projected_cells = set()
    for sample in samples:
        isolated_depth = np.zeros_like(depth_image)
        isolated_depth[sample.pixel_y, sample.pixel_x] = sample.depth_m
        world_xz = get_world_xz_from_pixel(
            pixel_coords=(sample.pixel_x, sample.pixel_y),
            depth_image=isolated_depth,
            full_pose=pose,
            camera_intrinsics=intrinsics_array,
        )
        raw_projected_cells.add(
            MapCell(
                row=int(round(world_xz[1])),
                column=int(round(world_xz[0])),
            )
        )

    observation = GoalRegionGeometryObservation(
        observation_id="synthetic-terminal-view-1",
        goal_region_label="poolside standing surface",
        source_visual_evidence_id="evidence:312:252:visual:1",
        source_image_sha256="synthetic-depth-fixture",
        depth_samples=samples,
        camera_intrinsics=CameraIntrinsics(
            fx=1.0,
            fy=1.0,
            cx=1.0,
            cy=0.0,
        ),
        camera_pose=(10.0, 10.0, 0.0),
        current_agent_pose=(12.0, 10.0, 0.0),
        map_resolution_cm=100,
        map_shape=(30, 30),
        traversable_cells=(MapCell(row=10, column=12),),
    )
    binder = GoalRegionGeometryBinder()
    first = binder.bind(
        episode_id="312",
        step=252,
        sequence_start=0,
        observation=observation,
    )
    binder_cells = {
        MapCell(row=row, column=column)
        for row, column in first[0].observation["projected_cells"]
    }
    if binder_cells != raw_projected_cells:
        raise RuntimeError(
            "binder projection differs from raw LaViRA projection: "
            f"binder={sorted(binder_cells)}, raw={sorted(raw_projected_cells)}"
        )
    if first[0].relation != EvidenceRelation.SUPPORTS:
        raise RuntimeError("synthetic footprint is not reachable")
    if first[1].relation != EvidenceRelation.SUPPORTS:
        raise RuntimeError("pose inside footprint is not supported")

    outside = GoalRegionGeometryObservation(
        **{
            **observation.__dict__,
            "observation_id": "synthetic-terminal-view-2",
            "depth_samples": (),
            "current_agent_pose": (12.0, 13.0, 0.0),
        }
    )
    second = binder.bind(
        episode_id="312",
        step=253,
        sequence_start=2,
        observation=outside,
    )
    if second[1].relation != EvidenceRelation.UNKNOWN:
        raise RuntimeError("adjacent pose was incorrectly dilated into region")

    return {
        "fixture": "synthetic_3_point_projection",
        "raw_projected_cells": [
            (cell.row, cell.column) for cell in sorted(raw_projected_cells)
        ],
        "binder_projected_cells": [
            (cell.row, cell.column) for cell in sorted(binder_cells)
        ],
        "footprint_cell_count": len(
            first[0].observation["persistent_footprint_cells"]
        ),
        "inside_occupancy_relation": first[1].relation.value,
        "outside_occupancy_relation": second[1].relation.value,
        "dilation_cells": 0,
    }


def main() -> None:
    print(json.dumps(verify(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
