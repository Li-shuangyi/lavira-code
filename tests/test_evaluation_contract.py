import json
import tempfile
import unittest
from pathlib import Path

from eval_scripts.evaluation_contract import materialize_evaluation_summary, validate_evaluation_contract


def record(protocol, condition, replicate, episode, success):
    return {
        "run_id": f"{protocol.lower()}-r{replicate}-ep{episode}-{condition}",
        "replicate": replicate,
        "episode_id": str(episode),
        "condition": condition,
        "metrics": {"success": success, "spl": success / 2, "ndtw": success / 3, "steps_taken": 10},
    }


class EvaluationContractTest(unittest.TestCase):
    def protocol(self):
        return {
            "protocol_id": "EXP-NEW",
            "evaluation_contract": {
                "schema_version": 1,
                "unit_key": ["replicate", "episode_id"],
                "expected_units": 2,
                "conditions": {
                    "normal": {"source_protocol": "EXP-OLD", "source_condition": "normal", "frozen": True, "expected_runs": 2},
                    "injected": {"source_protocol": "EXP-OLD", "source_condition": "injected", "frozen": True, "expected_runs": 2},
                    "mechanism": {"source_protocol": "EXP-NEW", "source_condition": "mechanism", "frozen": False, "expected_runs": 2},
                },
                "primary_comparison": {"treatment": "mechanism", "control": "injected"},
                "excluded_roles": ["integration_pilot"],
            },
        }

    def test_materializes_frozen_controls_and_current_treatment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "EXP-OLD"
            old.mkdir()
            old_records = [
                record("EXP-OLD", condition, replicate, 7, success)
                for replicate, success in ((1, 1), (2, 0))
                for condition in ("normal", "injected")
            ]
            (old / "summary.json").write_text(json.dumps({"records": old_records}), encoding="utf-8")
            current = [record("EXP-NEW", "mechanism", replicate, 7, 1) for replicate in (1, 2)]
            summary = materialize_evaluation_summary(self.protocol(), {"records": current}, root)

        self.assertEqual(set(summary["condition_summary"]), {"normal", "injected", "mechanism"})
        self.assertEqual(summary["condition_sources"]["normal"]["source_protocol"], "EXP-OLD")
        self.assertEqual(summary["condition_sources"]["mechanism"]["source_protocol"], "EXP-NEW")
        self.assertEqual(summary["evaluation_integrity"]["complete_paired_units"], 2)
        self.assertTrue(summary["evaluation_integrity"]["valid"])
        self.assertEqual(len(summary["paired_episode_results"]), 2)

    def test_rejects_missing_registered_condition(self):
        protocol = self.protocol()
        del protocol["evaluation_contract"]["conditions"]["normal"]
        with self.assertRaisesRegex(ValueError, "normal, injected, mechanism"):
            materialize_evaluation_summary(protocol, {"records": []}, Path("/nonexistent"))

    def test_rejects_incomplete_source_cardinality(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "EXP-OLD"
            old.mkdir()
            (old / "summary.json").write_text(json.dumps({"records": [record("EXP-OLD", "normal", 1, 7, 1)]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "normal.*expected 2.*found 1"):
                materialize_evaluation_summary(self.protocol(), {"records": []}, root)

    def test_partial_aggregate_is_explicitly_invalid_without_losing_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "EXP-OLD"
            old.mkdir()
            old_records = [record("EXP-OLD", condition, replicate, 7, 1) for replicate in (1, 2) for condition in ("normal", "injected")]
            (old / "summary.json").write_text(json.dumps({"records": old_records}), encoding="utf-8")
            current = [record("EXP-NEW", "mechanism", 1, 7, 0)]
            summary = materialize_evaluation_summary(self.protocol(), {"records": current}, root, require_complete=False)
        self.assertFalse(summary["evaluation_integrity"]["valid"])
        self.assertEqual(summary["condition_sources"]["mechanism"]["actual_runs"], 1)
        self.assertEqual(summary["condition_summary"]["normal"]["n"], 2)
        self.assertEqual(summary["condition_summary"]["mechanism"]["n"], 1)
        self.assertIsNone(summary["condition_summary"]["mechanism"]["mean_path_length"])

    def test_global_three_condition_experiments_share_the_contract(self):
        root = Path(__file__).resolve().parents[1] / "experiment_protocols"
        paths = (
            "exp009_incorrect_landmark_10ep.json",
            "exp024_stop_executor_isolation.json",
            "exp037_shared_prefix_30x3.json",
            "exp038_repaired_mechanism_rerun.json",
            "exp039_unified_treatment_contract.json",
            "exp040_substituted_todo_successor.json",
            "exp041_budget_valid_pilot_successor.json",
            "exp042_cohort_compatible_successor.json",
        )
        contracts = {
            json.loads((root / path).read_text(encoding="utf-8"))["protocol_id"]:
            validate_evaluation_contract(json.loads((root / path).read_text(encoding="utf-8")))
            for path in paths
        }
        self.assertEqual(set(contracts), {f"EXP-{number:03d}" for number in (9, 24, 37, 38, 39, 40, 41, 42)})
        self.assertEqual(contracts["EXP-042"]["conditions"]["normal"]["source_protocol"], "EXP-037")
        self.assertEqual(contracts["EXP-042"]["conditions"]["mechanism"]["source_protocol"], "EXP-042")


if __name__ == "__main__":
    unittest.main()
