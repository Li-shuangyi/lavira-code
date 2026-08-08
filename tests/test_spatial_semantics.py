import math
import unittest

from vlnce_baselines.control.spatial_semantics import SpatialSemanticsKernel


class SpatialSemanticsKernelTest(unittest.TestCase):
    def test_pose_to_grid_cell_uses_one_explicit_frame(self):
        self.assertEqual(
            SpatialSemanticsKernel.pose_to_grid_cell(
                (2.25, 1.75, 0.0),
                map_resolution_cm=25,
                map_shape=(20, 20),
            ),
            (7, 9),
        )
        self.assertEqual(
            SpatialSemanticsKernel.pose_to_grid_point(
                (2.26, 1.76, 0.0),
                map_resolution_cm=25,
                map_shape=(20, 20),
            ),
            (7.04, 9.04),
        )

    def test_invalid_or_out_of_bounds_pose_fails_closed(self):
        cases = (
            ((math.nan, 1.0, 0.0), 5, (20, 20)),
            ((-0.1, 1.0, 0.0), 5, (20, 20)),
            ((100.0, 1.0, 0.0), 5, (20, 20)),
            ((1.0, 1.0), 5, (20, 20)),
        )
        for pose, resolution, shape in cases:
            with self.subTest(pose=pose):
                self.assertIsNone(
                    SpatialSemanticsKernel.pose_to_grid_cell(
                        pose,
                        map_resolution_cm=resolution,
                        map_shape=shape,
                    )
                )

    def test_cell_area_distance_and_agent_radius_share_map_units(self):
        self.assertAlmostEqual(
            SpatialSemanticsKernel.distance_to_cell_area((0, 0), (2, 2)),
            math.sqrt(4.5),
        )
        self.assertEqual(
            SpatialSemanticsKernel.agent_radius_cells(
                0.2, map_resolution_cm=5
            ),
            4.0,
        )

    def test_translation_observation_fails_closed_without_finite_pose(self):
        self.assertTrue(
            SpatialSemanticsKernel.translation_observed((0.1, 0.0, 0.0))
        )
        self.assertFalse(
            SpatialSemanticsKernel.translation_observed((0.0, 0.0, 0.2))
        )
        self.assertIsNone(
            SpatialSemanticsKernel.translation_observed((math.nan, 0.0, 0.0))
        )
        self.assertIsNone(SpatialSemanticsKernel.translation_observed(None))


if __name__ == "__main__":
    unittest.main()
