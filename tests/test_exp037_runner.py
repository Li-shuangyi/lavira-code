import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from eval_scripts.run_exp037 import (
    extract_prefix,
    load_protocol,
    plan,
    resolved_condition_overrides,
    run_once,
    update_night_checkpoint,
    validate_resume_state,
)


class Exp037RunnerTest(unittest.TestCase):
    def test_runtime_overrides_apply_to_every_condition(self):
        protocol = {
            "injection_config": {"path": "injection.json"},
            "design": {
                "maximum_episode_steps": 500,
                "question_budget": 3,
                "recovery_max_execution_steps": 0,
            },
            "runtime_overrides": {"MAP.MAP_SIZE_CM": 4800},
        }
        for condition in ("normal", "injected", "mechanism"):
            overrides = dict(zip(
                resolved_condition_overrides(protocol, condition, None)[::2],
                resolved_condition_overrides(protocol, condition, None)[1::2],
            ))
            self.assertEqual(overrides["MAP.MAP_SIZE_CM"], "4800")

    def test_technical_failure_is_recorded_for_supervisor(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory) / "artifacts"
            failure = Path(directory) / "failure.json"
            with patch.dict("os.environ", {"MIS_VLN_TREATMENT_FAILURE": str(failure)}), \
                 patch("eval_scripts.run_exp037.execute", return_value=1):
                with self.assertRaisesRegex(RuntimeError, "technical retry failed"):
                    run_once(
                        protocol=load_protocol(), episode_id="181", condition="normal",
                        run_id="failed-run", trial_index=1,
                        artifacts=artifacts, prefix_path=None,
                    )
            record = json.loads(failure.read_text())
        self.assertEqual(record["gate_reason"], "TECHNICAL_RUN_FAILURE")
        self.assertTrue(record["repairable"])

    def test_retry_checkpoint_uses_actual_retry_run_id(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory) / "artifacts"
            primary = artifacts / "runs" / "exp037-r2-ep181-normal"
            primary.mkdir(parents=True)
            checkpoint = Path(directory) / "checkpoint.json"
            checkpoint.write_text(json.dumps({
                "phase": "execute",
                "status": "running",
                "active_run_id": None,
                "evidence": [],
                "next_action": None,
            }))

            def complete_retry(**kwargs):
                trace = artifacts / "runs" / kwargs["run_id"] / "traces" / "episode_trace.jsonl"
                trace.parent.mkdir(parents=True)
                trace.write_text('{"event":"episode_end"}\n')
                return 0

            with patch.dict("os.environ", {"MIS_VLN_NIGHT_CHECKPOINT": str(checkpoint)}), \
                 patch("eval_scripts.run_exp037.execute", side_effect=complete_retry):
                actual_id = run_once(
                    protocol=load_protocol(), episode_id="181", condition="normal",
                    run_id="exp037-r2-ep181-normal", trial_index=31,
                    artifacts=artifacts, prefix_path=None,
                )

            self.assertEqual(actual_id, "exp037-r2-ep181-normal-retry1")
            self.assertEqual(
                json.loads(checkpoint.read_text())["active_run_id"], actual_id
            )

    def test_incomplete_first_retry_advances_to_second_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory) / "artifacts"
            run_id = "exp037-r2-ep181-normal"
            for candidate in (run_id, f"{run_id}-retry1"):
                (artifacts / "runs" / candidate).mkdir(parents=True)

            def complete_retry(**kwargs):
                trace = artifacts / "runs" / kwargs["run_id"] / "traces" / "episode_trace.jsonl"
                trace.parent.mkdir(parents=True)
                trace.write_text('{"event":"episode_end"}\n')
                return 0

            with patch("eval_scripts.run_exp037.execute", side_effect=complete_retry):
                actual_id = run_once(
                    protocol=load_protocol(), episode_id="181", condition="normal",
                    run_id=run_id, trial_index=31,
                    artifacts=artifacts, prefix_path=None,
                )

            self.assertEqual(actual_id, f"{run_id}-retry2")

    def test_night_checkpoint_is_updated_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "checkpoint.json"
            checkpoint.write_text(json.dumps({
                "phase": "report",
                "status": "stopped",
                "active_run_id": None,
                "evidence": [],
                "next_action": None,
            }))
            with patch.dict(
                "os.environ",
                {"MIS_VLN_NIGHT_CHECKPOINT": str(checkpoint)},
            ):
                update_night_checkpoint(
                    active_run_id="exp037-r1-ep765-mechanism",
                    evidence="trial 27 started",
                )
            state = json.loads(checkpoint.read_text())
            self.assertEqual(state["status"], "running")
            self.assertEqual(
                state["active_run_id"], "exp037-r1-ep765-mechanism"
            )
            self.assertEqual(state["evidence"][-1], "trial 27 started")
            self.assertFalse(checkpoint.with_suffix(".json.tmp").exists())

    def test_resume_requires_a_contiguous_completed_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory)
            items = plan(load_protocol())
            for item in items[:2]:
                trace = artifacts / "runs" / item["run_id"] / "traces/episode_trace.jsonl"
                trace.parent.mkdir(parents=True)
                trace.write_text('{"event":"episode_end"}\n')
            self.assertEqual(validate_resume_state(items, artifacts), 3)

            future = artifacts / "runs" / items[3]["run_id"]
            future.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "non-contiguous"):
                validate_resume_state(items, artifacts)

    def test_complete_short_source_is_preserved_without_padding(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.jsonl"
            target = Path(directory) / "prefix.jsonl"
            records = [
                {
                    "event": "language_action_decision",
                    "episode_id": "765",
                    "step": 12,
                    "decision": {"action": "NAVIGATE"},
                    "todo_list_after": [],
                },
                {
                    "event": "vision_action_decision",
                    "episode_id": "765",
                    "step": 13,
                    "bbox": {"action": "STOP"},
                },
                {"event": "episode_end", "episode_id": "765", "step": 13},
            ]
            source.write_text(
                "".join(json.dumps(record) + "\n" for record in records),
                encoding="utf-8",
            )

            _, count = extract_prefix(source, target, 8)

            self.assertEqual(count, 2)
            self.assertEqual(len(target.read_text().splitlines()), 2)

    def test_plan_has_30_balanced_triplets_with_normal_source_first(self):
        items = plan(load_protocol())
        self.assertEqual(len(items), 90)
        self.assertEqual({item["condition"] for item in items}, {"normal", "injected", "mechanism"})
        units = {}
        for item in items:
            units.setdefault((item["replicate"], item["episode_id"]), []).append(item["condition"])
        self.assertEqual(len(units), 30)
        for order in units.values():
            self.assertEqual(order[0], "normal")
            self.assertEqual(set(order), {"normal", "injected", "mechanism"})


if __name__ == "__main__":
    unittest.main()
