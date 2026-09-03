import unittest

from eval_scripts.aggregate_exp170 import rgb_audit_valid
from eval_scripts.run_exp179 import load_protocol


class Exp179RepairedFullSystemSmokeTest(unittest.TestCase):
    def test_replaces_runtime_invalid_ep432_with_audited_ep1301(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-179")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "1301"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertTrue(rgb_audit_valid(protocol))


if __name__ == "__main__":
    unittest.main()
