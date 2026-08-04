import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROTOCOLS = ROOT / "experiment_protocols"
EXPERIMENT_TYPES = {
    "mechanism_comparison",
    "code_version_comparison",
    "failure_localization",
}


class ExperimentTypeContractTest(unittest.TestCase):
    def test_all_numeric_experiments_have_a_registered_type(self):
        protocols = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in PROTOCOLS.glob("exp*.json")
        ]

        self.assertTrue(protocols)
        self.assertTrue(all(item["experiment_type"] in EXPERIMENT_TYPES for item in protocols))
        self.assertEqual(
            {item["protocol_id"] for item in protocols
             if item["experiment_type"] == "code_version_comparison"},
            {"EXP-043"},
        )

    def test_exp043_locks_code_snapshots_and_ordered_sequence(self):
        protocol = json.loads(
            (PROTOCOLS / "exp043_pre_post_normal_5ep.json").read_text(
                encoding="utf-8"
            )
        )
        contract = protocol["comparison_contract"]

        self.assertEqual(contract["unit_key"], ["episode_id"])
        self.assertEqual(
            contract["ordered_episode_ids"],
            protocol["cohort_selection"]["episode_ids"],
        )
        self.assertEqual(
            set(contract["conditions"]),
            set(protocol["design"]["conditions"]),
        )
        self.assertEqual(
            {item["role"] for item in contract["conditions"].values()},
            {"baseline", "candidate"},
        )

    def test_dashboard_uses_dynamic_condition_rendering(self):
        source = (ROOT / "visualization-demo/dashboard.js").read_text(
            encoding="utf-8"
        )
        html = (ROOT / "visualization-demo/index.html").read_text(encoding="utf-8")
        styles = (ROOT / "visualization-demo/styles.css").read_text(encoding="utf-8")

        self.assertIn("Object.entries(conditions)", source)
        self.assertIn("cohort.condition_order", source)
        self.assertIn('id="currentExperimentType"', html)
        self.assertNotIn("从实验结论进入", html)
        self.assertIn("zoom: 1.2", styles)
        self.assertNotIn('const order = ["normal", "injected", "mechanism"]', source)


if __name__ == "__main__":
    unittest.main()
