import unittest

from eval_scripts.aggregate_exp207 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp207 import load_protocol, verify_frozen_sources


class Exp207MigrationRecoveryTest(unittest.TestCase):
    def test_binds_only_64_accepted_sources(self):
        sources = verify_frozen_sources()
        self.assertEqual(len(sources), 64)
        self.assertNotIn("exp207-u22-ep1087-injected", sources)
        self.assertEqual(
            sources["exp207-u22-ep1087-normal"],
            "exp206-u22-ep1087-normal",
        )

    def test_preserves_science_and_disables_retry(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-207")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 0)
        self.assertEqual(len(protocol["cohort_selection"]["episode_ids"]), 30)

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(source_fingerprint(protocol), protocol["code_snapshot"]["sha256"])

    def test_partial_composite_is_exact(self):
        summary = build_summary(ROOT / "artifacts")
        self.assertEqual(summary["canonical_runs"], 64)
        self.assertEqual(summary["complete_paired_units"], 21)


if __name__ == "__main__":
    unittest.main()
