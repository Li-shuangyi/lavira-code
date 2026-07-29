import unittest

from eval_scripts.compare_replay_pair import compare_pair


def la(step, direction, replay=False):
    decision = {"action": "NAVIGATE", "direction": direction}
    if replay:
        decision["_decision_replay"] = {"kind": "language"}
    return {
        "event": "language_action_decision",
        "step": step,
        "decision": decision,
        "todo_list_after": [{"status": "pending"}],
    }


class CompareReplayPairTest(unittest.TestCase):
    def test_identical_prefix_and_live_divergence(self):
        control = [
            la(12, "forward"),
            {"event": "landmark_not_observed", "step": 20},
            la(30, "left"),
        ]
        treatment = [
            la(12, "forward", replay=True),
            {"event": "landmark_not_observed", "step": 20},
            {"event": "landmark_mismatch_recovery_activated", "step": 20},
            {"event": "decision_replay_disabled", "step": 20},
            la(31, "right"),
            {"event": "episode_end", "step": 40, "metrics": {"success": 1}},
        ]

        result = compare_pair(control, treatment)

        self.assertTrue(result["prefix_identical"])
        self.assertEqual(result["prefix_decisions_compared"], 1)
        self.assertEqual(result["detector_step_control"], 20)
        self.assertEqual(result["recovery_step"], 20)
        self.assertEqual(result["treatment_live_decisions"], 1)
        self.assertEqual(result["first_divergence"]["control_step"], 30)
        self.assertEqual(result["first_behavior_divergence"]["control_step"], 30)
        self.assertFalse(result["control_complete"])
        self.assertTrue(result["treatment_complete"])

    def test_reports_prefix_payload_mismatch(self):
        control = [la(12, "forward")]
        treatment = [
            la(12, "left", replay=True),
            {"event": "decision_replay_disabled", "step": 12},
        ]

        result = compare_pair(control, treatment)

        self.assertFalse(result["prefix_identical"])
        self.assertEqual(len(result["prefix_mismatches"]), 1)


if __name__ == "__main__":
    unittest.main()
