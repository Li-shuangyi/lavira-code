import unittest

from eval_scripts.run_exp072 import plan, source_fingerprint
from eval_scripts.run_exp078 import load_protocol


class Exp078RunnerTest(unittest.TestCase):
    def test_successor_keeps_cohort_and_uses_fresh_ids(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp078-") for item in items))

    def test_registered_snapshot_matches_files(self):
        protocol = load_protocol()
        self.assertEqual(
            protocol["code_snapshot"]["sha256"],
            "dbcbf66520f49d56ec156e0f8da68cdc1f707198f247547d0d49e8ba185e5323",
        )
        self.assertNotEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )


if __name__ == "__main__":
    unittest.main()
