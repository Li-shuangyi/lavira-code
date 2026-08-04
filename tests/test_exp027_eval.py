import unittest

from eval_scripts.run_exp027 import grade_la, grade_va


class Exp027EvalTest(unittest.TestCase):
    def test_la_requires_behind_action(self):
        self.assertTrue(grade_la({"action": "navigate to behind"})["correct_behind_direction"])
        self.assertFalse(grade_la({"action": "navigate to left"})["correct_behind_direction"])

    def test_va_terminal_payload_is_scored_separately_from_stop(self):
        payload = {
            "action": "STOP",
            "clarification_landmark_visibility": "observed",
            "terminal_evidence": {"landmark_label": "fire extinguisher", "landmark_visible": True},
        }
        grades = grade_va(payload)
        self.assertTrue(grades["stop_proposed"])
        self.assertTrue(grades["terminal_landmark_correct"])


if __name__ == "__main__":
    unittest.main()
