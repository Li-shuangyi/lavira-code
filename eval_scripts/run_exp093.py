#!/usr/bin/env python3
"""Run the three fresh EXP-093 mechanism sequences sequentially."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.run_exp087 import run_condition


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp093_immediate_ask_conflict_gate.json",
))


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan(protocol: dict) -> list[dict]:
    return [
        {
            "unit_index": index,
            "replicate": 1,
            "episode_id": str(episode_id),
            "conditions": ("mechanism",),
        }
        for index, episode_id in enumerate(
            protocol["cohort_selection"]["episode_ids"], 1
        )
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    units = plan(protocol)
    fingerprint = source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps(units, indent=2))
        return
    required_gpu = protocol["execution"]["required_environment"][
        "CUDA_VISIBLE_DEVICES"
    ]
    if os.environ.get("CUDA_VISIBLE_DEVICES") != required_gpu:
        raise RuntimeError("GPU_BINDING_MISMATCH")

    experiment_root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    experiment_root.mkdir(parents=True, exist_ok=True)
    frozen = experiment_root / "protocol.json"
    if frozen.exists() and json.loads(frozen.read_text()) != protocol:
        raise RuntimeError("PROTOCOL_CHANGED_AFTER_START")
    frozen.write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
    (experiment_root / "source_manifest.json").write_text(
        json.dumps({
            "sha256": fingerprint,
            "files": protocol["code_snapshot"]["files"],
            "units": units,
            "historical_controls": protocol["historical_controls"],
        }, indent=2) + "\n",
        encoding="utf-8",
    )

    retry_used = False
    for unit in units:
        completed = run_condition(
            protocol,
            unit,
            "mechanism",
            args.artifacts_dir,
            allow_retry=not retry_used,
        )
        retry_used = retry_used or completed.endswith("-retry1")
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", "eval_scripts.aggregate_exp093"],
            cwd=ROOT,
            env={
                **os.environ,
                "ARTIFACTS_DIR": str(args.artifacts_dir),
                "MIS_VLN_PROTOCOL_PATH": str(PROTOCOL_PATH),
            },
            check=True,
        )
        if source_fingerprint(protocol) != fingerprint:
            raise RuntimeError("RUNTIME_SOURCE_CHANGED")


if __name__ == "__main__":
    main()
