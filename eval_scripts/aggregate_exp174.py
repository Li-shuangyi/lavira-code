#!/usr/bin/env python3
"""Aggregate the radius-bounded local-NBV EXP-174 smoke."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

from eval_scripts.aggregate_exp173 import (
    build_summary as build_base_summary,
    trace_events,
)
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp174 import load_protocol


def nbv_locality_audit(run_root: Path) -> dict:
    dispatches = [
        event for event in trace_events(run_root)
        if event.get("event")
        == "visual_reobservation_navigation_dispatched"
    ]
    records = []
    for event in dispatches:
        origin = event.get("origin_agent_map") or []
        target = event.get("target_map") or []
        radius = event.get("max_distance_cells")
        valid_shape = len(origin) == 2 and len(target) == 2
        recomputed = (
            math.dist(origin, target) if valid_shape else None
        )
        records.append({
            "step": event.get("step"),
            "origin_agent_map": origin,
            "target_map": target,
            "reported_distance_cells": event.get("distance_cells"),
            "recomputed_distance_cells": recomputed,
            "max_distance_cells": radius,
            "valid": (
                valid_shape
                and radius == 20
                and recomputed <= radius
                and abs(
                    float(event.get("distance_cells")) - recomputed
                ) < 1e-6
            ),
        })
    return {
        "dispatches": records,
        "valid": all(record["valid"] for record in records),
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    summary = build_base_summary(artifacts, protocol)
    mechanism = [
        record for record in summary["records"]
        if record["condition"] == "mechanism"
    ]
    audits = {
        record["run_id"]: nbv_locality_audit(
            artifacts / "runs" / record["run_id"]
        )
        for record in mechanism
    }
    complete = summary["status"] == "complete"
    summary["nbv_locality_audits"] = audits
    summary["gates"]["all_dispatched_nbvs_are_local"] = (
        complete and all(audit["valid"] for audit in audits.values())
    )
    summary["passed"] = complete and all(summary["gates"].values())
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts, load_protocol())
    output = artifacts / "experiments/EXP-174/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "nbv_locality_audits": summary["nbv_locality_audits"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP174_SMOKE_GATE_FAILED")


if __name__ == "__main__":
    main()
