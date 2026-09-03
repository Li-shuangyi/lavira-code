import unittest

from eval_scripts.run_exp172 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp172TerminalEvidenceRepairSmokeTest(unittest.TestCase):
    def test_scientific_design_is_identical_to_exp171(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-172")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "432"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertEqual(
            set(protocol["conditions"]),
            {"normal", "injected", "mechanism"},
        )

    def test_source_snapshot_is_frozen(self):
        assert_frozen_experiment_snapshot(self, "EXP-172")


if __name__ == "__main__":
    unittest.main()
