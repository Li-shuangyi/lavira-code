import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp175 import terminal_spatial_support_audit
from eval_scripts.run_exp175 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp175SpatialTerminalStopSmokeTest(unittest.TestCase):
    def write_run(self, events):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        return root

    def test_design_remains_three_condition_three_unit_smoke(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-175")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "432"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)

    def test_source_snapshot_matches_precommit(self):
        assert_frozen_experiment_snapshot(self, "EXP-175")

    def test_rejects_exp174_visible_plus_continuity_stop(self):
        run = self.write_run([{
            "event": "enforced_gate_disposition",
            "candidate_action": "STOP",
            "gate_decision": "allow",
            "reason_codes": [
                "evidence_supported",
                "fresh_temporal_continuity",
                "target_visible",
            ],
        }])
        self.assertFalse(terminal_spatial_support_audit(run)["valid"])

    def test_accepts_visible_plus_near_stop(self):
        run = self.write_run([{
            "event": "enforced_gate_disposition",
            "candidate_action": "STOP",
            "gate_decision": "allow",
            "reason_codes": [
                "evidence_supported",
                "proximity_near",
                "target_visible",
            ],
        }])
        self.assertTrue(terminal_spatial_support_audit(run)["valid"])

    def test_empty_stop_audit_is_valid_but_not_an_opportunity(self):
        audit = terminal_spatial_support_audit(self.write_run([]))
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["allowed_stops"], [])


if __name__ == "__main__":
    unittest.main()
