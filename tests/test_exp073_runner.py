import unittest
import hashlib

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp073 import load_protocol


class Exp073RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp073-") for item in items))

    def test_registered_protocol_remains_immutable(self):
        path = ROOT / "experiment_protocols/exp073_night_owned_level1.json"
        self.assertEqual(
            hashlib.sha256(path.read_bytes()).hexdigest(),
            "1ee382c36d1da19fd580e566f5eebd374feff6919ef9c8ade6831bc005ae270d",
        )


if __name__ == "__main__":
    unittest.main()
