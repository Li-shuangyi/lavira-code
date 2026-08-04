import unittest

from eval_scripts.run_exp037 import resolved_condition_overrides
from eval_scripts.run_exp039 import load_protocol, plan
from eval_scripts.treatment_contract import override_map, validate_resolved_config


class Exp039RunnerTest(unittest.TestCase):
    def test_three_registered_pilots_are_first(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(len(items), 30)
        self.assertEqual(
            [item["run_id"] for item in items[:3]],
            protocol["treatment_contract"]["pilot_run_ids"],
        )

    def test_contract_compiles_into_resolved_runner_config(self):
        protocol = load_protocol()
        overrides = resolved_condition_overrides(
            protocol, "mechanism", __import__("pathlib").Path("/tmp/prefix.jsonl")
        )
        validate_resolved_config(protocol["treatment_contract"], overrides)
        self.assertEqual(
            override_map(overrides)[
                "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE"
            ],
            "original_landmark",
        )


if __name__ == "__main__":
    unittest.main()
