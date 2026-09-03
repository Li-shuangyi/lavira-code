#!/usr/bin/env python3
"""Aggregate one inherited EXP-201 unit plus six fresh EXP-202 Runs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from eval_scripts.aggregate_exp200 import build_summary as build_exp200_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp202 import load_protocol


SOURCE_RUNS = {
    **{
        f"exp202-u01-ep1056-{condition}": f"exp201-u01-ep1056-{condition}"
        for condition in ("normal", "injected", "mechanism")
    },
    **{
        f"exp202-u{unit:02d}-ep{episode}-{condition}":
        f"exp202-u{unit:02d}-ep{episode}-{condition}"
        for unit, episode in ((2, "655"), (3, "1301"))
        for condition in ("normal", "injected", "mechanism")
    },
}


def build_summary(artifacts: Path) -> dict:
    with TemporaryDirectory() as directory:
        view = Path(directory)
        runs = view / "runs"
        runs.mkdir()
        for alias, source in SOURCE_RUNS.items():
            source_path = artifacts / "runs" / source
            if source_path.exists():
                (runs / alias).symlink_to(source_path.resolve(), target_is_directory=True)
        summary = build_exp200_summary(view, load_protocol())
    summary["run_source_map"] = SOURCE_RUNS
    summary["inherited_runs"] = sorted(
        source for alias, source in SOURCE_RUNS.items() if alias != source
    )
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-202/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "condition_summary": summary["condition_summary"],
        "paired": summary["paired"],
        "inherited_runs": summary["inherited_runs"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP202_FULL_SYSTEM_ADMISSION_GATE_FAILED")


if __name__ == "__main__":
    main()
