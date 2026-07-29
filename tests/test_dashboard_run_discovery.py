import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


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
    def test_discovers_manifest_and_resolves_canonical_sources(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_root = Path(temp_dir)
            run_dir = project_root / "artifacts" / "runs" / "exp-001"
            (run_dir / "traces").mkdir(parents=True)
            (run_dir / "metrics").mkdir()
            (run_dir / "images").mkdir()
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


if __name__ == "__main__":
    unittest.main()
