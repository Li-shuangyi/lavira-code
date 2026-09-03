import json
import tempfile
import unittest
from pathlib import Path

from eval_scripts.aggregate_exp176 import budget_audit


class Exp176NbvTotalBudgetProbeTest(unittest.TestCase):
    def test_shared_budget_must_resolve_before_episode_end(self):
        events = [
            {"event": "atomic_landmark_observation", "position_bucket": [10, 3]},
            {"event": "visual_reobservation_navigation_dispatched"},
            {
                "event": "visual_reobservation_navigation_budget_exhausted",
                "max_navigation_actions": 20,
                "navigation_actions_used": 20,
            },
            {
                "event": "visual_source_unavailable",
                "reason": "next_best_view_navigation_budget_exhausted",
            },
            {"event": "episode_end"},
        ]
        with tempfile.TemporaryDirectory() as temporary:
            trace = Path(temporary) / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text("\n".join(json.dumps(event) for event in events))
            audit = budget_audit(Path(temporary))
        self.assertTrue(audit["valid"])
        self.assertTrue(audit["resolved_before_episode_end"])

    def test_episode_end_before_budget_resolution_fails(self):
        events = [
            {"event": "visual_reobservation_navigation_dispatched"},
            {"event": "episode_end"},
        ]
        with tempfile.TemporaryDirectory() as temporary:
            trace = Path(temporary) / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text("\n".join(json.dumps(event) for event in events))
            audit = budget_audit(Path(temporary))
        self.assertFalse(audit["valid"])


if __name__ == "__main__":
    unittest.main()
