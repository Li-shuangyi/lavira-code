import unittest

from eval_scripts.run_exp022 import EPISODE_IDS


class Exp022RunnerTest(unittest.TestCase):
    def test_cohort_is_exactly_exp009_without_episode_187(self):
        self.assertEqual(
            EPISODE_IDS,
            ("181", "232", "454", "643", "670", "705", "748", "765", "1148"),
        )
        self.assertNotIn("187", EPISODE_IDS)
