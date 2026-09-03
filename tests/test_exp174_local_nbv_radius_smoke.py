import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp174 import nbv_locality_audit
from eval_scripts.run_exp174 import load_protocol
from tests.experiment_snapshot import assert_frozen_experiment_snapshot


class Exp174LocalNbvRadiusSmokeTest(unittest.TestCase):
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
        self.assertEqual(protocol["protocol_id"], "EXP-174")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1056", "655", "432"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 9)

    def test_source_snapshot_matches_precommit(self):
        assert_frozen_experiment_snapshot(self, "EXP-174")

    def test_rejects_exp173_four_meter_nbv(self):
        run = self.write_run([{
            "event": "visual_reobservation_navigation_dispatched",
            "step": 211,
            "origin_agent_map": [151, 308],
            "target_map": [228, 277],
            "distance_cells": 83.006,
            "max_distance_cells": 20,
        }])
        self.assertFalse(nbv_locality_audit(run)["valid"])

    def test_accepts_independently_recomputed_local_nbv(self):
        run = self.write_run([{
            "event": "visual_reobservation_navigation_dispatched",
            "step": 211,
            "origin_agent_map": [151, 308],
            "target_map": [169, 301],
            "distance_cells": 19.313207915827967,
            "max_distance_cells": 20,
        }])
        self.assertTrue(nbv_locality_audit(run)["valid"])

    def test_missing_locality_metadata_fails_closed(self):
        run = self.write_run([{
            "event": "visual_reobservation_navigation_dispatched",
            "target_map": [169, 301],
        }])
        self.assertFalse(nbv_locality_audit(run)["valid"])


if __name__ == "__main__":
    unittest.main()
