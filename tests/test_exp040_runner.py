import json
from pathlib import Path
import tempfile
import unittest
import unittest.mock

from eval_scripts.run_exp037 import resolved_condition_overrides
from eval_scripts.run_exp040 import (
    extract_eligibility_prefix,
    load_protocol,
    plan,
    primary_expansion_gate,
    prepare_pilot_prefix,
    resolved_item_overrides,
    write_primary_gate_failure,
)
from eval_scripts.treatment_contract import override_map, validate_resolved_config
from vlnce_baselines.replay.decision_replay import DecisionReplay


class Exp040RunnerTest(unittest.TestCase):
    def test_primary_gate_failure_targets_active_protocol_for_auto_diagnosis(self):
        protocol = {"protocol_id": "EXP-041"}
        gate = {"runs": [{"status": "contract_valid"}]}
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "failure.json"
            with unittest.mock.patch.dict(
                "os.environ", {"MIS_VLN_TREATMENT_FAILURE": str(target)}
            ):
                write_primary_gate_failure(protocol, gate)
            failure = json.loads(target.read_text())
        self.assertEqual(failure["protocol_id"], "EXP-041")
        self.assertTrue(failure["repairable"])

    def test_pilot_budget_does_not_change_primary_budget(self):
        protocol = load_protocol()
        protocol["integration_pilot"]["maximum_episode_steps"] = 700
        items = plan(protocol)
        pilot = dict(zip(
            resolved_item_overrides(protocol, items[0], Path("/tmp/prefix"))[::2],
            resolved_item_overrides(protocol, items[0], Path("/tmp/prefix"))[1::2],
        ))
        primary = dict(zip(
            resolved_item_overrides(protocol, items[1], Path("/tmp/prefix"))[::2],
            resolved_item_overrides(protocol, items[1], Path("/tmp/prefix"))[1::2],
        ))
        self.assertEqual(pilot["TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS"], "700")
        self.assertEqual(primary["TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS"], "500")

    def test_pilot_is_independent_of_thirty_primary_runs(self):
        items = plan(load_protocol())
        self.assertEqual(len(items), 31)
        self.assertTrue(items[0]["pilot"])
        self.assertEqual(items[0]["run_id"], "exp040-pilot-ep670-mechanism")
        self.assertTrue(all(not item["pilot"] for item in items[1:]))

    def test_contract_compiles_substituted_injected_todo_semantics(self):
        protocol = load_protocol()
        overrides = resolved_condition_overrides(
            protocol, "mechanism", Path("/tmp/prefix.jsonl")
        )
        validate_resolved_config(protocol["treatment_contract"], overrides)
        resolved = override_map(overrides)
        self.assertEqual(
            resolved["LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE"],
            "injected_landmark",
        )
        self.assertEqual(
            resolved["DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK"], "True"
        )

    def test_primary_expansion_gate_requires_complete_lifecycle_for_first_three(self):
        protocol = load_protocol()
        lifecycle = {
            item["name"]: True
            for item in protocol["treatment_contract"]["required_lifecycle"]
        }
        with tempfile.TemporaryDirectory() as directory:
            runs_root = Path(directory)
            for run_id in protocol["primary_expansion_gate"]["run_ids"]:
                run_dir = runs_root / run_id
                (run_dir / "traces").mkdir(parents=True)
                events = [
                    {"event": "episode_start"},
                    *({"event": requirement["event"], **requirement.get("where", {})}
                      for requirement in protocol["treatment_contract"]["required_lifecycle"]),
                    {"event": "episode_end"},
                ]
                (run_dir / "traces" / "episode_trace.jsonl").write_text(
                    "".join(json.dumps(event) + "\n" for event in events)
                )
                # Isolate the stage-gate predicate from config/state parsing.
                (run_dir / "manifest.json").write_text("{}")
            with unittest.mock.patch(
                "eval_scripts.run_exp040.evaluate_run",
                side_effect=[{
                    "operational_complete": True,
                    "contract_valid": True,
                    "lifecycle": lifecycle,
                    "authority_violations": 0,
                }] * 3,
            ):
                self.assertEqual(
                    primary_expansion_gate(protocol, runs_root)["status"], "passed"
                )
            lifecycle["activation"] = False
            with unittest.mock.patch(
                "eval_scripts.run_exp040.evaluate_run",
                side_effect=[{
                    "operational_complete": True,
                    "contract_valid": True,
                    "lifecycle": lifecycle,
                    "authority_violations": 0,
                }] * 3,
            ):
                self.assertEqual(
                    primary_expansion_gate(protocol, runs_root)["status"], "failed"
                )
    def test_eligibility_prefix_stops_at_first_valid_stage(self):
        records = [
            {"event": "language_action_decision", "episode_id": "1", "step": 1,
             "decision": {}, "todo_list_after": [
                 {"content": "Enter room", "status": "pending"},
                 {"content": "Wait by sink", "status": "pending"}]},
            {"event": "vision_action_decision", "episode_id": "1", "step": 2,
             "bbox": {}},
            {"event": "language_action_decision", "episode_id": "1", "step": 3,
             "decision": {}, "todo_list_after": [
                 {"content": "Enter room", "status": "completed"},
                 {"content": "Wait by sink", "status": "pending"}]},
            {"event": "vision_action_decision", "episode_id": "1", "step": 4,
             "bbox": {}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.jsonl"
            target = Path(directory) / "prefix.jsonl"
            source.write_text("".join(json.dumps(item) + "\n" for item in records))
            extract_eligibility_prefix(source, target, "sink")
            selected = [json.loads(line) for line in target.read_text().splitlines()]
        self.assertEqual([item["step"] for item in selected], [1, 2, 3])

    def test_registered_pilot_prefix_enters_live_with_injected_final_todo(self):
        prefix = prepare_pilot_prefix(load_protocol())
        replay = DecisionReplay(str(prefix), mode="prefix_until_exhausted")
        replay.set_todo_landmark_substitution("second sink", "treadmill")
        replay.prepare_episode("670")
        last_language = None
        for decision in replay.decisions:
            taken = replay.take(decision.kind, decision.step)
            if taken.kind == "language":
                last_language = taken
        self.assertFalse(replay.should_replay())
        todos = last_language.todo_list_after
        self.assertTrue(all(item["status"] == "completed" for item in todos[:-1]))
        self.assertEqual(todos[-1]["content"], "Wait by the treadmill")
        self.assertEqual(todos[-1]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
