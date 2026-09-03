import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from eval_scripts.aggregate_exp202 import SOURCE_RUNS
from eval_scripts.run_exp202 import inherited_run, load_protocol


class Exp202EvaluatorContinuationTest(unittest.TestCase):
    def test_protocol_inherits_one_unit_and_runs_only_six_new_runs(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-202")
        self.assertEqual(protocol["design"]["planned_runs"], 9)
        self.assertEqual(protocol["resource_envelope"]["runs"], 6)
        self.assertEqual(protocol["resource_envelope"]["maximum_technical_retries"], 0)
        self.assertEqual(protocol["runtime_overrides"], {"MAP.MAP_SIZE_CM": 4800})
        self.assertEqual(len(SOURCE_RUNS), 9)
        self.assertEqual(
            sum(alias != source for alias, source in SOURCE_RUNS.items()), 3
        )

    def test_inherited_unit_is_explicit_and_fail_closed(self):
        protocol = load_protocol()
        self.assertEqual(protocol["design"]["worker_count"], 1)
        self.assertEqual(
            sorted(source for alias, source in SOURCE_RUNS.items() if alias != source),
            [
                "exp201-u01-ep1056-injected",
                "exp201-u01-ep1056-mechanism",
                "exp201-u01-ep1056-normal",
            ],
        )
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "INHERITED_RUN_INCOMPLETE"):
                inherited_run(
                    protocol,
                    Path(directory),
                    {"unit_index": 1, "episode_id": "1056"},
                    "normal",
                )


if __name__ == "__main__":
    unittest.main()
