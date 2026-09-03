import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp196 import projection_recovery_audit
from eval_scripts.run_exp196 import load_protocol


class Exp196InMapProjectionSuccessorTest(unittest.TestCase):
    def test_protocol_replays_through_first_out_of_map_target(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-196")
        self.assertEqual(protocol["replay_contract"]["decision_count"], 10)
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], ["1301"])

    def test_projection_audit_requires_bounded_reduction_projection_and_motion(self):
        with TemporaryDirectory() as directory:
            run_root = Path(directory)
            trace = run_root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = []
            for index in range(10):
                events.append({
                    "event": "language_action_decision",
                    "decision": {"_decision_replay": {"index": index}},
                })
            events.extend([
                {"event": "visual_target_outside_canonical_map"},
                {"event": "visual_target_outside_map_depth_reduced"},
                {"event": "visual_target_projected"},
                {
                    "event": "canonical_action_outcome_recorded",
                    "outcome": {"observations": {"translated": True}},
                },
                {"event": "vision_action_decision", "bbox": {}},
            ])
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            result = projection_recovery_audit(run_root, load_protocol())
            self.assertTrue(result["valid"])

    def test_projection_audit_rejects_clear_and_repeat_without_projection(self):
        with TemporaryDirectory() as directory:
            run_root = Path(directory)
            trace = run_root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = [
                {
                    "event": "language_action_decision",
                    "decision": {"_decision_replay": {"index": index}},
                }
                for index in range(10)
            ]
            events.extend([
                {"event": "visual_target_outside_canonical_map"},
                {"event": "vision_action_decision", "bbox": {}},
            ])
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            result = projection_recovery_audit(run_root, load_protocol())
            self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main()
