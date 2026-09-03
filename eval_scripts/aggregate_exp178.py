#!/usr/bin/env python3
"""Evaluate the Canonical visual-closure successor to EXP-177."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp177 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp178 import load_protocol


RUN_ID = "exp178-u01-ep1056-mechanism"


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(
        artifacts, protocol=load_protocol(), run_id=RUN_ID
    )
    output = artifacts / "experiments/EXP-178/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP178_NBV_BUDGET_CLOSURE_GATE_FAILED")


if __name__ == "__main__":
    main()
