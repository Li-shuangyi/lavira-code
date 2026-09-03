import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def assert_frozen_experiment_snapshot(testcase, protocol_id):
    root = ROOT / "artifacts/experiments" / protocol_id
    protocol = json.loads((root / "protocol.json").read_text())
    manifest = json.loads((root / "source_manifest.json").read_text())
    testcase.assertEqual(
        manifest["sha256"],
        protocol["code_snapshot"]["sha256"],
    )
    testcase.assertEqual(
        manifest["files"],
        protocol["code_snapshot"]["files"],
    )
