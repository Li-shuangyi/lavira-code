import unittest

from eval_scripts.run_exp201 import load_protocol


class Exp201OomTechnicalRetryTest(unittest.TestCase):
    def test_retry_preserves_science_and_reduces_only_concurrency(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-201")
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 0)
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertEqual(
            protocol["evaluation_contract"]["primary_comparison"],
            {"treatment": "mechanism", "control": "injected"},
        )
        self.assertTrue(all(
            condition["source_protocol"] == "EXP-201"
            for condition in protocol["evaluation_contract"]["conditions"].values()
        ))


if __name__ == "__main__":
    unittest.main()
