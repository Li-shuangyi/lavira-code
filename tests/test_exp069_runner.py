import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eval_scripts import aggregate_exp069
from eval_scripts.run_exp069 import load_protocol, plan


class Exp069RunnerTest(unittest.TestCase):
    def test_plan_is_five_complete_triplets(self):
        items = plan(load_protocol())
        self.assertEqual(len(items), 15)
        self.assertEqual({item["episode_id"] for item in items}, {"187", "454", "670", "705", "765"})
        for episode_id in {item["episode_id"] for item in items}:
            self.assertEqual(
                {item["condition"] for item in items if item["episode_id"] == episode_id},
                {"normal", "injected", "mechanism"},
            )

    def test_aggregation_requires_completeness_only_after_all_runs(self):
        items = plan(load_protocol())
        lifecycle = {
            key: False
            for key in (
                "opportunity",
                "activation",
                "question",
                "objective_replaced",
                "route_invalidated",
                "state_commits",
                "authority_violations",
            )
        }
        for count, expected in ((1, False), (15, True)):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                runs = root / "runs"
                records = {}
                for item in items[:count]:
                    path = runs / item["run_id"]
                    path.mkdir(parents=True)
                    records[path.name] = {
                        **item,
                        "metrics": {"success": 0, "spl": 0, "ndtw": 0, "distance_to_goal": 1},
                        "lifecycle": lifecycle,
                    }
                with (
                    patch.object(aggregate_exp069, "RUNS", runs),
                    patch.object(aggregate_exp069, "OUTPUT", root / "output"),
                    patch.object(aggregate_exp069, "load_run", side_effect=lambda path: records[path.name]),
                    patch.object(aggregate_exp069, "materialize_evaluation_summary") as materialize,
                ):
                    aggregate_exp069.main()
                self.assertIs(materialize.call_args.kwargs["require_complete"], expected)


if __name__ == "__main__":
    unittest.main()
