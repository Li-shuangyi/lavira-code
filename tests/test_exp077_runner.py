import hashlib
import unittest

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp077 import load_protocol


class Exp077RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp077-") for item in items))

    def test_registered_protocol_remains_immutable(self):
        path = ROOT / "experiment_protocols/exp077_body_overlap_terminal_arrival.json"
        self.assertEqual(
            hashlib.sha256(path.read_bytes()).hexdigest(),
            "d82d2810c45a67ec1239c11fce835960db375f3f5d1a2093cc5a9c53f822fe02",
        )


if __name__ == "__main__":
    unittest.main()
