import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.verify_exp158_smoke import visual_terminal_composition_valid
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp158_terminal_visual_composed_30x3.json"


class Exp158TerminalVisualCompositionTest(unittest.TestCase):
    def write_run(self, events):
        temp = TemporaryDirectory()
        root = Path(temp.name)
        (root / "traces").mkdir()
        (root / "traces/episode_trace.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events)
        )
        self.addCleanup(temp.cleanup)
        return root

    def test_protocol_preserves_full_system_comparison_and_frozen_cohort(self):
        protocol = json.loads(PROTOCOL.read_text())
        self.assertEqual(set(protocol["conditions"]), {
            "normal", "injected", "mechanism"
        })
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], [
            "371", "743", "531", "362", "739", "1061", "207", "116",
            "810", "1307", "821", "1406", "244", "1133", "479", "677",
            "156", "1056", "150", "576", "1284", "1087", "550", "1092",
            "655", "447", "140", "1142", "432", "439",
        ])
        self.assertEqual(protocol["design"]["planned_runs"], 90)
        assert_frozen_experiment_snapshot(self, "EXP-158")

    def test_pending_visual_discriminator_vetoes_failure_termination(self):
        events = [
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "terminal_failure_deferred_for_visual_discriminator",
             "request_kind": "local_next_best_view"},
            {"event": "visual_reobservation_deferred", "deferred_attempts": 1},
            {"event": "visual_reobservation_deferred", "deferred_attempts": 2},
            {"event": "visual_reobservation_deferred", "deferred_attempts": 3},
            {"event": "visual_source_unavailable",
             "reason": "next_best_view_not_reached"},
            {"event": "bounded_visual_search_terminated"},
            {"event": "episode_end"},
        ]
        self.assertTrue(visual_terminal_composition_valid(self.write_run(events)))

    def test_pending_visual_discriminator_rejects_failure_termination(self):
        events = [
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "terminal_stop_budget_exhausted"},
            {"event": "episode_end"},
        ]
        self.assertFalse(visual_terminal_composition_valid(self.write_run(events)))

    def test_new_position_observation_closes_pending_request(self):
        events = [
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "atomic_landmark_observation"},
            {"event": "visual_reobservation_requested", "request": {
                "kind": "exhausted"
            }},
            {"event": "episode_end"},
        ]
        self.assertTrue(visual_terminal_composition_valid(self.write_run(events)))


if __name__ == "__main__":
    unittest.main()
