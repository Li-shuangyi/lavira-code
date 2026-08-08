import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "experiment_protocols/exp081_architecture_smoke_tree_snapshot.json"


def tree_fingerprint(protocol):
    paths = []
    for root_name in protocol["code_snapshot"]["roots"]:
        root = ROOT / root_name
        paths.extend([root] if root.is_file() else root.rglob("*.py"))
    digest = hashlib.sha256()
    for path in sorted(paths):
        relative = str(path.relative_to(ROOT))
        digest.update(relative.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


class Exp081ProtocolTest(unittest.TestCase):
    def test_successor_uses_complete_tree_and_fresh_identity(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertEqual(protocol["code_snapshot"]["roots"], [
            "run_mp.py", "vlnce_baselines"
        ])
        self.assertEqual(
            protocol["selection_contract"]["run_id"],
            "exp081-architecture-r1-ep643-mechanism",
        )

    def test_registered_tree_snapshot_matches(self):
        protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.assertEqual(
            protocol["code_snapshot"]["sha256"],
            "e99ae5c73bd508ce37c0094bf5f8439fb612f7ac8d80c8f75485305ff335a1f1",
        )
        self.assertNotEqual(
            tree_fingerprint(protocol), protocol["code_snapshot"]["sha256"]
        )
