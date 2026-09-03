import unittest

from eval_scripts.run_exp199 import load_protocol


class Exp199LiveTerminalRecoverySuccessorTest(unittest.TestCase):
    def test_prefix_ends_at_first_stop_before_recovery_intervention(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-199")
        self.assertEqual(protocol["replay_contract"]["decision_count"], 8)
        self.assertEqual(protocol["replay_contract"]["last_replayed_source_step"], 61)
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertEqual(
            protocol["replay_contract"]["live_boundary"],
            "all terminal-directed recovery after the first deferred STOP",
        )


if __name__ == "__main__":
    unittest.main()
