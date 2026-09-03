import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp194 import conditional_coverage_audit
from eval_scripts.run_exp194 import load_protocol, prepare_prefix


class Exp194ReplayedNbvInvariantProbeTest(unittest.TestCase):
    def test_protocol_freezes_only_three_decisions_before_live_atomic_chain(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-194")
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], ["1301"])
        self.assertEqual(protocol["replay_contract"]["decision_count"], 3)
        self.assertEqual(protocol["replay_contract"]["atomic_entry_step"], 34)
        self.assertEqual(protocol["replay_contract"]["first_live_step"], 35)
        prefix = prepare_prefix(protocol)
        self.assertEqual(len(prefix.read_text().splitlines()), 3)

    def test_conditional_coverage_accepts_two_locations_without_revision_change(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "traces").mkdir()
            evidence = []
            for index, location in enumerate(("2", "3"), 1):
                evidence.append({
                    "event": "evidence_item_recorded",
                    "evidence_item": {
                        "evidence_id": f"e{index}",
                        "producer": "legacy_landmark_observation_adapter",
                        "provenance": {
                            "visual_coverage_id": "coverage-1",
                            "location_id": location,
                            "spatial_revision": 1,
                        },
                    },
                })
            evidence.append({
                "event": "landmark_belief_snapshot_committed",
                "ask_ready": True,
                "belief_set": {"beliefs": [{
                    "belief_type": "bounded_visual_verification_complete",
                    "supporting_evidence_ids": ["e1", "e2"],
                }]},
            })
            payload = "".join(json.dumps(event) + "\n" for event in evidence)
            trace = root / "traces/episode_trace.jsonl"
            trace.write_text(payload)
            audit = conditional_coverage_audit(
                root, hashlib.sha256(payload.encode()).hexdigest()
            )
            self.assertTrue(audit["valid"])
            self.assertFalse(audit["cross_revision_opportunity"])
            self.assertEqual(audit["cross_revision_result"], "not_applicable")


if __name__ == "__main__":
    unittest.main()
