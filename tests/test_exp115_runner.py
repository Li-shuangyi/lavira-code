import unittest

from eval_scripts.run_exp115 import evaluate_sequence, item


class Exp115RunnerTest(unittest.TestCase):
    def test_unchanged_evidence_does_not_advance_attempt_or_dispatch(self):
        fact = item("same", 1, "target_visible")
        events, final, stop_count, _ = evaluate_sequence(
            "same", benchmark=True, evidence_by_attempt=[(fact,), (fact,), (fact,)]
        )
        self.assertEqual([event["attempt_number"] for event in events], [1, 1, 1])
        self.assertIsNone(final.final_disposition)
        self.assertEqual(stop_count, 0)

    def test_real_world_residual_uncertainty_is_safe_failure(self):
        evidence = [
            (item("robot", sequence, "target_visible"),)
            for sequence in (1, 2, 3)
        ]
        _, final, stop_count, metrics = evaluate_sequence(
            "robot", benchmark=False, evidence_by_attempt=evidence
        )
        self.assertEqual(final.final_disposition, "terminal_verification_safe_failure")
        self.assertEqual(stop_count, 1)
        self.assertEqual(metrics["success"], 0.0)


if __name__ == "__main__":
    unittest.main()
