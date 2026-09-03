#!/usr/bin/env python3
"""Evaluate the live terminal-recovery successor."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts import aggregate_exp198 as base
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp199 import load_protocol


CANONICAL_RUN_ID = "exp199-u01-ep1301-mechanism"


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    base.CANONICAL_RUN_ID = CANONICAL_RUN_ID
    return base.build_summary(artifacts, protocol or load_protocol())


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-199/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "selected_run_id": summary["selected_run_id"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP199_LIVE_TERMINAL_RECOVERY_GATE_FAILED")


if __name__ == "__main__":
    main()
