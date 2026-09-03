import unittest

from eval_scripts.aggregate_exp206 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp206 import load_protocol, verify_frozen_sources


class Exp206ApiRecoveryTest(unittest.TestCase):
    def test_binds_completed_sources_and_arrearage_failure(self):
        sources = verify_frozen_sources()
        self.assertEqual(len(sources), 23)
        self.assertNotIn("exp206-u08-ep116-normal", sources)
        self.assertEqual(
            sources["exp206-u08-ep116-injected"],
            "exp205-u08-ep116-injected",
        )

    def test_preserves_science_and_disables_further_retry(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-206")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 0)
        self.assertEqual(len(protocol["cohort_selection"]["episode_ids"]), 30)

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(source_fingerprint(protocol), protocol["code_snapshot"]["sha256"])

    def test_partial_composite_contains_only_accepted_terminal_runs(self):
        summary = build_summary(ROOT / "artifacts")
        self.assertGreaterEqual(summary["canonical_runs"], 23)
        self.assertGreaterEqual(summary["complete_paired_units"], 7)
        self.assertNotIn(
            "exp205-u08-ep116-normal",
            summary["run_source_map"].values(),
        )


if __name__ == "__main__":
    unittest.main()
