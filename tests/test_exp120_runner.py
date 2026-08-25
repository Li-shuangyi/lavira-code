import unittest

from eval_scripts.run_exp120 import (
    close_terminal_transaction,
    stale_authority_scenario,
)
from eval_scripts.run_exp115 import evaluate_sequence, item


class Exp120RunnerTest(unittest.TestCase):
    def test_matching_episode_wrong_target_reaches_contradicted_terminal(self):
        name = "early_contradicted"
        evidence = [
            (item(name, sequence, "wrong_target"),)
            for sequence in (1, 2, 3)
        ]
        _, final, stop_count, metrics = evaluate_sequence(
            name, benchmark=True, evidence_by_attempt=evidence
        )
        self.assertEqual(
            final.final_disposition, "terminal_verification_contradicted"
        )
        self.assertEqual(stop_count, 1)
        self.assertEqual(metrics["success"], 0.0)

    def test_transaction_closes_one_stop(self):
        result = close_terminal_transaction("test", ("evidence:1",))
        self.assertEqual(result["dispatches"], [0])
        self.assertEqual(result["command_id"], result["outcome_command_id"])

    def test_objective_replacement_invalidates_authority_without_dispatch(self):
        result = stale_authority_scenario()
        self.assertFalse(result["authority_current_after_replacement"])
        self.assertEqual(result["environment_dispatches"], 0)


if __name__ == "__main__":
    unittest.main()
