import unittest
import hashlib

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp074 import load_protocol


class Exp074RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp074-") for item in items))

    def test_registered_protocol_remains_immutable(self):
        path = ROOT / "experiment_protocols/exp074_trace_serialization_repair.json"
        self.assertEqual(
            hashlib.sha256(path.read_bytes()).hexdigest(),
            "38722e48526081c76789328542390827466d5144d19de72fffd239c6cca74e13",
        )


if __name__ == "__main__":
    unittest.main()
