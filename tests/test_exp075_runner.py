import unittest
import hashlib

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp075 import load_protocol


class Exp075RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp075-") for item in items))

    def test_registered_protocol_remains_immutable(self):
        path = ROOT / "experiment_protocols/exp075_ordered_replacement_gate.json"
        self.assertEqual(
            hashlib.sha256(path.read_bytes()).hexdigest(),
            "7ec6ab7c5673fd1f3c543dd07bbd9042ec7dad8db056a0acab98ec4086d43f28",
        )


if __name__ == "__main__":
    unittest.main()
