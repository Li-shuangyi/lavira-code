import unittest

from eval_scripts.aggregate_exp208 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp208 import load_protocol, verify_frozen_sources


class Exp208NbvDispatchRecoveryTest(unittest.TestCase):
    def test_binds_77_valid_sources_and_excludes_ep447_mechanism(self):
        sources = verify_frozen_sources()
        self.assertEqual(len(sources), 77)
        self.assertNotIn("exp208-u26-ep447-mechanism", sources)
        self.assertEqual(
            sources["exp208-u26-ep447-normal"],
            "exp207-u26-ep447-normal",
        )

    def test_preserves_science_and_disables_retry(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-208")
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(
            protocol["resource_envelope"]["maximum_technical_retries"], 0
        )
        self.assertEqual(len(protocol["cohort_selection"]["episode_ids"]), 30)

    def test_source_snapshot_is_current(self):
        protocol = load_protocol()
        self.assertEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )

    def test_partial_composite_contains_only_valid_sources(self):
        summary = build_summary(ROOT / "artifacts")
        self.assertEqual(summary["canonical_runs"], 77)
        self.assertEqual(summary["complete_paired_units"], 25)
        self.assertEqual(
            summary["integrity"]["mechanism_integrity_invalid_runs"], []
        )


if __name__ == "__main__":
    unittest.main()
