import unittest

from eval_scripts.aggregate_exp209 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp209 import load_protocol, verify_frozen_sources


class Exp209StaleArrivalRecoveryTest(unittest.TestCase):
    def test_binds_87_valid_sources_and_excludes_incomplete_run(self):
        sources = verify_frozen_sources()
        self.assertEqual(len(sources), 87)
        self.assertNotIn("exp209-u30-ep439-mechanism", sources)

    def test_preserves_science_and_disables_retry(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-209")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(
            protocol["resource_envelope"]["maximum_technical_retries"], 0
        )

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )

    def test_partial_composite_contains_only_valid_sources(self):
        summary = build_summary(ROOT / "artifacts")
        self.assertEqual(summary["canonical_runs"], 87)
        self.assertEqual(summary["complete_paired_units"], 29)
        self.assertEqual(
            summary["integrity"]["mechanism_integrity_invalid_runs"], []
        )


if __name__ == "__main__":
    unittest.main()
