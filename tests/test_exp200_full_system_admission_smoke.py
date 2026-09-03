from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp198 import map_domain_audit
from eval_scripts.aggregate_exp200 import conditional_terminal_closure_audit
from eval_scripts.run_exp200 import load_protocol


class Exp200FullSystemAdmissionSmokeTest(unittest.TestCase):
    def test_protocol_is_fresh_three_by_three_with_restored_map(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-200")
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertEqual(protocol["design"]["episodes"], 3)
        self.assertEqual(protocol["evaluation_contract"]["expected_units"], 3)
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertFalse(protocol["design"]["decision_replay"])
        self.assertTrue(
            all(
                not condition["frozen"]
                and condition["expected_runs"] == 3
                and condition["source_protocol"] == "EXP-200"
                for condition in protocol["evaluation_contract"]["conditions"].values()
            )
        )

    def test_primary_comparison_remains_mechanism_vs_injected(self):
        comparison = load_protocol()["evaluation_contract"]["primary_comparison"]
        self.assertEqual(comparison, {"treatment": "mechanism", "control": "injected"})

    def test_no_terminal_opportunity_is_authority_neutral(self):
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text("")
            audit = conditional_terminal_closure_audit(Path(directory))
            self.assertFalse(audit["terminal_opportunity"])
            self.assertTrue(audit["valid"])

    def test_map_audit_uses_run_recorded_resolution(self):
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "traces/episode_trace.jsonl"
            trace.parent.mkdir(parents=True)
            trace.write_text(
                '{"event":"episode_start","map_resolution_cm":5}\n'
                '{"event":"step_state","agent_map":[480,480]}\n'
            )
            audit = map_domain_audit(Path(directory), load_protocol())
            self.assertEqual(audit["observed_map_resolution_cm"], 5)
            self.assertEqual(audit["expected_center_cell"], 480)
            self.assertTrue(audit["initial_pose_centered_in_48m_domain"])


if __name__ == "__main__":
    unittest.main()
