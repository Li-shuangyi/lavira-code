import unittest

from eval_scripts.run_exp170 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp170FullSystemSmokeTest(unittest.TestCase):
    def test_three_paired_units_and_conditions(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-170")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "432"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertEqual(protocol["evaluation_contract"]["expected_units"], 3)
        self.assertEqual(
            set(protocol["conditions"]),
            {"normal", "injected", "mechanism"},
        )

    def test_source_snapshot_is_frozen(self):
        assert_frozen_experiment_snapshot(self, "EXP-170")


if __name__ == "__main__":
    unittest.main()
