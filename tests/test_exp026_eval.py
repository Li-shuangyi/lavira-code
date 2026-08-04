import unittest

from eval_scripts.run_exp026 import grade, parse_json, summarize


class Exp026EvalTest(unittest.TestCase):
    def test_parse_json_rejects_missing_object(self):
        self.assertEqual(parse_json("no object"), {})

    def test_grade_requires_recovery_target_and_no_early_completion(self):
        la = {
            "progress_analysis": "Search for and verify the fire extinguisher.",
            "todo_updates": [],
        }
        va = {
            "action": "NAVIGATE",
            "target": "red carpet leading toward the fire extinguisher search area",
            "reasoning": "Locate and verify the fire extinguisher.",
        }
        self.assertTrue(grade(la, va)["objective_chain_pass"])
        va["action"] = "STOP"
        self.assertFalse(grade(la, va)["objective_chain_pass"])

    def test_summary_reports_cell_rates(self):
        records = [
            {"cell": "a", "grades": {"pass": True}},
            {"cell": "a", "grades": {"pass": False}},
        ]
        self.assertEqual(summarize(records)["cells"]["a"]["pass"], 0.5)


if __name__ == "__main__":
    unittest.main()
