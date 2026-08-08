import json
import unittest

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp066 import prepare_prefix


class Exp066RunnerTest(unittest.TestCase):
    def test_frozen_prefix_is_exactly_twenty_decisions(self):
        protocol = json.loads(
            (ROOT / "experiment_protocols/exp066_frozen_terminal_geometry_replay.json")
            .read_text(encoding="utf-8")
        )
        prefix = prepare_prefix(protocol)
        records = [json.loads(line) for line in prefix.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 20)
        self.assertEqual((records[-1]["step"], records[-1]["event"]), (185, "vision_action_decision"))
        self.assertEqual(records[-1]["bbox"]["action"], "STOP")


if __name__ == "__main__":
    unittest.main()
