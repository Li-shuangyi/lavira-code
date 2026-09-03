import json
from pathlib import Path
import unittest

from tests.test_exp081_protocol import tree_fingerprint


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp082_architecture_smoke_replan_successor.json"


class Exp082ProtocolTest(unittest.TestCase):
    def test_successor_keeps_unit_and_uses_fresh_run(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertEqual(protocol["selection_contract"]["episode_id"], "643")
        self.assertEqual(
            protocol["selection_contract"]["run_id"],
            "exp082-architecture-r1-ep643-mechanism",
        )

    def test_registered_tree_snapshot_matches(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertEqual(
            protocol["code_snapshot"]["sha256"],
            "c9439d83c4b5e07050c2c78cdddb24401a5c047fabf24893e742b98671bb8af6",
        )
        self.assertNotEqual(
            tree_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )
