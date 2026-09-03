import json
import tempfile
import unittest
from pathlib import Path

from eval_scripts.aggregate_exp169 import record


class Exp169CanonicalGroundingAuditTest(unittest.TestCase):
    def _run(self, events):
        root = Path(tempfile.mkdtemp())
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in events)
        )
        (root / "state_isolation.json").write_text('{"valid": true}\n')
        return record(root)

    def test_proposal_bound_arrival_is_valid_canonical_grounding(self):
        result = self._run([
            {
                "event": "route_prerequisite_grounded_from_arrival",
                "objective_id": "objective:1:0",
                "route_version": 0,
                "evidence_ids": ["vision-proposal:p1", "navigation-arrival:p1"],
            },
            {"event": "atomic_landmark_observation"},
            {
                "event": "landmark_belief_snapshot_committed",
                "ask_ready": False,
                "belief_set": {"beliefs": []},
            },
            {"event": "episode_end", "episode_id": "1"},
        ])
        self.assertTrue(result["grounding_delivered"])
        self.assertEqual(
            result["grounding_provenance"]["proposal_bound_arrival"],
            1,
        )

    def test_arrival_without_evidence_pair_is_not_grounding(self):
        result = self._run([
            {
                "event": "route_prerequisite_grounded_from_arrival",
                "objective_id": "objective:1:0",
                "route_version": 0,
                "evidence_ids": ["vision-proposal:p1"],
            },
            {"event": "episode_end", "episode_id": "1"},
        ])
        self.assertFalse(result["grounding_delivered"])


if __name__ == "__main__":
    unittest.main()
