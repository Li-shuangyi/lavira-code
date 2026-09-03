import unittest
import json

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp168 import load_protocol


class Exp168GroundedAtomicBeliefTest(unittest.TestCase):
    def test_five_mechanism_runs_only(self):
        protocol = load_protocol()
        self.assertEqual(protocol["protocol_id"], "EXP-168")
        self.assertEqual(
            protocol["cohort_selection"]["episode_ids"],
            ["1061", "1307", "140", "432", "1301"],
        )
        self.assertEqual(protocol["design"]["planned_runs"], 5)
        self.assertNotIn("evaluation_contract", protocol)

    def test_source_snapshot_is_frozen(self):
        protocol = json.loads(
            (ROOT / "artifacts/experiments/EXP-168/protocol.json")
            .read_text()
        )
        manifest = json.loads(
            (ROOT / "artifacts/experiments/EXP-168/source_manifest.json")
            .read_text()
        )
        self.assertEqual(
            manifest["sha256"],
            protocol["code_snapshot"]["sha256"],
        )


if __name__ == "__main__":
    unittest.main()
