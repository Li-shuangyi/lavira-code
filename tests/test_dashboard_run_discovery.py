import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eval_scripts.evaluation_contract import materialize_evaluation_summary


SERVER_PATH = (
    Path(__file__).resolve().parents[1]
    / "visualization-demo"
    / "visualization_server.py"
)
SPEC = importlib.util.spec_from_file_location(
    "visualization_server",
    SERVER_PATH,
)
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)


class DashboardRunDiscoveryTest(unittest.TestCase):
    def test_night_dashboard_renders_report_outcome_and_details(self):
        night_html = (SERVER_PATH.parent / "night.html").read_text(encoding="utf-8")
        self.assertIn('report?.outcome||report?.status', night_html)
        self.assertIn('id="reportFacts"', night_html)
        self.assertIn('report.remaining_uncertainty', night_html)
        self.assertIn('id="treatment"', night_html)
        self.assertIn('完整 lifecycle', night_html)

    def test_night_status_separates_planned_and_actual_treatment(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            project = repo / "lavira-code"
            (project / "experiment_protocols").mkdir(parents=True)
            (project / "artifacts/runs/exp-test").mkdir(parents=True)
            (project / "artifacts/experiments/EXP-TEST").mkdir(parents=True)
            (repo / "harness/runtime").mkdir(parents=True)
            (repo / "harness/runtime/active-night-run.json").write_text(json.dumps({
                "execution": {"protocol_id": "EXP-TEST"}, "status": "running"
            }))
            (project / "experiment_protocols/protocol.json").write_text(json.dumps({
                "protocol_id": "EXP-TEST", "treatment_contract": {"state_semantics": {
                    "relevance_landmark_role": "original_landmark",
                    "observation_target_role": "injected_landmark",
                }}
            }))
            (project / "artifacts/runs/exp-test/treatment_delivery.json").write_text(
                json.dumps({"status": "delivered", "treatment_delivered": True,
                            "resolved_config": {"INJECTION.ENABLED": "True"}})
            )
            (project / "artifacts/experiments/EXP-TEST/treatment_gate.json").write_text(
                json.dumps({"status": "passed"})
            )
            def commands(command):
                return "1 run_mp.py --exp_name exp-test" if command[0] == "ps" else ""
            with patch.multiple(
                SERVER, PROJECT_ROOT=project, REPO_ROOT=repo,
                RUNS_ROOT=project / "artifacts/runs",
                EXPERIMENTS_ROOT=project / "artifacts/experiments",
            ):
                status = SERVER.build_night_status(commands)
        self.assertEqual(status["treatment"]["actual"]["status"], "delivered")
        self.assertEqual(status["treatment"]["gate"]["status"], "passed")
        self.assertEqual(
            status["treatment"]["actual"]["resolved_config"]["INJECTION.ENABLED"],
            "True",
        )

    def test_builds_night_status_from_local_runtime_and_commands(self):
        outputs = {
            "systemctl": "MainPID=42\nActiveState=active\nSubState=running",
            "ps": "42 12 codex exec night\n77 4 run_mp.py --exp_name exp-test",
            "nvidia-smi": "0, 1024, 24576, 40",
            "journalctl": "night started",
        }

        def command_runner(command):
            return outputs.get(command[0], "")

        status = SERVER.build_night_status(command_runner)

        self.assertEqual(status["state"], "background")
        self.assertEqual(status["service"]["pid"], "42")
        self.assertEqual(status["active_run"]["run_id"], "exp-test")
        self.assertEqual(status["gpu"], ["0, 1024, 24576, 40"])

    def test_discovers_manifest_and_resolves_canonical_sources(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            run_dir = project_root / "artifacts" / "runs" / "exp-001"
            (run_dir / "traces").mkdir(parents=True)
            (run_dir / "metrics").mkdir()
            (run_dir / "images").mkdir()
            waypoint_dir = (
                run_dir
                / "images"
                / "312"
                / "waypoints"
                / "waypoint_01_step0014"
            )
            waypoint_dir.mkdir(parents=True)
            (waypoint_dir / "forward_000deg.png").write_bytes(b"png")
            (run_dir / "traces" / "episode_trace.jsonl").write_text(
                '{"event":"episode_start"}\n',
                encoding="utf-8",
            )
            (run_dir / "metrics" / "stats_ep_ckpt_val_unseen.json").write_text(
                "{}",
                encoding="utf-8",
            )
            (run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "run_id": "exp-001",
                        "experiment_id": "EXP-001",
                        "created_at": "2026-07-28T17:00:00+0800",
                        "run": {"run_type": "eval"},
                    }
                ),
                encoding="utf-8",
            )

            runs = SERVER.discover_runs(
                project_root / "artifacts" / "runs",
                project_root,
            )

            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["run"]["name"], "exp-001")
            self.assertEqual(runs[0]["run"]["run_id"], "exp-001")
            self.assertEqual(runs[0]["run"]["experiment_id"], "EXP-001")
            self.assertEqual(
                runs[0]["traces"],
                ["/artifacts/runs/exp-001/traces/episode_trace.jsonl"],
            )
            self.assertEqual(
                runs[0]["metrics"],
                [(
                    "/artifacts/runs/exp-001/metrics/"
                    "stats_ep_ckpt_val_unseen.json"
                )],
            )
            self.assertEqual(
                runs[0]["run"]["image_root"],
                "/artifacts/runs/exp-001/images",
            )
            self.assertEqual(
                runs[0]["run"]["image_index"]["312"][0],
                {
                    "step": 14,
                    "waypoint_id": 1,
                    "views": {
                        "forward": (
                            "/artifacts/runs/exp-001/images/312/waypoints/"
                            "waypoint_01_step0014/forward_000deg.png"
                        )
                    },
                    "source_run_id": "exp-001",
                    "source_kind": "current_run",
                },
            )
            self.assertEqual(
                runs[0]["available"],
                {"trace": True, "metrics": True, "images": True},
            )

    def test_skips_invalid_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            run_dir = project_root / "artifacts" / "runs" / "broken"
            run_dir.mkdir(parents=True)
            (run_dir / "manifest.json").write_text(
                "{not-json",
                encoding="utf-8",
            )

            self.assertEqual(
                SERVER.discover_runs(
                    project_root / "artifacts" / "runs",
                    project_root,
                ),
                [],
            )

    def test_discovers_and_loads_experiment_aggregate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            experiments_root = Path(temp_dir)
            experiment_dir = experiments_root / "EXP-TEST"
            experiment_dir.mkdir()
            (experiment_dir / "summary.json").write_text(
                json.dumps(
                    {
                        "protocol_id": "EXP-TEST",
                        "status": "complete",
                        "interpretation": "no_positive_signal",
                        "canonical_runs": 3,
                        "condition_summary": {},
                        "paired_episode_results": {},
                    }
                ),
                encoding="utf-8",
            )
            (experiment_dir / "trials.jsonl").write_text(
                '{"episode_id":"1","condition":"normal","success":1}\n',
                encoding="utf-8",
            )

            experiments = SERVER.discover_experiments(experiments_root)
            source = SERVER.build_experiment_source(experiment_dir)

            self.assertEqual(experiments[0]["experiment_id"], "EXP-TEST")
            self.assertEqual(experiments[0]["canonical_runs"], 3)
            self.assertEqual(source["summary"]["status"], "complete")
            self.assertEqual(source["trials"][0]["condition"], "normal")

    def test_normalizes_record_based_experiment_aggregate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            experiment_dir = Path(temp_dir) / "EXP-037"
            experiment_dir.mkdir()
            (experiment_dir / "summary.json").write_text(json.dumps({
                "protocol_id": "EXP-037",
                "status": "complete",
                "completed_runs": 3,
                "planned_paired_units": 1,
                "condition_summary": {"normal": {}, "injected": {}, "mechanism": {}},
                "paired_mechanism_vs_injected": {
                    "wins": 0, "losses": 1, "ties": 0, "success_difference": -1,
                },
                "claim_boundary": "frozen cohort only",
                "records": [
                    {"run_id": f"run-{condition}", "replicate": 1, "episode_id": "181",
                     "condition": condition, "metrics": {"success": condition == "injected"},
                     "lifecycle": {"mismatch_activated": False}}
                    for condition in ("normal", "injected", "mechanism")
                ],
            }), encoding="utf-8")

            experiments = SERVER.discover_experiments(Path(temp_dir))
            source = SERVER.build_experiment_source(experiment_dir)

            self.assertEqual(experiments[0]["experiment_id"], "EXP-037")
            self.assertEqual(experiments[0]["canonical_runs"], 3)
            self.assertEqual(source["summary"]["interpretation"], "no_positive_signal")
            self.assertEqual(source["summary"]["primary"]["paired_losses"], 1)
            self.assertEqual(len(source["summary"]["paired_episode_results"]), 1)
            self.assertEqual(len(source["trials"]), 3)

    def test_loads_pre_post_summary_without_replicate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            experiment_dir = Path(temp_dir) / "EXP-043"
            experiment_dir.mkdir()
            (experiment_dir / "summary.json").write_text(json.dumps({
                "protocol_id": "EXP-043",
                "status": "complete_descriptive",
                "completed_runs": 2,
                "condition_summary": {
                    "pre_refactor_normal": {"n": 1, "successes": 1},
                    "post_refactor_normal": {"n": 1, "successes": 0},
                },
                "paired_episode_results": {
                    "181": {
                        "pre_refactor_normal": {"success": 1},
                        "post_refactor_normal": {"success": 0},
                    },
                },
                "records": [
                    {"trial_index": 1, "episode_id": "181",
                     "condition": "pre_refactor_normal", "run_id": "pre",
                     "metrics": {"success": 1}},
                    {"trial_index": 2, "episode_id": "181",
                     "condition": "post_refactor_normal", "run_id": "post",
                     "metrics": {"success": 0}},
                ],
            }), encoding="utf-8")

            experiments = SERVER.discover_experiments(Path(temp_dir))
            source = SERVER.build_experiment_source(experiment_dir)

        self.assertEqual(experiments[0]["experiment_id"], "EXP-043")
        self.assertEqual(experiments[0]["experiment_type"], "code_version_comparison")
        self.assertEqual(experiments[0]["canonical_runs"], 2)
        self.assertEqual(len(source["episode_comparison"]["episodes"]), 1)
        self.assertEqual(source["trials"][0]["episode_id"], "181")
        self.assertEqual(
            source["summary"]["paired_episode_results"]["181"]
            ["pre_refactor_normal"]["success"],
            1,
        )

    def test_joins_exp037_controls_to_exp042_mechanism_by_episode_and_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for experiment_id, records in {
                "EXP-037": [
                    {"run_id": "normal", "replicate": 1, "episode_id": "7", "condition": "normal", "metrics": {"success": 1, "spl": .4}},
                    {"run_id": "injected", "replicate": 1, "episode_id": "7", "condition": "injected", "metrics": {"success": 0, "spl": 0}},
                ],
                "EXP-042": [
                    {"run_id": "mechanism", "replicate": 1, "episode_id": "7", "condition": "mechanism", "metrics": {"success": 1, "spl": .2}, "treatment": {"lifecycle": {"opportunity": True, "activation": True}}},
                ],
            }.items():
                target = root / experiment_id
                target.mkdir()
                (target / "summary.json").write_text(json.dumps({"records": records}), encoding="utf-8")
            protocol = {
                "protocol_id": "EXP-042",
                "evaluation_contract": {
                    "schema_version": 1,
                    "unit_key": ["replicate", "episode_id"],
                    "expected_units": 1,
                    "conditions": {
                        "normal": {"source_protocol": "EXP-037", "source_condition": "normal", "frozen": True, "expected_runs": 1},
                        "injected": {"source_protocol": "EXP-037", "source_condition": "injected", "frozen": True, "expected_runs": 1},
                        "mechanism": {"source_protocol": "EXP-042", "source_condition": "mechanism", "frozen": False, "expected_runs": 1},
                    },
                    "primary_comparison": {"treatment": "mechanism", "control": "injected"},
                    "excluded_roles": ["integration_pilot"],
                },
            }
            current_path = root / "EXP-042" / "summary.json"
            current = json.loads(current_path.read_text(encoding="utf-8"))
            current.update({"protocol_id": "EXP-042", "mechanism_lifecycle": {}})
            materialize_evaluation_summary(protocol, current, root)
            current_path.write_text(json.dumps(current), encoding="utf-8")
            source = SERVER.build_experiment_source(root / "EXP-042")
        self.assertEqual(set(source["summary"]["condition_summary"]), {"normal", "injected", "mechanism"})
        self.assertEqual(source["summary"]["condition_summary"]["normal"]["experiment_id"], "EXP-037")
        self.assertEqual(source["episode_comparison"]["episodes"][0]["unit_id"], "r1-ep7")
        self.assertTrue(source["episode_comparison"]["episodes"][0]["mechanism"]["activation"])


if __name__ == "__main__":
    unittest.main()
