import json
import gzip
from pathlib import Path
import tempfile
import unittest

from eval_scripts import run_exp087, run_exp088


ROOT = Path(__file__).resolve().parents[1]


class Exp088RunnerTest(unittest.TestCase):
    def setUp(self):
        self.protocol = run_exp088.load_protocol()

    def test_stages_are_three_then_ninety(self):
        self.assertEqual(self.protocol["design"]["level1_runs"], 3)
        self.assertEqual(self.protocol["design"]["level1_success_threshold"], 2)
        self.assertEqual(self.protocol["design"]["planned_runs"], 90)
        self.assertEqual(len(self.protocol["selection_contract"]["selected_units"]), 3)
        original = run_exp087.PROTOCOL_PATH
        run_exp087.PROTOCOL_PATH = run_exp088.PROTOCOL_PATH
        try:
            units = run_exp087.plan_units(self.protocol)
            self.assertEqual(len(units), 30)
            self.assertTrue(all(run_exp087.run_id(unit, "normal").startswith("exp088-") for unit in units))
        finally:
            run_exp087.PROTOCOL_PATH = original

    def test_population_injection_config_is_frozen_and_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            path = run_exp088.materialize_population_injections(
                self.protocol, Path(directory)
            )
            config = json.loads(path.read_text())
        selected = self.protocol["cohort_selection"]["episode_ids"]
        self.assertEqual(
            [item["episode_id"] for item in config["injections"]], selected
        )
        self.assertEqual(len(config["injections"]), 30)
        self.assertTrue(all(
            item["original_instruction"] != item["modified_instruction"]
            for item in config["injections"]
        ))

    def test_population_does_not_require_opportunity_delivery(self):
        pilot_ids = set(self.protocol["treatment_contract"]["pilot_run_ids"])
        self.assertTrue(all(run_id.startswith("exp088-level1-") for run_id in pilot_ids))
        self.assertTrue(all(
            f"exp088-u{index:02d}-" not in run_id
            for index in range(1, 31)
            for run_id in pilot_ids
        ))

    def test_injected_landmarks_are_absent_from_population_scenes(self):
        with tempfile.TemporaryDirectory() as directory:
            config = json.loads(run_exp088.materialize_population_injections(
                self.protocol, Path(directory)
            ).read_text())
        with gzip.open(
            ROOT / "data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz",
            "rt",
        ) as source:
            episodes = {
                str(item["episode_id"]): item for item in json.load(source)["episodes"]
            }
        aliases = self.protocol["absence_verification"]["aliases"]
        for item in config["injections"]:
            scene = episodes[item["episode_id"]]["scene_id"].split("/")[1]
            lines = (ROOT / f"data/scene_datasets/mp3d/{scene}/{scene}.house").read_text().splitlines()
            categories = {}
            for line in lines:
                if line.startswith("C "):
                    fields = line.split()
                    categories[int(fields[1])] = {
                        fields[3].replace("#", " ").lower(),
                        fields[5].replace("_", " ").lower(),
                    }
            present = set()
            for line in lines:
                if line.startswith("O "):
                    present.update(categories.get(int(line.split()[3]), set()))
            self.assertTrue(
                present.isdisjoint(aliases[item["injected_landmark"]]),
                item["episode_id"],
            )


if __name__ == "__main__":
    unittest.main()
