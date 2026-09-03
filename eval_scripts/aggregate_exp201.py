#!/usr/bin/env python3
"""Aggregate the single-worker fresh-ID technical retry of EXP-200."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp200 import build_summary as build_exp200_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp201 import load_protocol


def build_summary(artifacts: Path) -> dict:
    return build_exp200_summary(artifacts, load_protocol())


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-201/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "condition_summary": summary["condition_summary"],
        "paired": summary["paired"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP201_FULL_SYSTEM_ADMISSION_GATE_FAILED")


if __name__ == "__main__":
    main()
