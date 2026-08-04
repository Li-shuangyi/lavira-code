import unittest
from unittest.mock import patch

from eval_scripts import run_exp011
from eval_scripts.verify_exp011_protocol import verify


class Exp011ProtocolTest(unittest.TestCase):
    def test_frozen_lifecycle_repair_pilot(self):
        result = verify()

        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["episodes"], ["187", "765", "670"])
        self.assertEqual(result["planned_runs"], 3)

    def test_runner_preserves_existing_incomplete_attempt(self):
        with (
            patch.object(run_exp011, "verify", return_value={}),
            patch.object(
                run_exp011,
                "load_protocol",
                return_value={"episodes": ["187"]},
            ),
            patch.object(run_exp011, "has_episode_end", return_value=False),
            patch.object(run_exp011.Path, "exists", return_value=True),
            patch.object(run_exp011, "execute") as execute,
            patch("sys.argv", ["run_exp011.py"]),
        ):
            self.assertEqual(run_exp011.main(), 1)

        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
