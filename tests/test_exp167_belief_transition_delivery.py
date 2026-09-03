import unittest

from eval_scripts.run_exp167 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp167BeliefTransitionDeliveryTest(unittest.TestCase):
    def test_three_representative_mechanism_runs_only(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-167")
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], ["362", "479", "371"])
        self.assertEqual(protocol["design"]["planned_runs"], 3)
        self.assertNotIn("evaluation_contract", protocol)

    def test_source_snapshot_is_frozen(self):
        assert_frozen_experiment_snapshot(self, "EXP-167")


if __name__ == "__main__":
    unittest.main()
