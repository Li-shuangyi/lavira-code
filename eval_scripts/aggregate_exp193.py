#!/usr/bin/env python3
"""Fail-closed aggregate for the fresh local-NBV arrival probes."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp170 import trace_events
from eval_scripts.aggregate_exp192 import build_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp193 import load_protocol


def nbv_bucket_arrival_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
    reached = [
        event for event in events
        if event.get("event") == "visual_reobservation_position_reached"
    ]
    exhausted = [
        event for event in events
        if event.get("event")
        == "visual_reobservation_navigation_budget_exhausted"
    ]
    valid_reached = [
        event for event in reached
        if event.get("position_bucket")
        != event.get("origin_position_bucket")
    ]
    return {
        "position_reached_events": len(reached),
        "valid_new_bucket_events": len(valid_reached),
        "navigation_budget_exhaustions": len(exhausted),
        "valid": len(valid_reached) == 1 and not exhausted,
    }


def build_exp193_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    summary = build_summary(
        artifacts, protocol, run_prefix="exp193"
    )
    audits = {}
    for index, episode_id in enumerate(
        protocol["cohort_selection"]["episode_ids"], 1
    ):
        run_root = artifacts / "runs" / (
            f"exp193-u{index:02d}-ep{episode_id}-mechanism"
        )
        if run_root.exists():
            audits[episode_id] = nbv_bucket_arrival_audit(run_root)
    summary["nbv_bucket_arrival"] = audits
    summary["gates"]["nbv_bucket_arrival"] = bool(
        summary["status"] == "complete"
        and len(audits) == 2
        and all(audit["valid"] for audit in audits.values())
    )
    summary["passed"] = bool(
        summary["status"] == "complete"
        and all(summary["gates"].values())
    )
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_exp193_summary(artifacts, load_protocol())
    output = artifacts / "experiments/EXP-193/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP193_NBV_BUCKET_ARRIVAL_GATE_FAILED")


if __name__ == "__main__":
    main()
