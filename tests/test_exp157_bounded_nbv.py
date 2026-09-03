import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.verify_exp157_smoke import bounded_nbv_valid
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp157_bounded_nbv_full_system_30x3.json"


class Exp157BoundedNbvTest(unittest.TestCase):
    def test_protocol_preserves_full_system_comparison_and_frozen_cohort(self):
        protocol = json.loads(PROTOCOL.read_text())
        self.assertEqual(set(protocol["conditions"]), {"normal", "injected", "mechanism"})
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], [
            "371", "743", "531", "362", "739", "1061", "207", "116", "810", "1307",
            "821", "1406", "244", "1133", "479", "677", "156", "1056", "150", "576",
            "1284", "1087", "550", "1092", "655", "447", "140", "1142", "432", "439",
        ])
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        assert_frozen_experiment_snapshot(self, "EXP-157")

    def write_run(self, events):
        temp = TemporaryDirectory()
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        self.addCleanup(temp.cleanup)
        return root

    def test_smoke_rejects_fourth_unreached_position_attempt(self):
        events = [{"event": "visual_reobservation_requested", "request": {"kind": "local_next_best_view"}}]
        events += [
            {"event": "visual_reobservation_deferred", "deferred_attempts": attempt}
            for attempt in range(1, 5)
        ]
        self.assertFalse(bounded_nbv_valid(self.write_run(events)))

    def test_smoke_accepts_three_attempt_exhaustion_and_immediate_close(self):
        events = [{"event": "visual_reobservation_requested", "request": {"kind": "local_next_best_view"}}]
        events += [
            {"event": "visual_reobservation_deferred", "deferred_attempts": attempt}
            for attempt in range(1, 4)
        ]
        events += [
            {"event": "visual_source_unavailable", "reason": "next_best_view_not_reached"},
            {"event": "bounded_visual_search_terminated"},
            {"event": "episode_end"},
        ]
        self.assertTrue(bounded_nbv_valid(self.write_run(events)))

    def test_smoke_rejects_landmark_search_after_termination(self):
        events = [
            {"event": "bounded_visual_search_terminated"},
            {"event": "language_action_decision"},
            {"event": "episode_end"},
        ]
        self.assertFalse(bounded_nbv_valid(self.write_run(events)))


if __name__ == "__main__":
    unittest.main()
