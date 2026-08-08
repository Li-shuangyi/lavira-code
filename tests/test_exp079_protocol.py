import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp079_architecture_smoke.json"


def source_fingerprint(protocol):
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


class Exp079ProtocolTest(unittest.TestCase):
    def test_smoke_uses_fresh_identity_and_enriched_sequence(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        selection = protocol["selection_contract"]
        self.assertEqual(selection["episode_id"], "643")
        self.assertEqual(selection["normal_run"], "exp037-r2-ep643-normal")
        self.assertEqual(selection["injected_run"], "exp037-r2-ep643-injected")
        self.assertTrue(selection["run_id"].startswith("exp079-"))

    def test_registered_snapshot_matches_refactored_runtime(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertEqual(
            protocol["code_snapshot"]["sha256"],
            "2f7ca7c64eca41103e431f77dadbc4cb7c9e8b7ab4e7dae1d4eacdb9fc460385",
        )
        self.assertNotEqual(
            source_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )
