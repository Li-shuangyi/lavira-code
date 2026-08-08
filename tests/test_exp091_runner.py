from pathlib import Path
import unittest

from eval_scripts import run_exp087


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp091_observe_only_stop_snapshot_repair_30x3.json"


class Exp091RunnerTest(unittest.TestCase):
    def test_repaired_population_preserves_frozen_30x3_design(self):
        original = run_exp087.PROTOCOL_PATH
        run_exp087.PROTOCOL_PATH = PROTOCOL
        try:
            protocol = run_exp087.load_protocol()
            units = run_exp087.plan_units(protocol)
            self.assertEqual(protocol["protocol_id"], "EXP-091")
            self.assertEqual(len(units), 30)
            self.assertEqual(protocol["design"]["planned_runs"], 90)
            self.assertNotIn("level1_runs", protocol["design"])
            self.assertEqual(units[2]["episode_id"], "531")
            self.assertTrue(all(
                run_exp087.run_id(unit, "mechanism").startswith("exp091-")
                for unit in units
            ))
        finally:
            run_exp087.PROTOCOL_PATH = original


if __name__ == "__main__":
    unittest.main()
