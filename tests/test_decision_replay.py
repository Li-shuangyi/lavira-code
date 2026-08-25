import json
from pathlib import Path
import tempfile
import unittest

from vlnce_baselines.replay.decision_replay import (
    DecisionReplay,
    load_decision_replay,
    replay_safe_progress_analysis,
)


def write_trace(path: Path, include_todos: bool = True) -> None:
    records = [
        {
            "event": "language_action_decision",
            "episode_id": "312",
            "step": 12,
            "decision": {"action": "NAVIGATE", "direction": "forward"},
        },
        {
            "event": "vision_action_decision",
            "episode_id": "312",
            "step": 13,
            "bbox": {"action": "NAVIGATE", "target": "doorway"},
        },
    ]
    if include_todos:
        records[0]["todo_list_after"] = [
            {"content": "Exit sauna", "status": "pending", "result": ""}
        ]
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )


class DecisionReplayTest(unittest.TestCase):
    def test_exhausted_replay_does_not_seed_live_vision_with_original_goal_text(self):
        decision = {
            "progress_analysis": "Move to the second sink",
            "_decision_replay": {"index": 29},
        }
        self.assertEqual(
            replay_safe_progress_analysis(decision, replay_exhausted=True),
            "Replay prefix completed; re-evaluate the current view using the active instruction and TODO.",
        )
        self.assertEqual(
            replay_safe_progress_analysis(
                {"progress_analysis": "live context"}, replay_exhausted=True
            ),
            "live context",
        )

    def test_strictly_replays_decisions_and_todo_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path))
            replay.prepare_episode("312")

            language = replay.take("language", 12)
            vision = replay.take("vision", 13)

        self.assertEqual(language.output["direction"], "forward")
        self.assertEqual(language.todo_list_after[0]["content"], "Exit sauna")
        self.assertEqual(vision.output["target"], "doorway")
        self.assertEqual(replay.cursor, 2)

    def test_todo_landmark_substitution_preserves_state_and_removes_split_brain(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path))
            replay.set_todo_landmark_substitution("sauna", "treadmill")
            replay.prepare_episode("312")

            language = replay.take("language", 12)

        self.assertEqual(
            language.todo_list_after,
            [{"content": "Exit treadmill", "status": "pending", "result": ""}],
        )
        self.assertEqual(
            replay.trace_metadata()["todo_landmark_substitution"],
            {"original": "sauna", "injected": "treadmill"},
        )

    def test_todo_landmark_substitution_rejects_missing_source_landmark(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path))
            with self.assertRaisesRegex(ValueError, "contains no TODO item"):
                replay.set_todo_landmark_substitution("sink", "treadmill")

    def test_todo_landmark_substitution_accepts_unique_surface_variant(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            records = [json.loads(line) for line in trace_path.read_text().splitlines()]
            records[0]["todo_list_after"] = [
                {"content": "Stop in front of the large hot tub", "status": "pending"}
            ]
            trace_path.write_text("".join(json.dumps(item) + "\n" for item in records))
            replay = DecisionReplay(str(trace_path))
            replay.set_todo_landmark_substitution("large tub", "red sofa")
        self.assertEqual(
            replay.decisions[0].todo_list_after[0]["content"],
            "Stop in front of the red sofa",
        )

    def test_todo_landmark_substitution_allows_earlier_snapshot_without_target(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            records = [
                {"event": "language_action_decision", "episode_id": "1", "step": 1,
                 "decision": {}, "todo_list_after": [{"content": "Enter room"}]},
                {"event": "language_action_decision", "episode_id": "1", "step": 2,
                 "decision": {}, "todo_list_after": [{"content": "Wait by sink"}]},
            ]
            trace_path.write_text("".join(json.dumps(item) + "\n" for item in records))
            replay = DecisionReplay(str(trace_path))
            replay.set_todo_landmark_substitution("sink", "treadmill")
        self.assertEqual(replay.decisions[0].todo_list_after[0]["content"], "Enter room")
        self.assertEqual(replay.decisions[1].todo_list_after[0]["content"], "Wait by treadmill")

    def test_divergence_fails_loudly(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path))
            replay.prepare_episode("312")

            with self.assertRaisesRegex(RuntimeError, "divergence"):
                replay.take("vision", 12)

    def test_kind_order_replay_can_audit_step_drift_without_failing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path), strict_steps=False)
            replay.prepare_episode("312")

            decision = replay.take("language", 99)

        self.assertEqual(decision.step, 12)
        self.assertFalse(replay.trace_metadata()["strict_steps"])

    def test_old_trace_without_todo_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path, include_todos=False)

            with self.assertRaisesRegex(ValueError, "todo_list_after"):
                DecisionReplay(str(trace_path))

    def test_prefix_mode_disables_only_after_recovery(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(
                str(trace_path), mode="prefix_until_recovery"
            )

            disabled = replay.disable_after_recovery()
            disabled_again = replay.disable_after_recovery()

        self.assertTrue(disabled)
        self.assertFalse(disabled_again)
        self.assertFalse(replay.active)

    def test_full_mode_remains_active_after_recovery(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path), mode="full")

            disabled = replay.disable_after_recovery()

        self.assertFalse(disabled)
        self.assertTrue(replay.active)

    def test_terminal_deferral_mode_switches_live_at_exhausted_prefix(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(
                str(trace_path),
                mode="prefix_until_terminal_deferral",
            )
            replay.prepare_episode("312")
            replay.take("language", 12)
            replay.take("vision", 13)

            self.assertTrue(replay.exhausted)
            self.assertTrue(replay.disable_after_terminal_deferral())
        self.assertFalse(replay.active)
        self.assertEqual(
            replay.disabled_reason,
            "terminal_stop_deferred",
        )

    def test_terminal_deferral_mode_rejects_early_switch(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(
                str(trace_path),
                mode="prefix_until_terminal_deferral",
            )
            replay.prepare_episode("312")
            replay.take("language", 12)

            with self.assertRaisesRegex(
                RuntimeError,
                "prefix is not exhausted",
            ):
                replay.disable_after_terminal_deferral()

    def test_active_replay_rejects_early_episode_end(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path), mode="full")
            replay.prepare_episode("312")
            replay.take("language", 12)

            with self.assertRaisesRegex(RuntimeError, "ended before"):
                replay.validate_episode_end()

    def test_completed_or_disabled_replay_accepts_episode_end(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            completed = DecisionReplay(str(trace_path), mode="full")
            completed.prepare_episode("312")
            completed.take("language", 12)
            self.assertFalse(completed.exhausted)
            completed.take("vision", 13)
            self.assertTrue(completed.exhausted)
            completed.validate_episode_end()

            prefix = DecisionReplay(
                str(trace_path), mode="prefix_until_recovery"
            )
            prefix.disable_after_recovery()
            prefix.validate_episode_end()

    def test_exhausted_prefix_switches_live_without_divergence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(
                str(trace_path), mode="prefix_until_exhausted"
            )
            replay.prepare_episode("312")

            self.assertTrue(replay.should_replay())
            replay.take("language", 12)
            replay.take("vision", 13)
            self.assertFalse(replay.should_replay())
            self.assertEqual(
                replay.disabled_reason, "replay_prefix_exhausted"
            )
            replay.validate_episode_end()

    def test_factory_requires_trace_path_only_when_enabled(self):
        self.assertIsNone(load_decision_replay(False, "", "full"))
        with self.assertRaisesRegex(ValueError, "TRACE_PATH"):
            load_decision_replay(True, "", "full")


if __name__ == "__main__":
    unittest.main()
