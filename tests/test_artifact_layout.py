import os
import json
import tempfile
import unittest

from vlnce_baselines.common.artifact_layout import (
    configure_artifact_paths,
    initialize_run_artifacts,
    validate_experiment_id,
)


class FakeConfig:
    ARTIFACTS_DIR = "artifacts"

    class Trace:
        DIR = ""

    TRACE = Trace()

    def defrost(self):
        return None

    def freeze(self):
        return None


class ArtifactLayoutTest(unittest.TestCase):
    def test_every_output_path_is_scoped_to_run(self):
        config = FakeConfig()

        artifact_dir = configure_artifact_paths(config, "exp-001")

        self.assertEqual(
            artifact_dir,
            os.path.join("artifacts", "runs", "exp-001"),
        )
        expected = {
            "TENSORBOARD_DIR": "tensorboard",
            "CHECKPOINT_FOLDER": "checkpoints",
            "EVAL_CKPT_PATH_DIR": "metrics",
            "RESULTS_DIR": os.path.join("images", "maps"),
            "VIDEO_DIR": "video",
            "RGB_SAVE_DIR": "images",
        }
        for field, child in expected.items():
            self.assertEqual(
                getattr(config, field),
                os.path.join(artifact_dir, child),
            )
        self.assertEqual(
            config.TRACE.DIR,
            os.path.join(artifact_dir, "traces"),
        )
        self.assertEqual(config.LOG_FILE, "main.log")

    def test_manifest_and_all_output_directories_share_run_root(self):
        config = FakeConfig()
        with tempfile.TemporaryDirectory() as temp_dir:
            run_dir = configure_artifact_paths(
                config,
                "exp-002",
                artifacts_dir=temp_dir,
            )
            paths = initialize_run_artifacts(
                config,
                run_dir,
                "exp-002",
                metadata={"run_type": "eval"},
            )

            self.assertTrue(all(os.path.isdir(path) for path in paths.values()))
            with open(
                os.path.join(run_dir, "manifest.json"),
                encoding="utf-8",
            ) as manifest_file:
                manifest = json.load(manifest_file)
            self.assertEqual(manifest["schema_version"], 2)
            self.assertEqual(manifest["run_id"], "exp-002")
            self.assertIsNone(manifest["experiment_id"])
            self.assertEqual(manifest["paths"], paths)
            self.assertEqual(manifest["run"]["run_type"], "eval")
            provenance = manifest["source_provenance"]
            self.assertIn("available", provenance)
            if provenance["available"]:
                self.assertTrue(
                    os.path.isfile(
                        provenance["tracked_diff_path"]
                    )
                )
                self.assertEqual(
                    len(provenance["source_state_sha256"]),
                    64,
                )

    def test_manifest_separates_run_and_experiment_ids(self):
        config = FakeConfig()
        with tempfile.TemporaryDirectory() as temp_dir:
            run_dir = configure_artifact_paths(
                config, "exp006-t01", artifacts_dir=temp_dir
            )
            initialize_run_artifacts(
                config,
                run_dir,
                "exp006-t01",
                metadata={"run_type": "eval", "protocol_id": "EXP-006"},
            )
            with open(
                os.path.join(run_dir, "manifest.json"), encoding="utf-8"
            ) as manifest_file:
                manifest = json.load(manifest_file)
            self.assertEqual(manifest["run_id"], "exp006-t01")
            self.assertEqual(manifest["experiment_id"], "EXP-006")

    def test_run_id_rejects_path_escape(self):
        for invalid in ("../escape", "nested/run", "/absolute", ""):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validate_experiment_id(invalid)


if __name__ == "__main__":
    unittest.main()
