import json
from pathlib import Path
import unittest

from eval_scripts.verify_behavioral_baseline import (
    behavior_sha256,
    extract_behavior_records,
    extract_terminal_metrics,
    verify_baseline,
    verify_required_boundaries,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = (
    PROJECT_ROOT
    / "docs"
    / "reconstruction"
    / "exp008_behavioral_baseline_v2.json"
)


class BehavioralBaselineTest(unittest.TestCase):
    def test_signature_ignores_non_decision_envelope_events(self):
        records = [
            {
                "event": "language_action_decision",
                "step": 12,
                "decision": {
                    "action": "NAVIGATE",
                    "direction": "behind",
                },
            },
            {
                "event": "evidence_envelope_observed",
                "step": 12,
                "schema_version": "1.0.0",
            },
        ]

        behavior = extract_behavior_records(records)

        self.assertEqual(len(behavior), 1)
        self.assertEqual(behavior[0]["direction"], "behind")

    def test_signature_changes_when_selected_action_changes(self):
        first = extract_behavior_records(
            [
                {
                    "event": "vision_action_decision",
                    "step": 10,
                    "bbox": {"action": "NAVIGATE", "target": "door"},
                }
            ]
        )
        second = extract_behavior_records(
            [
                {
                    "event": "vision_action_decision",
                    "step": 10,
                    "bbox": {"action": "STOP", "target": "door"},
                }
            ]
        )

        self.assertNotEqual(behavior_sha256(first), behavior_sha256(second))

    def test_terminal_metrics_come_from_single_episode_end(self):
        metrics = {"success": 1.0, "distance_to_goal": 2.6}

        extracted = extract_terminal_metrics(
            [{"event": "episode_end", "metrics": metrics}]
        )

        self.assertEqual(extracted, metrics)
        with self.assertRaisesRegex(
            RuntimeError,
            "exactly one episode_end",
        ):
            extract_terminal_metrics([])

    def test_required_boundaries_are_exact(self):
        required = {
            "episode_id": "312",
            "ask_step": 157,
            "patch_confirmed_step": 169,
            "stop_step": 212,
            "episode_end_step": 213,
        }
        records = [
            {
                "event": "language_action_decision",
                "episode_id": "312",
                "step": 157,
            },
            {
                "event": "dialogue_help_requested",
                "episode_id": "312",
                "step": 157,
                "trigger": "mismatch_quorum",
            },
            {
                "event": "dialogue_execution_validated",
                "episode_id": "312",
                "step": 169,
                "boundary": "replacement_observation",
                "success": True,
                "fact_status": "confirmed",
            },
            {
                "event": "vision_action_decision",
                "episode_id": "312",
                "step": 212,
                "bbox": {"action": "STOP"},
            },
            {
                "event": "episode_end",
                "episode_id": "312",
                "step": 213,
                "metrics": {},
            },
        ]

        verify_required_boundaries(records, required)
        records[1]["step"] = 158
        with self.assertRaisesRegex(RuntimeError, "Ask boundary"):
            verify_required_boundaries(records, required)

    def test_frozen_exp008_trace_matches_when_locally_available(self):
        baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
        trace_path = PROJECT_ROOT / baseline["source_trace"]
        if not trace_path.is_file():
            self.skipTest("Accepted EXP-008 artifact is not in this checkout")

        verify_baseline(BASELINE_PATH, PROJECT_ROOT)

    def test_explicit_trace_can_be_checked_against_baseline(self):
        baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
        trace_path = PROJECT_ROOT / baseline["source_trace"]
        if not trace_path.is_file():
            self.skipTest("Accepted EXP-008 artifact is not in this checkout")

        verify_baseline(BASELINE_PATH, PROJECT_ROOT, trace_path)


if __name__ == "__main__":
    unittest.main()
