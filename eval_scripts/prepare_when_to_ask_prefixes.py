#!/usr/bin/env python3
"""Freeze natural route-frontier replay prefixes for When-to-Ask Level-1."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import extract_prefix
from eval_scripts.run_exp040 import extract_eligibility_prefix
from eval_scripts.run_exp072 import source_fingerprint


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp100_route_frontier_prefixes.json",
))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if source_fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP100_CODE_SNAPSHOT_MISMATCH")

    root = ROOT / "artifacts/experiments" / protocol["protocol_id"]
    if root.exists():
        raise RuntimeError("EXP100_EXPERIMENT_ALREADY_EXISTS")
    prefixes = root / "prefixes"
    records = []
    try:
        for unit in protocol["units"]:
            source = ROOT / unit["source_trace"]
            if sha256(source) != unit["source_trace_sha256"]:
                raise RuntimeError(
                    f"EXP100_SOURCE_MISMATCH:{unit['episode_id']}"
                )
            target = prefixes / unit["output_name"]
            if unit.get("boundary") == "pre_transition":
                actual, decisions = extract_prefix(
                    source, target, unit["prefix_decisions"]
                )
            else:
                actual = extract_eligibility_prefix(
                    source, target, unit["original_landmark"]
                )
                decisions = len(target.read_text(encoding="utf-8").splitlines())
            if actual != unit["prefix_sha256"]:
                raise RuntimeError(
                    f"EXP100_PREFIX_MISMATCH:{unit['episode_id']}"
                )
            if decisions != unit["prefix_decisions"]:
                raise RuntimeError(
                    f"EXP100_PREFIX_COUNT_MISMATCH:{unit['episode_id']}"
                )
            records.append({
                "episode_id": unit["episode_id"],
                "source_trace": unit["source_trace"],
                "prefix_path": str(target.relative_to(ROOT)),
                "prefix_sha256": actual,
                "prefix_decisions": decisions,
                "route_frontier_reached": True,
            })
        summary = {
            "protocol_id": protocol["protocol_id"],
            "status": "passed",
            "records": records,
            "maximum_claim": protocol["maximum_claim"],
        }
        (root / "protocol.json").write_text(
            json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
        )
        (root / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(summary, indent=2))
    except Exception:
        if root.exists():
            (root / "summary.json").write_text(
                json.dumps({
                    "protocol_id": protocol["protocol_id"],
                    "status": "failed",
                    "records": records,
                }, indent=2) + "\n",
                encoding="utf-8",
            )
        raise


if __name__ == "__main__":
    main()
