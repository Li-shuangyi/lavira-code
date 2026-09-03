import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eval_scripts.aggregate_exp195 import select_completed_run
from eval_scripts.run_exp195 import load_protocol


class Exp195PaddedCropReplaySuccessorTest(unittest.TestCase):
    def test_protocol_keeps_exact_replay_unit_and_event_order_boundary(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-195")
        self.assertEqual(protocol["cohort_selection"]["episode_ids"], ["1301"])
        self.assertEqual(protocol["replay_contract"]["decision_count"], 3)
        self.assertIn("first atomic event", protocol["replay_contract"]["live_boundary"])

    def test_completed_retry_is_selected_over_incomplete_canonical(self):
        with TemporaryDirectory() as directory:
            artifacts = Path(directory)
            canonical = artifacts / "runs/exp195-u01-ep1301-mechanism/traces"
            retry = artifacts / "runs/exp195-u01-ep1301-mechanism-retry1/traces"
            canonical.mkdir(parents=True)
            retry.mkdir(parents=True)
            (canonical / "episode_trace.jsonl").write_text(
                json.dumps({"event": "step_state", "step": 1}) + "\n"
            )
            (retry / "episode_trace.jsonl").write_text(
                json.dumps({"event": "episode_end", "step": 2}) + "\n"
            )
            run_id, run_root = select_completed_run(artifacts)
            self.assertEqual(run_id, "exp195-u01-ep1301-mechanism-retry1")
            self.assertEqual(run_root.name, run_id)


if __name__ == "__main__":
    unittest.main()
