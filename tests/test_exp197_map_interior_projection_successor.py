import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp197 import projection_recovery_audit
from eval_scripts.run_exp197 import load_protocol


class Exp197MapInteriorProjectionSuccessorTest(unittest.TestCase):
    def test_protocol_freezes_exact_exp196_counterexample(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-197")
        self.assertEqual(protocol["replay_contract"]["decision_count"], 10)
        self.assertEqual(protocol["execution_margin_contract"]["minimum_margin_cells"], 7)

    def test_audit_requires_interior_projection_before_motion(self):
        with TemporaryDirectory() as directory:
            run_root = Path(directory)
            trace = run_root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = [
                {"event": "language_action_decision", "decision": {"_decision_replay": {"index": index}}}
                for index in range(10)
            ]
            events.extend([
                {"event": "visual_target_outside_canonical_map"},
                {"event": "visual_target_outside_map_depth_reduced"},
                {"event": "visual_target_insufficient_execution_margin"},
                {"event": "visual_target_execution_margin_depth_reduced"},
                {"event": "visual_target_projected", "target_map": [228, 7]},
                {"event": "canonical_action_outcome_recorded", "outcome": {"observations": {"translated": True}}},
                {"event": "vision_action_decision", "bbox": {}},
            ])
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            self.assertTrue(projection_recovery_audit(run_root, load_protocol())["valid"])

    def test_audit_rejects_boundary_cell_projection(self):
        with TemporaryDirectory() as directory:
            run_root = Path(directory)
            trace = run_root / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            events = [
                {"event": "language_action_decision", "decision": {"_decision_replay": {"index": index}}}
                for index in range(10)
            ]
            events.extend([
                {"event": "visual_target_outside_canonical_map"},
                {"event": "visual_target_outside_map_depth_reduced"},
                {"event": "visual_target_insufficient_execution_margin"},
                {"event": "visual_target_execution_margin_depth_reduced"},
                {"event": "visual_target_projected", "target_map": [228, 0]},
                {"event": "canonical_action_outcome_recorded", "outcome": {"observations": {"translated": True}}},
            ])
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            self.assertFalse(projection_recovery_audit(run_root, load_protocol())["valid"])


if __name__ == "__main__":
    unittest.main()
