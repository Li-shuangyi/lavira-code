import json
from pathlib import Path
import unittest

from tests.test_exp079_protocol import source_fingerprint


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp080_architecture_smoke_successor.json"


class Exp080ProtocolTest(unittest.TestCase):
    def test_successor_preserves_unit_and_uses_fresh_identity(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        selection = protocol["selection_contract"]
        self.assertEqual(selection["episode_id"], "643")
        self.assertEqual(selection["run_id"], "exp080-architecture-r1-ep643-mechanism")
        self.assertIn("EXP-079", protocol["source_protocols"])

    def test_registered_snapshot_includes_complete_l2_closure(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertIn(
            "vlnce_baselines/workflows/evidence_decision_workflow.py",
            protocol["code_snapshot"]["files"],
        )
        self.assertEqual(
            protocol["code_snapshot"]["sha256"],
            "c537a725ee67c4ca8b06beaf03c5ca1259d5ea206fc513b7081ae615eb4e20a2",
        )
        self.assertNotEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )
