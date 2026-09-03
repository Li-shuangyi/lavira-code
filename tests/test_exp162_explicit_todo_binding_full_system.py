import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.verify_exp162_smoke import (
    canonical_todo_contract_valid,
    no_stationary_depth_loop,
)
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp162_explicit_todo_binding_full_system_30x3.json"


class Exp162ExplicitTodoBindingFullSystemTest(unittest.TestCase):
    def write_run(self, events):
        temp = TemporaryDirectory()
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        self.addCleanup(temp.cleanup)
        return root

    def test_protocol_preserves_full_system_comparison_and_frozen_cohort(self):
        protocol = json.loads(PROTOCOL.read_text())
        self.assertEqual(set(protocol["conditions"]), {
            "normal", "injected", "mechanism"
        })
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], [
            "371", "743", "531", "362", "739", "1061", "207", "116",
            "810", "1307", "821", "1406", "244", "1133", "479", "677",
            "156", "1056", "150", "576", "1284", "1087", "550", "1092",
            "655", "447", "140", "1142", "432", "439",
        ])
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        assert_frozen_experiment_snapshot(self, "EXP-162")

    def test_smoke_rejects_repeated_depth_miss_at_same_pose(self):
        run = self.write_run([
            {"event": "language_action_decision", "agent_map": [174, 215]},
            {"event": "visual_target_depth_unavailable"},
            {"event": "language_action_decision", "agent_map": [174, 215]},
            {"event": "visual_target_depth_unavailable"},
        ])
        self.assertFalse(no_stationary_depth_loop(run))

    def test_smoke_accepts_depth_misses_separated_by_translation(self):
        run = self.write_run([
            {"event": "language_action_decision", "agent_map": [174, 215]},
            {"event": "visual_target_depth_unavailable"},
            {"event": "language_action_decision", "agent_map": [176, 215]},
            {"event": "visual_target_depth_unavailable"},
        ])
        self.assertTrue(no_stationary_depth_loop(run))

    def test_smoke_rejects_unresolved_completion_prose(self):
        todos = [
            {"status": "completed"}, {"status": "pending"},
            {"status": "pending"},
        ]
        run = self.write_run([
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "item 0 complete"
            }, "todo_list_after": todos},
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "items 0-1 are effectively completed"
            }, "todo_list_after": todos},
        ])
        self.assertFalse(canonical_todo_contract_valid(run))

    def test_smoke_accepts_audited_structured_correction(self):
        run = self.write_run([
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "items 0-1 are completed",
                "todo_commit_correction_requested": True,
            }, "todo_list_after": [
                {"status": "completed"}, {"status": "completed"},
                {"status": "pending"},
            ]},
        ])
        self.assertTrue(canonical_todo_contract_valid(run))

    def test_smoke_accepts_repeated_explicit_noncompletion(self):
        todos = [{"status": "pending"}, {"status": "pending"}]
        run = self.write_run([
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "No TODO items are completed yet."
            }, "todo_list_after": todos},
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "The first TODO is not complete."
            }, "todo_list_after": todos},
        ])
        self.assertTrue(canonical_todo_contract_valid(run))

    def test_smoke_accepts_recap_of_completed_items(self):
        todos = [
            {"content": "Exit the room", "status": "completed"},
            {"content": "Turn left", "status": "completed"},
            {"content": "Head toward the kitchen", "status": "pending"},
        ]
        run = self.write_run([
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "Items [0] and [1] are completed."
            }, "todo_list_after": todos},
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "TODO item 0 is marked as completed."
            }, "todo_list_after": todos},
            {"event": "language_action_decision", "decision": {
                "reasoning_todo": "The approach stage is complete."
            }, "todo_list_after": todos},
        ])
        self.assertTrue(canonical_todo_contract_valid(run))


if __name__ == "__main__":
    unittest.main()
