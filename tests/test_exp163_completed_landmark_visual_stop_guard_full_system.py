import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.verify_exp163_smoke import (
    canonical_todo_contract_valid,
    no_stationary_depth_loop,
    target_identity_stop_guard_valid,
)
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp163_completed_landmark_visual_stop_guard_full_system_30x3.json"


class Exp163CompletedLandmarkVisualStopGuardFullSystemTest(unittest.TestCase):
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
        assert_frozen_experiment_snapshot(self, "EXP-163")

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

    def test_smoke_rejects_model_stop_without_atomic_identity_check(self):
        run = self.write_run([
            {"event": "language_action_decision"},
            {"event": "stop_action_queued", "reason": "accepted_model_stop"},
            {"event": "episode_end"},
        ])
        self.assertFalse(target_identity_stop_guard_valid(run))

    def test_smoke_rejects_model_stop_during_pending_visual_check(self):
        run = self.write_run([
            {"event": "atomic_landmark_observation"},
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "stop_action_queued", "reason": "accepted_model_stop"},
        ])
        self.assertFalse(target_identity_stop_guard_valid(run))

    def test_smoke_accepts_model_stop_after_atomic_identity_check(self):
        run = self.write_run([
            {"event": "visual_reobservation_requested", "request": {
                "kind": "reuse_panorama"
            }},
            {"event": "terminal_stop_deferred_for_visual_discriminator"},
            {"event": "atomic_landmark_observation"},
            {"event": "stop_action_queued", "reason": "accepted_model_stop"},
            {"event": "episode_end"},
        ])
        self.assertTrue(target_identity_stop_guard_valid(run))


if __name__ == "__main__":
    unittest.main()
