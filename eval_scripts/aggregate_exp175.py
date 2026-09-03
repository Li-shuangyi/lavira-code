#!/usr/bin/env python3
"""Aggregate the spatially supported terminal-STOP EXP-175 smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp174 import (
    build_summary as build_base_summary,
    trace_events,
)
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp175 import load_protocol


def terminal_spatial_support_audit(run_root: Path) -> dict:
    allowed_stops = [
        event
        for event in trace_events(run_root)
        if event.get("event") == "enforced_gate_disposition"
        and event.get("candidate_action") == "STOP"
        and event.get("gate_decision") == "allow"
    ]
    records = []
    for event in allowed_stops:
        reasons = tuple(event.get("reason_codes") or ())
        records.append({
            "step": event.get("step"),
            "proposal_id": event.get("proposal_id"),
            "reason_codes": reasons,
            "valid": (
                "target_visible" in reasons
                and bool({"proximity_near", "terminal_relation_matches"}.intersection(reasons))
            ),
        })
    return {
        "allowed_stops": records,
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
        record["run_id"]: terminal_spatial_support_audit(
            artifacts / "runs" / record["run_id"]
        )
        for record in mechanism
    }
    complete = summary["status"] == "complete"
    summary["terminal_spatial_support_audits"] = audits
    summary["gates"]["all_allowed_stops_have_spatial_support"] = (
        complete and all(audit["valid"] for audit in audits.values())
    )
    summary["passed"] = complete and all(summary["gates"].values())
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts, load_protocol())
    output = artifacts / "experiments/EXP-175/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "terminal_spatial_support_audits": summary["terminal_spatial_support_audits"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP175_SMOKE_GATE_FAILED")


if __name__ == "__main__":
    main()
