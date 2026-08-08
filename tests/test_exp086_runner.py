import unittest

from eval_scripts.run_exp072 import plan
from eval_scripts.run_exp086 import load_protocol


class Exp086RunnerTest(unittest.TestCase):
    def test_successor_runs_only_fresh_ep1148_identity(self):
        protocol = load_protocol()
        items = plan(protocol)
        self.assertEqual(
            [(item["replicate"], item["episode_id"], item["run_id"]) for item in items],
            [(2, "1148", "exp086-r2-ep1148-mechanism")],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 1)
        self.assertEqual(protocol["design"]["success_threshold"], 1)


if __name__ == "__main__":
    unittest.main()
