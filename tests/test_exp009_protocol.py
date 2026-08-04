import sys
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval_scripts"))

from exp009_common import condition_overrides, load_protocol, run_plan
from verify_exp009_protocol import verify


class Exp009ProtocolTest(unittest.TestCase):
    def test_frozen_protocol_and_semantic_absence(self):
        report = verify()
        self.assertEqual(report["planned_runs"], 30)
        self.assertEqual(report["distinct_scenes"], 10)

    def test_plan_is_complete_and_condition_balanced(self):
        protocol = load_protocol()
        plan = run_plan(protocol)
        counts = {
            condition: sum(item["condition"] == condition for item in plan)
            for condition in protocol["conditions"]
        }
        self.assertEqual(counts, {"normal": 10, "injected": 10, "mechanism": 10})
        self.assertEqual(len({item["run_id"] for item in plan}), 30)

    def test_condition_authority_is_frozen(self):
        protocol = load_protocol()
        text = {
            condition: " ".join(condition_overrides(protocol, condition))
            for condition in protocol["conditions"]
        }
        self.assertIn("observe_only", text["normal"])
        self.assertIn("observe_only", text["injected"])
        self.assertIn("terminal_enforced", text["mechanism"])


if __name__ == "__main__":
    unittest.main()
