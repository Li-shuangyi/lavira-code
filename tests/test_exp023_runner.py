import unittest

from eval_scripts.run_exp023 import EPISODE_IDS


class Exp023RunnerTest(unittest.TestCase):
    def test_cohort_is_exactly_solvable_nondevelopment_pair(self):
        self.assertEqual(EPISODE_IDS, ("454", "705", "765"))
        self.assertNotIn("187", EPISODE_IDS)
