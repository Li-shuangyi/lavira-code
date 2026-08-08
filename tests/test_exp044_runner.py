import json
import tempfile
import unittest
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import resolved_condition_overrides
from eval_scripts.run_exp044 import validate_early_ask_pilot
from eval_scripts.run_exp047 import validate_boundary_ask_pilot
from eval_scripts.run_exp048 import validate_replay_exhaustion_ask_pilot
from eval_scripts.run_exp049 import validate_trusted_answer_pilot
from eval_scripts.treatment_contract import override_map, validate_resolved_config


class Exp044RunnerTest(unittest.TestCase):
    def test_exp047_forces_the_registered_eligibility_boundary(self):
        protocol = json.loads(
            (ROOT / "experiment_protocols/exp047_boundary_ask_isolation.json")
            .read_text(encoding="utf-8")
        )
        overrides = resolved_condition_overrides(
            protocol,
            "mechanism",
            ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep187.jsonl",
        )
        validate_resolved_config(protocol["treatment_contract"], overrides)
        self.assertEqual(
            override_map(overrides)[
                "LANDMARK_NOT_OBSERVED.FORCE_AT_ELIGIBILITY_BOUNDARY"
            ],
            "True",
        )

    def test_exp048_forces_the_registered_replay_exhaustion_boundary(self):
        protocol = json.loads(
            (ROOT / "experiment_protocols/exp048_recovery_isolation.json")
            .read_text(encoding="utf-8")
        )
        overrides = resolved_condition_overrides(
            protocol,
            "mechanism",
            ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep187.jsonl",
        )
        validate_resolved_config(protocol["treatment_contract"], overrides)
        resolved = override_map(overrides)
        self.assertEqual(
            resolved[
                "LANDMARK_NOT_OBSERVED.FORCE_AT_REPLAY_EXHAUSTION"
            ],
            "True",
        )
        self.assertEqual(
            resolved[
                "LANDMARK_NOT_OBSERVED.FORCE_AT_ELIGIBILITY_BOUNDARY"
            ],
            "False",
        )

    def test_exp049_trusts_answer_and_disables_clarification_timeout(self):
        protocol = json.loads(
            (ROOT / "experiment_protocols/exp049_trusted_answer_recovery.json")
            .read_text(encoding="utf-8")
        )
        overrides = resolved_condition_overrides(
            protocol,
            "mechanism",
            ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep187.jsonl",
        )
        validate_resolved_config(protocol["treatment_contract"], overrides)
        resolved = override_map(overrides)
        self.assertEqual(resolved["DIALOGUE_RECOVERY.TRUST_ANSWER"], "True")
        self.assertEqual(
            resolved["DIALOGUE_RECOVERY.MAX_EXECUTION_STEPS"], "0"
        )

    def test_first_negative_observation_is_the_registered_query_gate(self):
        protocol = json.loads(
            (ROOT / "experiment_protocols/exp044_early_ask_ablation.json")
            .read_text(encoding="utf-8")
        )
        overrides = resolved_condition_overrides(
            protocol,
            "mechanism",
            ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep181.jsonl",
        )

        validate_resolved_config(protocol["treatment_contract"], overrides)
        resolved = override_map(overrides)
        self.assertEqual(resolved["LANDMARK_NOT_OBSERVED.THRESHOLD"], "1")
        self.assertEqual(resolved["LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES"], "1")
        self.assertEqual(resolved["LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS"], "1")
        self.assertEqual(
            protocol["treatment_contract"]["state_semantics"]
            ["pre_query_autonomous_actions"],
            [],
        )

    def test_pilot_requires_same_step_ask_and_zero_autonomous_actions(self):
        protocol = {"integration_pilot": {"run_id": "pilot"}}
        events = [
            {"event": "landmark_mismatch_opportunity", "step": 12},
            {"event": "landmark_conflict_quorum_recorded", "step": 12},
            {"event": "hypothesis_transition_recorded", "step": 12},
            {"event": "landmark_mismatch_recovery_activated", "step": 12},
            {"event": "autonomous_recovery_assessed", "step": 12, "completed_actions": []},
            {"event": "dialogue_help_requested", "step": 12},
            {"event": "dialogue_execution_validated", "step": 20, "boundary": "replacement_observation"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "pilot/traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            validate_early_ask_pilot(protocol, Path(directory))

            events[5]["step"] = 13
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "EARLY_ASK"):
                validate_early_ask_pilot(protocol, Path(directory))

    def test_exp047_pilot_rejects_a_non_boundary_opportunity(self):
        protocol = {"integration_pilot": {"run_id": "pilot"}}
        events = [
            {"event": "landmark_mismatch_opportunity", "step": 12,
             "source": "language_panorama"},
            {"event": "landmark_conflict_quorum_recorded", "step": 12},
            {"event": "hypothesis_transition_recorded", "step": 12},
            {"event": "landmark_mismatch_recovery_activated", "step": 12},
            {"event": "autonomous_recovery_assessed", "step": 12,
             "completed_actions": []},
            {"event": "dialogue_help_requested", "step": 12},
            {"event": "dialogue_execution_validated", "step": 20,
             "boundary": "replacement_observation"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "pilot/traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "BOUNDARY_ASK"):
                validate_boundary_ask_pilot(protocol, Path(directory))

    def test_exp048_pilot_rejects_a_non_replay_boundary_opportunity(self):
        protocol = {"integration_pilot": {"run_id": "pilot"}}
        events = [
            {"event": "landmark_mismatch_opportunity", "step": 12,
             "source": "vision_frame"},
            {"event": "landmark_conflict_quorum_recorded", "step": 12},
            {"event": "hypothesis_transition_recorded", "step": 12},
            {"event": "landmark_mismatch_recovery_activated", "step": 12},
            {"event": "autonomous_recovery_assessed", "step": 12,
             "completed_actions": []},
            {"event": "dialogue_help_requested", "step": 12},
            {"event": "dialogue_execution_validated", "step": 20,
             "boundary": "replacement_observation"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "pilot/traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "REPLAY_EXHAUSTION"):
                validate_replay_exhaustion_ask_pilot(
                    protocol, Path(directory)
                )

    def test_exp049_pilot_requires_confirmed_answer(self):
        protocol = {"integration_pilot": {"run_id": "pilot"}}
        events = [
            {"event": "landmark_mismatch_opportunity", "step": 12,
             "source": "replay_exhaustion_boundary"},
            {"event": "landmark_conflict_quorum_recorded", "step": 12},
            {"event": "hypothesis_transition_recorded", "step": 12},
            {"event": "landmark_mismatch_recovery_activated", "step": 12},
            {"event": "autonomous_recovery_assessed", "step": 12,
             "completed_actions": []},
            {"event": "dialogue_help_requested", "step": 12},
            {"event": "dialogue_facts_updated", "step": 12,
             "fact_status": "provisional",
             "instruction_patch": {"status": "provisional"}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "pilot/traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "TRUSTED_ANSWER"):
                validate_trusted_answer_pilot(protocol, Path(directory))

            events[-1]["fact_status"] = "confirmed"
            events[-1]["instruction_patch"]["status"] = "confirmed"
            trace.write_text(
                "\n".join(json.dumps(event) for event in events) + "\n",
                encoding="utf-8",
            )
            validate_trusted_answer_pilot(protocol, Path(directory))


if __name__ == "__main__":
    unittest.main()
