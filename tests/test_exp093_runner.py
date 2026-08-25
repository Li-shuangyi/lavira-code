import json
from pathlib import Path
import tempfile
import unittest

from eval_scripts import aggregate_exp093, run_exp087, run_exp093
from eval_scripts.evaluation_contract import validate_evaluation_contract


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp093_immediate_ask_conflict_gate.json"
LOCAL_SUCCESSOR = ROOT / "experiment_protocols/exp094_local_immediate_ask_conflict_gate.json"
TRIGGER_REPAIR = ROOT / "experiment_protocols/exp095_conflict_trigger_semantics_repair.json"
EXIT_SEMANTICS_REPAIR = ROOT / "experiment_protocols/exp096_scientific_verdict_exit_semantics.json"


class Exp093RunnerTest(unittest.TestCase):
    def _gates(self, episode_id, events):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "traces").mkdir()
            (root / "traces/episode_trace.jsonl").write_text(
                "".join(json.dumps(event) + "\n" for event in events)
            )
            return aggregate_exp093.lifecycle_gates(
                {"episode_id": episode_id}, root
            )

    def test_plan_has_only_three_fresh_mechanism_runs(self):
        protocol = json.loads(PROTOCOL.read_text())
        units = run_exp093.plan(protocol)

        self.assertEqual([unit["episode_id"] for unit in units], ["531", "1092", "447"])
        self.assertTrue(all(unit["conditions"] == ("mechanism",) for unit in units))
        self.assertEqual(protocol["resource_envelope"]["runs"], 3)
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 1)
        self.assertNotIn("30", protocol["design"].values())

    def test_controls_are_frozen_exp092_runs(self):
        protocol = json.loads(PROTOCOL.read_text())
        contract = validate_evaluation_contract(protocol)

        self.assertEqual(contract["conditions"]["normal"]["source_protocol"], "EXP-092")
        self.assertEqual(contract["conditions"]["injected"]["source_protocol"], "EXP-092")
        self.assertTrue(contract["conditions"]["normal"]["frozen"])
        self.assertTrue(contract["conditions"]["injected"]["frozen"])
        self.assertEqual(
            protocol["historical_controls"]["447"]["injected"],
            "exp092-u26-ep447-injected",
        )

    def test_execution_is_remote_systemd_owned(self):
        protocol = json.loads(PROTOCOL.read_text())

        self.assertEqual(protocol["execution"]["host"], "nj-server-2")
        self.assertIn("systemd", protocol["execution"]["owner"])
        self.assertEqual(protocol["design"]["worker_count"], 1)

    def test_local_successor_changes_only_execution_identity(self):
        original = json.loads(PROTOCOL.read_text())
        successor = json.loads(LOCAL_SUCCESSOR.read_text())

        self.assertEqual(successor["protocol_id"], "EXP-094")
        self.assertEqual(successor["cohort_selection"], original["cohort_selection"])
        self.assertEqual(successor["historical_controls"], original["historical_controls"])
        self.assertEqual(successor["treatment_contract"]["required_config"], original["treatment_contract"]["required_config"])
        self.assertEqual(successor["code_snapshot"], original["code_snapshot"])
        self.assertEqual(successor["execution"]["host"], "local")
        self.assertEqual(successor["execution"]["required_environment"]["CUDA_VISIBLE_DEVICES"], "0")
        self.assertIn("mis-vln-codex-night.service", successor["execution"]["owner"])

    def test_negative_control_allows_ask_from_registered_mismatch_trigger(self):
        gates = self._gates("531", [
            {"event": "landmark_not_observed"},
            {"event": "landmark_mismatch_recovery_activated"},
            {"event": "dialogue_help_requested"},
            {"event": "episode_end"},
        ])

        self.assertTrue(all(gates.values()))

    def test_negative_control_rejects_ask_without_registered_trigger(self):
        gates = self._gates("531", [
            {"event": "dialogue_help_requested"},
            {"event": "episode_end"},
        ])

        self.assertFalse(gates["negative_control_asks_have_registered_trigger"])

    def test_registered_nondelivery_can_be_recorded_as_experiment_result(self):
        treatment = {"delivery_required": True, "treatment_delivered": False}

        self.assertTrue(run_exp087.treatment_nondelivery_fails({}, treatment))
        self.assertFalse(run_exp087.treatment_nondelivery_fails(
            {"treatment_nondelivery_policy": "record_outcome"}, treatment
        ))

    def test_complete_lifecycle_gate_failure_uses_nondelivery_policy(self):
        self.assertTrue(aggregate_exp093.lifecycle_gate_failure_fails(
            {}, complete=True, gates_valid=False
        ))
        self.assertFalse(aggregate_exp093.lifecycle_gate_failure_fails(
            {"treatment_nondelivery_policy": "record_outcome"},
            complete=True,
            gates_valid=False,
        ))
        self.assertFalse(aggregate_exp093.lifecycle_gate_failure_fails(
            {}, complete=False, gates_valid=False
        ))

    def test_trigger_repair_preserves_conflict_gates_and_records_nondelivery(self):
        protocol = json.loads(TRIGGER_REPAIR.read_text())
        lifecycle = {
            item["event"] for item in protocol["treatment_contract"]["required_lifecycle"]
        }

        self.assertEqual(protocol["treatment_nondelivery_policy"], "record_outcome")
        self.assertIn("landmark_evidence_conflict_detected", lifecycle)
        self.assertIn("dialogue_help_requested", lifecycle)
        self.assertIn("confirmed_instruction_patch_applied", lifecycle)
        self.assertEqual(
            protocol["evaluation_contract"]["conditions"]["mechanism"]["source_protocol"],
            "EXP-095",
        )

    def test_exit_semantics_repair_is_aggregate_only(self):
        protocol = json.loads(EXIT_SEMANTICS_REPAIR.read_text())

        self.assertEqual(protocol["source_protocols"], ["EXP-095"])
        self.assertEqual(protocol["design"]["operation"], "aggregate_only")
        self.assertEqual(protocol["design"]["gpu_runs"], 0)
        self.assertEqual(protocol["design"]["api_calls"], 0)
        self.assertIn("eval_scripts.aggregate_exp093", protocol["command"])


if __name__ == "__main__":
    unittest.main()
