import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp193 import nbv_bucket_arrival_audit
from eval_scripts.run_exp193 import load_protocol


class Exp193NbvBucketArrivalProbeTest(unittest.TestCase):
    def write_run(self, events):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        return root

    def test_design_retains_two_exact_mechanism_counterexamples(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-193")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"], ["655", "1301"]
        )
        self.assertEqual(protocol["design"]["planned_runs"], 2)
        self.assertIn("--only-condition mechanism", protocol["command"])
        self.assertEqual(
            protocol["treatment_contract"]["required_config"]
            ["EVIDENCE_GATE.TERMINAL_BENCHMARK_BEST_EFFORT"],
            "True",
        )

    def test_nbv_audit_requires_one_new_bucket_without_exhaustion(self):
        valid = self.write_run([{
            "event": "visual_reobservation_position_reached",
            "origin_position_bucket": [11, 7],
            "position_bucket": [11, 6],
        }])
        self.assertTrue(nbv_bucket_arrival_audit(valid)["valid"])

        exhausted = self.write_run([
            {
                "event": "visual_reobservation_position_reached",
                "origin_position_bucket": [11, 7],
                "position_bucket": [11, 6],
            },
            {"event": "visual_reobservation_navigation_budget_exhausted"},
        ])
        self.assertFalse(nbv_bucket_arrival_audit(exhausted)["valid"])


if __name__ == "__main__":
    unittest.main()
