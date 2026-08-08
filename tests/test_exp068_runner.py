import json
import unittest

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import plan, prepare_pilot_prefix


class Exp068RunnerTest(unittest.TestCase):
    def test_plan_and_pilot_prefix_are_frozen(self):
        path = ROOT / "experiment_protocols/exp068_cross_episode_repaired_mechanism.json"
        protocol = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(protocol["experiment_type"], "mechanism_comparison")
        self.assertEqual(len(plan(protocol)), 6)
        self.assertEqual(len(prepare_pilot_prefix(protocol).read_text(encoding="utf-8").splitlines()), 8)


if __name__ == "__main__":
    unittest.main()
