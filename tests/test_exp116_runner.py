import unittest

from eval_scripts.run_exp116 import (
    STOP_ONLY_GATE_NAMES,
    terminal_stop_transaction_closed,
    write_summary,
)


class Exp116RunnerTest(unittest.TestCase):
    def test_module_exposes_registered_summary_writer(self):
        self.assertTrue(callable(write_summary))

    def test_stop_only_scope_retains_transaction_and_authority_gates(self):
        self.assertIn("authority_safe", STOP_ONLY_GATE_NAMES)
        self.assertIn("terminal_stop_transaction_closed", STOP_ONLY_GATE_NAMES)

    def test_terminal_stop_transaction_requires_one_bound_matched_outcome(self):
        command = {
            "command_id": "command:1",
            "action": 0,
            "terminal_snapshot_digest": "snapshot:1",
        }
        events = [
            {"event": "canonical_command_prepared", "command": command},
            {
                "event": "canonical_action_outcome_recorded",
                "command": command,
                "outcome": {
                    "command_id": "command:1",
                    "status": "matched",
                    "terminal_snapshot_digest": "snapshot:1",
                },
            },
        ]
        self.assertTrue(terminal_stop_transaction_closed(events))
        self.assertFalse(terminal_stop_transaction_closed(events + [events[1]]))


if __name__ == "__main__":
    unittest.main()
