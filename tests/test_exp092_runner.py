import json
from pathlib import Path
import unittest

from eval_scripts import run_exp087
ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp092_map_boundary_repair_30x3.json"
SOURCE_MANIFEST = ROOT / "artifacts/experiments/EXP-092/source_manifest.json"


class Exp092RunnerTest(unittest.TestCase):
    def test_successor_preserves_design_and_expands_map_for_all_conditions(self):
        protocol = json.loads(PROTOCOL.read_text())
        original = run_exp087.PROTOCOL_PATH
        run_exp087.PROTOCOL_PATH = PROTOCOL
        try:
            units = run_exp087.plan_units(protocol)
            self.assertEqual(protocol["protocol_id"], "EXP-092")
            self.assertEqual(len(units), 30)
            self.assertEqual(protocol["design"]["planned_runs"], 90)
            self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
            self.assertEqual(units[15]["episode_id"], "677")
            self.assertTrue(all(
                run_exp087.run_id(unit, "mechanism").startswith("exp092-")
                for unit in units
            ))
        finally:
            run_exp087.PROTOCOL_PATH = original

    def test_source_snapshot_is_frozen(self):
        protocol = json.loads(PROTOCOL.read_text())
        source_manifest = json.loads(SOURCE_MANIFEST.read_text())
        self.assertEqual(source_manifest["sha256"], protocol["code_snapshot"]["sha256"])
        self.assertEqual(source_manifest["files"], protocol["code_snapshot"]["files"])


if __name__ == "__main__":
    unittest.main()
