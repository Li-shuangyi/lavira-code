from pathlib import Path
import unittest

from eval_scripts import run_exp087


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp089_population_without_level1_gate.json"


class Exp089RunnerTest(unittest.TestCase):
    def test_population_is_direct_frozen_30x3(self):
        original = run_exp087.PROTOCOL_PATH
        run_exp087.PROTOCOL_PATH = PROTOCOL
        try:
            protocol = run_exp087.load_protocol()
            units = run_exp087.plan_units(protocol)
            self.assertEqual(protocol["protocol_id"], "EXP-089")
            self.assertEqual(len(units), 30)
            self.assertEqual(protocol["design"]["planned_runs"], 90)
            self.assertNotIn("level1_runs", protocol["design"])
            self.assertTrue(all(
                run_exp087.run_id(unit, "mechanism").startswith("exp089-")
                for unit in units
            ))
        finally:
            run_exp087.PROTOCOL_PATH = original


if __name__ == "__main__":
    unittest.main()
