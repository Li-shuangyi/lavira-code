import importlib.util
from pathlib import Path
import unittest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "eval_scripts"
    / "aggregate_exp006.py"
)
SPEC = importlib.util.spec_from_file_location("aggregate_exp006", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Exp006AggregationTest(unittest.TestCase):
    def test_trial_record_extracts_replay_dialogue_and_metrics(self):
        source = [
            {
                "event": "language_action_decision",
                "step": 1,
                "decision": {"action": "NAVIGATE", "direction": "forward"},
                "todo_list_after": ["find landmark"],
            },
            {
                "event": "episode_end",
                "step": 10,
                "metrics": {
                    "success": 0,
                    "spl": 0,
                    "ndtw": 0.3,
                    "distance_to_goal": 5,
                },
            },
        ]
        treatment = [
            {
                "event": "language_action_decision",
                "step": 1,
                "decision": {
                    "action": "NAVIGATE",
                    "direction": "forward",
                    "_decision_replay": {"index": 0},
                },
                "todo_list_after": ["find landmark"],
            },
            {"event": "landmark_mismatch_recovery_activated", "step": 1},
            {"event": "decision_replay_disabled", "step": 1},
            {"event": "interaction_query_selected", "step": 1, "approved": True},
            {"event": "dialogue_help_requested", "step": 1, "question": "Where?"},
            {
                "event": "dialogue_facts_updated",
                "step": 1,
                "fact_status": "provisional",
            },
            {
                "event": "vision_action_decision",
                "step": 2,
                "bbox": {"action": "NAVIGATE", "target": "lounge chairs"},
            },
            {
                "event": "dialogue_execution_validated",
                "step": 9,
                "next_action": "continue",
            },
            {
                "event": "episode_end",
                "step": 10,
                "metrics": {
                    "success": 1,
                    "spl": 0.2,
                    "ndtw": 0.5,
                    "distance_to_goal": 2.5,
                },
            },
        ]
        manifest = {
            "experiment_id": "exp006-t01",
            "run": {
                "trial_index": 1,
                "source_run_id": "source",
                "decision_replay_source_sha256": "abc",
            },
        }

        record = MODULE.trial_record(manifest, source, treatment)

        self.assertTrue(record["prefix_identical"])
        self.assertEqual(record["question_count"], 1)
        self.assertEqual(record["selected_action"]["target"], "lounge chairs")
        self.assertEqual(record["validation_next_action"], "continue")
        self.assertEqual(record["success"], 1.0)

    def test_positive_navigation_signal_requires_precommitted_threshold(self):
        records = [
            {
                "experiment_id": f"trial-{index}",
                "complete": True,
                "prefix_identical": True,
                "question_count": 1,
                "query_approved": True,
                "selected_action": {"action": "NAVIGATE"},
                "patch_status": "confirmed",
                "validation_next_action": "continue",
                "success": 1.0 if index < 3 else 0.0,
                "spl": 0.2,
                "ndtw": 0.4,
                "distance_to_goal": 3.0,
            }
            for index in range(5)
        ]

        summary = MODULE.summarize(
            records,
            {"success": 0, "spl": 0.0, "ndtw": 0.3, "distance_to_goal": 5.0},
            expected_trials=5,
        )

        self.assertEqual(
            summary["interpretation"],
            "positive_navigation_signal",
        )
        self.assertTrue(summary["lifecycle_verified"])

    def test_incomplete_pilot_remains_inconclusive(self):
        records = [
            {
                "experiment_id": "trial-1",
                "complete": True,
                "prefix_identical": True,
                "question_count": 1,
                "query_approved": True,
                "selected_action": {"action": "NAVIGATE"},
                "patch_status": "confirmed",
                "validation_next_action": "continue",
                "success": 1.0,
                "spl": 0.4,
                "ndtw": 0.5,
                "distance_to_goal": 2.0,
            }
        ]

        summary = MODULE.summarize(
            records,
            {"success": 0, "spl": 0.0, "ndtw": 0.3, "distance_to_goal": 5.0},
            expected_trials=5,
        )

        self.assertEqual(
            summary["interpretation"],
            "inconclusive_incomplete_pilot",
        )
        self.assertFalse(summary["lifecycle_verified"])

    def test_prefix_failure_is_excluded_and_reported(self):
        records = [
            {
                "experiment_id": "bad-prefix",
                "complete": True,
                "prefix_identical": False,
                "question_count": 1,
                "query_approved": True,
                "selected_action": {"action": "NAVIGATE"},
                "patch_status": "confirmed",
                "validation_next_action": "continue",
                "success": 1.0,
                "spl": 0.4,
                "ndtw": 0.5,
                "distance_to_goal": 2.0,
            }
        ]

        summary = MODULE.summarize(
            records,
            {"success": 0, "spl": 0.0, "ndtw": 0.3, "distance_to_goal": 5.0},
            expected_trials=5,
        )

        self.assertEqual(summary["valid_trials"], 0)
        self.assertEqual(summary["prefix_failures"], ["bad-prefix"])


if __name__ == "__main__":
    unittest.main()
