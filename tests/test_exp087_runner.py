import gzip
import json
from pathlib import Path
import re
import tempfile
import unittest

from eval_scripts import aggregate_exp087, run_exp087
from eval_scripts.run_exp037 import resolved_condition_overrides
from eval_scripts.treatment_contract import override_map, validate_resolved_config


ROOT = Path(__file__).resolve().parents[1]


class Exp087RunnerTest(unittest.TestCase):
    def setUp(self):
        self.protocol = run_exp087.load_protocol()

    def test_plan_is_30_unseen_triplets_with_two_workers(self):
        units = run_exp087.plan_units(self.protocol)
        historical = set(self.protocol["cohort_selection"]["excluded_historical_episode_ids"])
        self.assertEqual(len(units), 30)
        self.assertEqual(self.protocol["design"]["planned_runs"], 90)
        self.assertEqual(self.protocol["design"]["worker_count"], 2)
        self.assertFalse(set(item["episode_id"] for item in units) & historical)
        for item in units:
            self.assertEqual(set(item["conditions"]), {"normal", "injected", "mechanism"})
        self.assertEqual(
            [item["conditions"] for item in units[:3]],
            [
                ("normal", "injected", "mechanism"),
                ("injected", "mechanism", "normal"),
                ("mechanism", "normal", "injected"),
            ],
        )

    def test_injections_match_dataset_and_selected_cohort(self):
        config = json.loads(
            (ROOT / self.protocol["injection_config"]["path"]).read_text()
        )
        with gzip.open(
            ROOT / "data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz",
            "rt",
        ) as source:
            dataset = json.load(source)
        instructions = {
            str(item["episode_id"]): item["instruction"]["instruction_text"]
            for item in dataset["episodes"]
        }
        selected = self.protocol["cohort_selection"]["episode_ids"]
        self.assertEqual([str(item["episode_id"]) for item in config["injections"]], selected)
        for item in config["injections"]:
            episode_id = str(item["episode_id"])
            self.assertEqual(item["original_instruction"], instructions[episode_id])
            self.assertNotEqual(item["original_instruction"], item["modified_instruction"])
            self.assertIn(item["original_landmark"], item["original_instruction"])
            self.assertIn(item["injected_landmark"], item["modified_instruction"])

    def test_injected_landmarks_are_absent_from_scene_semantics(self):
        config = json.loads(
            (ROOT / self.protocol["injection_config"]["path"]).read_text()
        )
        with gzip.open(
            ROOT / "data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz",
            "rt",
        ) as source:
            dataset = json.load(source)
        scenes = {
            str(item["episode_id"]): item["scene_id"].split("/")[1]
            for item in dataset["episodes"]
        }
        for item in config["injections"]:
            scene = scenes[str(item["episode_id"])]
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
            aliases = set(config["absence_verification"]["aliases"][item["injected_landmark"]])
            self.assertTrue(present.isdisjoint(aliases), (item["episode_id"], aliases & present))

    def test_selected_episodes_do_not_appear_in_earlier_protocols(self):
        used = set()
        for path in (
            *sorted((ROOT / "experiment_protocols").glob("*.json")),
            *sorted((ROOT / "injection_configs").glob("*.json")),
        ):
            if any(successor in path.name for successor in ("exp087", "exp088", "exp089")):
                continue
            text = path.read_text(encoding="utf-8")
            used.update(re.findall(r'"episode_id"\s*:\s*"?(\d+)"?', text))
            for body in re.findall(r'"episode_ids"\s*:\s*\[([^\]]*)\]', text, re.S):
                used.update(re.findall(r'"?(\d+)"?', body))
        selected = set(self.protocol["cohort_selection"]["episode_ids"])
        self.assertTrue(selected.isdisjoint(used), selected & used)

    def test_all_conditions_start_without_replay(self):
        for condition in ("normal", "injected", "mechanism"):
            overrides = resolved_condition_overrides(self.protocol, condition, None)
            self.assertEqual(override_map(overrides)["DECISION_REPLAY.ENABLED"], "False")
        validate_resolved_config(
            self.protocol["treatment_contract"],
            resolved_condition_overrides(self.protocol, "mechanism", None),
        )

    def test_aggregate_preserves_path_length_and_conflict_state(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory) / "exp087-u01-ep7-normal"
            (run / "metrics").mkdir(parents=True)
            (run / "traces").mkdir()
            (run / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json").write_text(json.dumps({
                "7": {"success": 0, "oracle_success": 0, "spl": 0, "ndtw": 0,
                      "distance_to_goal": 4, "path_length": 12.5, "steps_taken": 20},
            }))
            (run / "traces/episode_trace.jsonl").write_text(
                '{"event":"landmark_mismatch_opportunity"}\n'
                '{"event":"landmark_observation","conflicting":true}\n'
                '{"event":"episode_end"}\n'
            )
            (run / "state_isolation.json").write_text('{"valid":true,"checks":{}}')

            record = aggregate_exp087.load_run(self.protocol, run)

        self.assertEqual(record["metrics"]["path_length"], 12.5)
        self.assertTrue(record["lifecycle"]["opportunity"])
        self.assertTrue(record["lifecycle"]["conflict"])
        self.assertTrue(record["lifecycle"]["unresolved_conflict"])


if __name__ == "__main__":
    unittest.main()
