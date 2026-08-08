import unittest
import hashlib

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp076 import load_protocol


class Exp076RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp076-") for item in items))

    def test_registered_protocol_remains_immutable(self):
        path = ROOT / "experiment_protocols/exp076_exact_terminal_approach.json"
        self.assertEqual(
            hashlib.sha256(path.read_bytes()).hexdigest(),
            "8166a05cfade8c894b908107edb46169fccf3f57d28f852abdd56a990a5012e1",
        )


if __name__ == "__main__":
    unittest.main()
