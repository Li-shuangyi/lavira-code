import unittest

from vlnce_baselines.lavira_main import LaViRA


class RecoveryOutcomeClassificationTest(unittest.TestCase):
    def test_clarified_stop_is_not_reported_as_stop_failure(self):
        outcome = LaViRA._classify_recovery_outcome(
            benchmark_success=False,
            benchmark_oracle_success=True,
            replacement_stop_executed=True,
        )
        self.assertEqual(
            outcome,
            "replacement_stop_executed_benchmark_goal_mismatch",
        )

    def test_original_goal_proximity_does_not_imply_accepted_stop(self):
        outcome = LaViRA._classify_recovery_outcome(
            benchmark_success=False,
            benchmark_oracle_success=True,
            replacement_stop_executed=False,
        )
        self.assertEqual(
            outcome,
            "original_goal_reached_without_accepted_stop",
        )

    def test_benchmark_success_remains_recovery_success(self):
        outcome = LaViRA._classify_recovery_outcome(
            benchmark_success=True,
            benchmark_oracle_success=True,
            replacement_stop_executed=True,
        )
        self.assertEqual(outcome, "recovery_success")


if __name__ == "__main__":
    unittest.main()
