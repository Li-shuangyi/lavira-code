import unittest

from eval_scripts.run_exp071 import load_protocol, plan, verdict


class Exp071RunnerTest(unittest.TestCase):
    def test_plan_locks_three_distinct_enriched_units(self):
        items = plan(load_protocol())
        self.assertEqual([(item["replicate"], item["episode_id"]) for item in items], [(1, "454"), (2, "643"), (2, "1148")])
        self.assertEqual(len({item["episode_id"] for item in items}), 3)

    def test_verdict_requires_all_gates_and_two_successes(self):
        record = lambda success: {"gates": {"contract": True, "authority": True}, "metrics": {"success": success}}
        self.assertEqual(verdict([record(1)], 3, 2), "partial")
        self.assertEqual(verdict([record(1), record(1), record(0)], 3, 2), "level1_passed")
        self.assertEqual(verdict([record(1), record(0), record(0)], 3, 2), "limited_existence")
        failed = record(1); failed["gates"]["authority"] = False
        self.assertEqual(verdict([failed], 3, 2), "code_gate_failed")


if __name__ == "__main__":
    unittest.main()
