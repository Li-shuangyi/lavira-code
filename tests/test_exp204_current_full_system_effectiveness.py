import unittest

from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp204 import load_protocol


class Exp204CurrentFullSystemEffectivenessTest(unittest.TestCase):
    def test_protocol_combines_current_runtime_with_frozen_population(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-204")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(len(protocol["cohort_selection"]["episode_ids"]), 30)
        self.assertEqual(len(protocol["population_injection_blueprints"]), 30)
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertIsNone(protocol["resource_envelope"]["scientific_deadline"])

    def test_three_conditions_are_fresh_and_population_sized(self):
        protocol = load_protocol()
        self.assertEqual(protocol["evaluation_contract"]["expected_units"], 30)
        self.assertTrue(all(
            condition["source_protocol"] == "EXP-204"
            and condition["expected_runs"] == 30
            and condition["frozen"] is False
            for condition in protocol["evaluation_contract"]["conditions"].values()
        ))
        self.assertEqual(
            protocol["evaluation_contract"]["primary_comparison"],
            {"treatment": "mechanism", "control": "injected"},
        )

    def test_one_technical_retry_is_reserved_for_operational_failure(self):
        protocol = load_protocol()
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 1)
        self.assertEqual(protocol["technical_retry"]["scope"], "experiment_wide")
        self.assertIn("API/GPU operational incompleteness", protocol["stopping_rule"])

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )


if __name__ == "__main__":
    unittest.main()
