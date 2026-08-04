import json
from pathlib import Path
import tempfile
import unittest

from eval_scripts.treatment_contract import (
    TreatmentContractError,
    evaluate_run,
    population_gate,
    validate_resolved_config,
)


def protocol(pilots=("pilot-1",)):
    return {
        "protocol_id": "EXP-TEST",
        "treatment_contract": {
            "schema_version": 1,
            "condition": "mechanism",
            "required_config": {
                "INJECTION.ENABLED": "True",
                "LANDMARK_NOT_OBSERVED.ENABLED": "True",
                "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE": "original_landmark",
            },
            "state_semantics": {
                "relevance_landmark_role": "original_landmark",
                "observation_target_role": "injected_landmark",
            },
            "pilot_run_ids": list(pilots),
            "required_lifecycle": [
                {"name": "opportunity", "event": "landmark_mismatch_opportunity"},
                {"name": "activation", "event": "landmark_mismatch_recovery_activated"},
                {"name": "question", "event": "dialogue_help_requested"},
                {"name": "replacement", "event": "dialogue_execution_validated", "where": {"boundary": "replacement_observation"}},
            ],
        },
    }


def write_run(root: Path, run_id: str, *, complete=True, delivered=True,
              relevance="original", observation="injected"):
    run = root / run_id
    (run / "traces").mkdir(parents=True)
    (run / "manifest.json").write_text(json.dumps({"run": {"config_overrides": [
        "INJECTION.ENABLED", "True",
        "LANDMARK_NOT_OBSERVED.ENABLED", "True",
        "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE", "original_landmark",
    ]}}))
    events = [{
        "event": "episode_start",
        "instruction_injection": {"injection": {
            "original_landmark": "original", "injected_landmark": "injected",
        }},
        "landmark_not_observed_detector": {
            "relevance_landmark": relevance, "landmark": observation,
        },
    }]
    if delivered:
        events += [
            {"event": "landmark_mismatch_opportunity"},
            {"event": "landmark_mismatch_recovery_activated"},
            {"event": "dialogue_help_requested"},
            {"event": "dialogue_execution_validated", "boundary": "replacement_observation"},
        ]
    if complete:
        events.append({"event": "episode_end"})
    (run / "traces" / "episode_trace.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events)
    )
    return run


class TreatmentContractTest(unittest.TestCase):
    def test_config_mutation_fails_before_execution(self):
        with self.assertRaisesRegex(TreatmentContractError, "CONFIG_MISMATCH"):
            validate_resolved_config(
                protocol()["treatment_contract"],
                ["INJECTION.ENABLED", "True", "LANDMARK_NOT_OBSERVED.ENABLED", "False"],
            )

    def test_state_role_must_match_required_runtime_config(self):
        contract = protocol()["treatment_contract"]
        contract["required_config"][
            "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE"
        ] = "injected_landmark"
        with self.assertRaisesRegex(
            TreatmentContractError, "CONTRACT_STATE_CONFIG_MISMATCH"
        ):
            validate_resolved_config(contract, [])

    def test_substituted_replay_todo_state_is_verified_from_episode_start(self):
        contract = protocol()
        treatment = contract["treatment_contract"]
        treatment["required_config"].update({
            "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE": "injected_landmark",
            "DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK": "True",
        })
        treatment["state_semantics"].update({
            "relevance_landmark_role": "injected_landmark",
            "replay_todo_landmark_role": "injected_landmark",
            "replay_evidence_policy": "no_treatment_authority",
        })
        with tempfile.TemporaryDirectory() as directory:
            run = write_run(Path(directory), "pilot-1", relevance="injected")
            manifest = json.loads((run / "manifest.json").read_text())
            manifest["run"]["config_overrides"] += [
                "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE", "injected_landmark",
                "DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK", "True",
            ]
            (run / "manifest.json").write_text(json.dumps(manifest))
            trace = run / "traces/episode_trace.jsonl"
            events = [json.loads(line) for line in trace.read_text().splitlines()]
            events[0]["decision_replay"] = {"todo_landmark_substitution": {
                "original": "original", "injected": "injected",
            }}
            trace.write_text("".join(json.dumps(event) + "\n" for event in events))
            result = evaluate_run(contract, run)
        self.assertEqual(result["status"], "delivered")

    def test_original_todo_stage_and_injected_observation_target_are_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            result = evaluate_run(protocol(), write_run(Path(directory), "pilot-1"))
        self.assertEqual(result["status"], "delivered")
        self.assertTrue(result["treatment_delivered"])

    def test_replay_state_semantic_mismatch_is_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            result = evaluate_run(
                protocol(),
                write_run(Path(directory), "pilot-1", relevance="injected"),
            )
        self.assertEqual(result["status"], "invalid")
        self.assertIn("STATE_RELEVANCE_LANDMARK_MISMATCH", result["failures"])

    def test_episode_end_without_lifecycle_is_not_delivered(self):
        with tempfile.TemporaryDirectory() as directory:
            result = evaluate_run(
                protocol(), write_run(Path(directory), "pilot-1", delivered=False)
            )
        self.assertTrue(result["operational_complete"])
        self.assertEqual(result["status"], "not_delivered")

    def test_population_requires_all_pilots_complete_and_one_delivered(self):
        contract = protocol(("pilot-1", "pilot-2"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_run(root, "pilot-1")
            self.assertEqual(population_gate(contract, root)["status"], "pending")
            write_run(root, "pilot-2", delivered=False)
            gate = population_gate(contract, root)
        self.assertEqual(gate["status"], "passed")
        self.assertEqual(gate["delivered_pilots"], 1)

    def test_population_fails_when_complete_pilots_never_deliver(self):
        contract = protocol(("pilot-1", "pilot-2"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_run(root, "pilot-1", delivered=False)
            write_run(root, "pilot-2", delivered=False)
            gate = population_gate(contract, root)
        self.assertEqual(gate["status"], "failed")
        self.assertEqual(gate["reason"], "PILOT_TREATMENT_NOT_DELIVERED")

    def test_completed_retry_satisfies_registered_pilot_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_run(root, "pilot-1", complete=False, delivered=False)
            write_run(root, "pilot-1-retry1")
            gate = population_gate(protocol(), root)
        self.assertEqual(gate["status"], "passed")
        self.assertEqual(gate["pilots"][0]["run_id"], "pilot-1-retry1")
        self.assertTrue(gate["pilots"][0]["delivery_required"])


if __name__ == "__main__":
    unittest.main()
