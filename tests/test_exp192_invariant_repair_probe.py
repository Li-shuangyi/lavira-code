import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp192 import (
    coverage_transaction_audit,
    terminal_closure_audit,
)
from eval_scripts.run_exp192 import load_protocol


class Exp192InvariantRepairProbeTest(unittest.TestCase):
    def write_run(self, events):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        return root

    def test_design_is_two_exact_mechanism_counterexamples(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-192")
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

    def test_coverage_audit_requires_one_transaction_across_revisions(self):
        evidence = []
        for index, revision in enumerate((1, 2), 1):
            evidence.append({
                "event": "evidence_item_recorded",
                "evidence_item": {
                    "evidence_id": f"negative:{index}",
                    "producer": "legacy_landmark_observation_adapter",
                    "provenance": {
                        "visual_coverage_id": "coverage:current",
                        "spatial_revision": revision,
                    },
                },
            })
        evidence.append({
            "event": "landmark_belief_snapshot_committed",
            "ask_ready": True,
            "belief_set": {"beliefs": [{
                "belief_type": "bounded_visual_verification_complete",
                "supporting_evidence_ids": ["negative:1", "negative:2"],
            }]},
        })

        self.assertTrue(coverage_transaction_audit(self.write_run(evidence))["valid"])
        evidence[1]["evidence_item"]["provenance"]["visual_coverage_id"] = "coverage:old"
        self.assertFalse(coverage_transaction_audit(self.write_run(evidence))["valid"])

    def test_terminal_audit_rejects_best_effort_spatial_bypass(self):
        run = self.write_run([{
            "event": "enforced_gate_disposition",
            "candidate_action": "STOP",
            "gate_decision": "allow",
            "proposal_id": "proposal:unsafe",
            "missing_evidence": ["spatial_terminal_support"],
            "reason_codes": ["best_effort_residual_uncertainty"],
            "final_disposition": "best_effort_residual_uncertainty",
        }])

        self.assertFalse(terminal_closure_audit(run)["valid"])

    def test_terminal_audit_accepts_safe_failure(self):
        run = self.write_run([{
            "event": "enforced_gate_disposition",
            "candidate_action": "STOP",
            "gate_decision": "terminate",
            "missing_evidence": ["spatial_terminal_support"],
            "final_disposition": "terminal_verification_safe_failure",
        }])

        self.assertTrue(terminal_closure_audit(run)["valid"])


if __name__ == "__main__":
    unittest.main()
