import json
from pathlib import Path
import unittest

from eval_scripts.verify_behavioral_baseline import (
    behavior_sha256,
    extract_behavior_records,
    verify_baseline,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = (
    PROJECT_ROOT
    / "docs"
    / "reconstruction"
    / "exp008_behavioral_baseline.json"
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
