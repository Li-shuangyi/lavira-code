import unittest

import numpy as np

from vlnce_baselines.utils.depth_utils import get_world_xz_from_pixel


class DepthProjectionTest(unittest.TestCase):
    def setUp(self):
        self.intrinsics = np.eye(3, dtype=np.float32)
        self.pose = np.array([1.0, 1.0, 0.0], dtype=np.float32)

    def test_invalid_pixel_depth_returns_none_not_map_center(self):
        depth = np.full((5, 5), np.nan, dtype=np.float32)

        target = get_world_xz_from_pixel(
            pixel_coords=(2, 2),
            depth_image=depth,
            full_pose=self.pose,
            camera_intrinsics=self.intrinsics,
        )

        self.assertIsNone(target)

    def test_invalid_bbox_depth_returns_none_not_map_center(self):
        depth = np.zeros((5, 5), dtype=np.float32)

        target = get_world_xz_from_pixel(
            bbox={"x1": 0, "y1": 0, "x2": 5, "y2": 5},
            depth_image=depth,
            full_pose=self.pose,
            camera_intrinsics=self.intrinsics,
        )

        self.assertIsNone(target)

    def test_valid_depth_preserves_metric_projection(self):
        depth = np.full((5, 5), 2.0, dtype=np.float32)

        target = get_world_xz_from_pixel(
            pixel_coords=(0, 0),
            depth_image=depth,
            full_pose=self.pose,
            camera_intrinsics=self.intrinsics,
        )

        np.testing.assert_allclose(target, np.array([3.0, 1.0]))


if __name__ == "__main__":
    unittest.main()
