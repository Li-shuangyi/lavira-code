from pathlib import Path
import unittest

from eval_scripts import run_exp087
from eval_scripts.run_exp037 import resolved_condition_overrides
from eval_scripts.treatment_contract import override_map, validate_resolved_config


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp156_full_system_effectiveness_30x3.json"


class Exp156FullSystemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = run_exp087.PROTOCOL_PATH
        run_exp087.PROTOCOL_PATH = PROTOCOL
        cls.protocol = run_exp087.load_protocol()

    @classmethod
    def tearDownClass(cls):
        run_exp087.PROTOCOL_PATH = cls.original

    def test_primary_conditions_are_full_system_comparison(self):
        self.assertEqual(set(self.protocol["conditions"]), {"normal", "injected", "mechanism"})
        self.assertEqual(len(run_exp087.plan_units(self.protocol)), 30)
        self.assertEqual(self.protocol["design"]["planned_runs"], 90)

    def test_only_mechanism_enables_current_correction_system(self):
        resolved = {
            condition: override_map(resolved_condition_overrides(self.protocol, condition, None))
            for condition in ("normal", "injected", "mechanism")
        }
        self.assertEqual(resolved["normal"]["INJECTION.ENABLED"], "False")
        self.assertEqual(resolved["injected"]["INJECTION.ENABLED"], "True")
        self.assertEqual(resolved["injected"]["LANDMARK_MISMATCH_RECOVERY.ENABLED"], "False")
        self.assertEqual(resolved["mechanism"]["INJECTION.ENABLED"], "True")
        self.assertEqual(resolved["mechanism"]["ATOMIC_VISUAL_VERIFICATION.ENABLED"], "True")
        self.assertEqual(resolved["mechanism"]["DIALOGUE_RECOVERY.ENABLED"], "True")
        self.assertEqual(resolved["mechanism"]["DECISION_REPLAY.ENABLED"], "False")
        validate_resolved_config(
            self.protocol["treatment_contract"],
            resolved_condition_overrides(self.protocol, "mechanism", None),
        )

    def test_ask_variants_are_not_primary_conditions(self):
        serialized = " ".join(self.protocol["conditions"].keys())
        self.assertNotIn("first_negative", serialized)
        self.assertNotIn("no_ask", serialized)
        self.assertEqual(self.protocol["design"]["smoke_units"], 3)


if __name__ == "__main__":
    unittest.main()
