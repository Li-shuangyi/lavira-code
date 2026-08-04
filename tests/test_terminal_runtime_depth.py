import unittest

import numpy as np

from vlnce_baselines.lavira_main import LaViRA


class TerminalRuntimeDepthTest(unittest.TestCase):
    def test_converts_raw_depth_without_repair_or_mutation(self):
        raw = np.array(
            [[[0.0], [0.5], [0.99], [1.0], [np.nan]]],
            dtype=np.float32,
        )
        before = raw.copy()

        metric = LaViRA._terminal_metric_depth(
            raw,
            min_depth_m=0.1,
            max_depth_m=5.0,
        )

        np.testing.assert_equal(raw, before)
        self.assertTrue(np.isnan(metric[0, 0]))
        self.assertAlmostEqual(float(metric[0, 1]), 2.55, places=5)
        self.assertAlmostEqual(float(metric[0, 2]), 4.951, places=5)
        self.assertTrue(np.isnan(metric[0, 3]))
        self.assertTrue(np.isnan(metric[0, 4]))

    def test_rejects_unsupported_depth_shape(self):
        with self.assertRaises(ValueError):
            LaViRA._terminal_metric_depth(
                np.zeros((2, 2, 2), dtype=np.float32),
                min_depth_m=0.1,
                max_depth_m=5.0,
            )


if __name__ == "__main__":
    unittest.main()
