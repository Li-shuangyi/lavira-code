import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp173 import nbv_authority_audit
from eval_scripts.run_exp173 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp173NbvAuthoritySmokeTest(unittest.TestCase):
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
        self.assertEqual(protocol["protocol_id"], "EXP-173")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "432"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)

    def test_source_snapshot_matches_precommit(self):
        assert_frozen_experiment_snapshot(self, "EXP-173")

    def test_nbv_dispatch_must_precede_deferral(self):
        run = self.write_run([
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "visual_reobservation_deferred", "deferred_attempts": 1},
            {"event": "episode_end"},
        ])
        self.assertFalse(nbv_authority_audit(run)["delivery_valid"])

    def test_visual_exhaustion_cannot_end_episode(self):
        run = self.write_run([
            {"event": "visual_reobservation_navigation_dispatched"},
            {"event": "visual_reobservation_deferred", "deferred_attempts": 1},
            {"event": "bounded_visual_search_terminated",
             "episode_terminated": False},
            {"event": "episode_end"},
        ])
        self.assertFalse(
            nbv_authority_audit(run)["visual_subflow_did_not_end_episode"]
        )

    def test_bound_dispatch_and_continuation_pass(self):
        run = self.write_run([
            {"event": "visual_reobservation_requested", "request": {
                "kind": "local_next_best_view"
            }},
            {"event": "visual_reobservation_navigation_dispatched"},
            {"event": "atomic_landmark_observation"},
            {"event": "bounded_visual_search_terminated",
             "episode_terminated": False},
            {"event": "language_action_decision"},
            {"event": "episode_end"},
        ])
        self.assertTrue(nbv_authority_audit(run)["delivery_valid"])


if __name__ == "__main__":
    unittest.main()
