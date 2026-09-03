import unittest

from eval_scripts.run_exp178 import load_protocol


class Exp178NbvBudgetClosureProbeTest(unittest.TestCase):
    def test_successor_preserves_exact_replay_and_changes_identity(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-178")
        self.assertEqual(protocol["replay_contract"]["decision_count"], 26)
        self.assertEqual(protocol["replay_contract"]["first_live_step"], 293)
        self.assertEqual(
            protocol["treatment_contract"]["required_config"][
                "DECISION_REPLAY.ENABLED"
            ],
            "True",
        )


if __name__ == "__main__":
    unittest.main()
