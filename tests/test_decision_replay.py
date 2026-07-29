import json
from pathlib import Path
import tempfile
import unittest

from vlnce_baselines.replay.decision_replay import (
    DecisionReplay,
    load_decision_replay,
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

    def test_divergence_fails_loudly(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            write_trace(trace_path)
            replay = DecisionReplay(str(trace_path))
            replay.prepare_episode("312")

            with self.assertRaisesRegex(RuntimeError, "divergence"):
                replay.take("vision", 12)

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
            completed.take("vision", 13)
            completed.validate_episode_end()

            prefix = DecisionReplay(
                str(trace_path), mode="prefix_until_recovery"
            )
            prefix.disable_after_recovery()
            prefix.validate_episode_end()

    def test_factory_requires_trace_path_only_when_enabled(self):
        self.assertIsNone(load_decision_replay(False, "", "full"))
        with self.assertRaisesRegex(ValueError, "TRACE_PATH"):
            load_decision_replay(True, "", "full")


if __name__ == "__main__":
    unittest.main()
