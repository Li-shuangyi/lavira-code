import unittest

import numpy as np

from vlnce_baselines.evidence.goal_region_depth_sampler import (
    GoalRegionDepthSampler,
)


class GoalRegionDepthSamplerTest(unittest.TestCase):
    def setUp(self):
        self.sampler = GoalRegionDepthSampler(
            grid_size=5,
            inset_fraction=0.10,
            min_depth_m=0.1,
            max_depth_m=4.95,
        )

    def test_five_by_five_grid_is_deterministic_and_inset(self):
        depth = np.full((100, 100), 2.0, dtype=np.float32)

        samples = self.sampler.sample(
            bbox=(0, 0, 100, 100),
            depth_image_m=depth,
        )

        self.assertEqual(len(samples), 25)
        self.assertEqual(
            tuple(sorted({sample.pixel_x for sample in samples})),
            (10, 30, 50, 69, 89),
        )
        self.assertEqual(
            tuple(sorted({sample.pixel_y for sample in samples})),
            (10, 30, 50, 69, 89),
        )

    def test_invalid_depths_are_discarded_without_neighborhood_fill(self):
        depth = np.full((100, 100), np.nan, dtype=np.float32)
        depth[10, 10] = 0.1
        depth[10, 30] = 4.95
        depth[10, 50] = 2.0
        depth[11, 10] = 2.0

        samples = self.sampler.sample(
            bbox=(0, 0, 100, 100),
            depth_image_m=depth,
        )

        self.assertEqual(len(samples), 1)
        self.assertEqual(
            (samples[0].pixel_x, samples[0].pixel_y),
            (50, 10),
        )

    def test_bbox_is_clipped_and_must_have_positive_area(self):
        depth = np.full((20, 20), 2.0, dtype=np.float32)

        samples = self.sampler.sample(
            bbox=(-10, -10, 30, 30),
            depth_image_m=depth,
        )

        self.assertEqual(len(samples), 25)
        with self.assertRaises(ValueError):
            self.sampler.sample(
                bbox=(5, 5, 5, 10),
                depth_image_m=depth,
            )

    def test_sampler_does_not_mutate_depth_image(self):
        depth = np.full((20, 20), 2.0, dtype=np.float32)
        before = depth.copy()

        self.sampler.sample(
            bbox=(0, 0, 20, 20),
            depth_image_m=depth,
        )

        np.testing.assert_array_equal(depth, before)


if __name__ == "__main__":
    unittest.main()
