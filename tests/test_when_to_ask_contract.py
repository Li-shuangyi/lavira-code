import json
from pathlib import Path
import unittest

from eval_scripts.treatment_contract import override_map
from eval_scripts.when_to_ask_contract import (
    compile_trigger_overrides,
    validate_trigger_isolation,
)


def protocol():
    common = {
        "injection_config": {"path": "injection.json"},
        "design": {
            "maximum_episode_steps": 500,
            "question_budget": 3,
        },
        "trigger_contracts": {},
    }
    for condition, enabled, threshold, sources, locations in (
        ("no_ask", False, 3, 2, 2),
        ("first_negative", True, 1, 1, 1),
        ("evidence_quorum", True, 3, 2, 2),
    ):
        common["trigger_contracts"][condition] = {
            "required_config": {
                "LANDMARK_NOT_OBSERVED.ENABLED": enabled,
                "LANDMARK_NOT_OBSERVED.THRESHOLD": threshold,
                "LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES": sources,
                "LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS": locations,
            }
        }
    return common


def belief_protocol():
    candidate = protocol()
    candidate["trigger_contracts"].pop("evidence_quorum")
    candidate["trigger_contracts"]["no_ask"]["required_config"].update({
        "LANDMARK_NOT_OBSERVED.ENABLED": True,
        "LANDMARK_MISMATCH_RECOVERY.ENABLED": False,
    })
    candidate["trigger_contracts"]["first_negative"]["required_config"][
        "LANDMARK_MISMATCH_RECOVERY.ENABLED"
    ] = True
    candidate["trigger_contracts"]["belief_gate"] = {
        "required_config": {
            "LANDMARK_NOT_OBSERVED.ENABLED": True,
            "LANDMARK_NOT_OBSERVED.THRESHOLD": 3,
            "LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES": 2,
            "LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS": 2,
            "LANDMARK_MISMATCH_RECOVERY.ENABLED": True,
        }
    }
    return candidate


class WhenToAskContractTest(unittest.TestCase):
    def test_exp097_protocol_isolated(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "experiment_protocols/exp097_when_to_ask_trigger_contract.json"
        )
        candidate = json.loads(path.read_text(encoding="utf-8"))

        validate_trigger_isolation(candidate)
        self.assertEqual(candidate["design"]["gpu_runs"], 0)
        self.assertEqual(candidate["design"]["api_calls"], 0)

    def test_exp155_belief_protocol_isolated(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "experiment_protocols/exp155_belief_trigger_isolation_contract.json"
        )
        candidate = json.loads(path.read_text(encoding="utf-8"))

        validate_trigger_isolation(candidate)
        self.assertEqual(set(candidate["trigger_contracts"]), {
            "no_ask", "first_negative", "belief_gate",
        })
        self.assertEqual(candidate["design"]["gpu_runs"], 0)
        self.assertEqual(candidate["design"]["api_calls"], 0)

    def test_only_trigger_configuration_varies(self):
        candidate = protocol()

        validate_trigger_isolation(candidate)

        compiled = {
            condition: override_map(compile_trigger_overrides(candidate, condition))
            for condition in candidate["trigger_contracts"]
        }
        for key in (
            "DIALOGUE_RECOVERY.ENABLED",
            "DIALOGUE_RECOVERY.PROVIDER",
            "LANDMARK_MISMATCH_RECOVERY.ENABLED",
            "EVIDENCE_GATE.MODE",
        ):
            self.assertEqual({values[key] for values in compiled.values()}, {
                compiled["evidence_quorum"][key]
            })

    def test_belief_policy_keeps_evidence_on_in_no_ask(self):
        candidate = belief_protocol()

        validate_trigger_isolation(candidate)

        compiled = {
            condition: override_map(compile_trigger_overrides(candidate, condition))
            for condition in candidate["trigger_contracts"]
        }
        self.assertEqual(
            {values["LANDMARK_NOT_OBSERVED.ENABLED"] for values in compiled.values()},
            {"True"},
        )
        self.assertEqual(
            compiled["no_ask"]["LANDMARK_MISMATCH_RECOVERY.ENABLED"],
            "False",
        )
        self.assertEqual(
            compiled["belief_gate"]["LANDMARK_NOT_OBSERVED.THRESHOLD"],
            "3",
        )

    def test_rejects_downstream_drift(self):
        candidate = protocol()
        candidate["trigger_contracts"]["first_negative"]["required_config"][
            "DIALOGUE_RECOVERY.MAX_QUESTIONS"
        ] = 1

        with self.assertRaisesRegex(ValueError, "WHEN_TO_ASK_DOWNSTREAM_DRIFT"):
            validate_trigger_isolation(candidate)

    def test_rejects_unregistered_trigger_threshold(self):
        candidate = protocol()
        candidate["trigger_contracts"]["evidence_quorum"]["required_config"][
            "LANDMARK_NOT_OBSERVED.THRESHOLD"
        ] = 2

        with self.assertRaisesRegex(ValueError, "WHEN_TO_ASK_TRIGGER_MISMATCH"):
            validate_trigger_isolation(candidate)


if __name__ == "__main__":
    unittest.main()
