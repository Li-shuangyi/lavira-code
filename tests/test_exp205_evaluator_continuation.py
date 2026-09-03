import unittest

from eval_scripts.aggregate_exp205 import ask_lifecycle_valid, build_summary
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp205 import load_protocol
from eval_scripts.exp009_common import ROOT


class Exp205EvaluatorContinuationTest(unittest.TestCase):
    def test_ready_ask_transaction_does_not_require_stop_opportunity(self):
        audit = {
            "ready_snapshots": 1,
            "questions": 1,
            "lifecycle": {
                "activation": True,
                "answer_confirmed": True,
                "objective_replaced": True,
                "route_invalidated": True,
                "replacement_stop_executed": False,
            },
        }
        self.assertTrue(ask_lifecycle_valid(audit))

    def test_protocol_preserves_population_and_skips_only_reused_unit(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-205")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(len(protocol["cohort_selection"]["episode_ids"]), 30)
        self.assertEqual(protocol["cohort_selection"]["episode_ids"][0], "371")
        self.assertEqual(protocol["evaluation_contract"]["expected_units"], 30)

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(source_fingerprint(protocol), protocol["code_snapshot"]["sha256"])

    def test_immutable_exp204_counterexample_now_passes(self):
        summary = build_summary(ROOT / "artifacts")
        audit = summary["mechanism_integrity_audits"]["exp205-u01-ep371-mechanism"]
        self.assertTrue(audit["valid"])
        self.assertEqual(summary["canonical_runs"], 3)
        self.assertEqual(summary["complete_paired_units"], 1)


if __name__ == "__main__":
    unittest.main()
