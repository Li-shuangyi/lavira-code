#!/usr/bin/env python3
"""Aggregate the Canonical-bound NBV and terminal-authority smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp170 import (
    build_summary as build_base_summary,
    trace_events,
)
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp173 import load_protocol


def nbv_authority_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
    pending_dispatches = 0
    dispatches = 0
    deferred = 0
    ordering_valid = True
    termination_valid = True
    local_requests = 0
    for index, event in enumerate(events):
        name = event.get("event")
        if (
            name == "visual_reobservation_requested"
            and (event.get("request") or {}).get("kind")
            == "local_next_best_view"
        ):
            local_requests += 1
        elif name == "visual_reobservation_navigation_dispatched":
            dispatches += 1
            pending_dispatches += 1
        elif name == "visual_reobservation_deferred":
            deferred += 1
            if pending_dispatches < 1:
                ordering_valid = False
            else:
                pending_dispatches -= 1
        elif name == "atomic_landmark_observation" and pending_dispatches:
            pending_dispatches = 0
        elif name == "bounded_visual_search_terminated":
            if event.get("episode_terminated") is not False:
                termination_valid = False
            if (
                index + 1 < len(events)
                and events[index + 1].get("event") == "episode_end"
            ):
                termination_valid = False
    return {
        "local_requests": local_requests,
        "dispatches": dispatches,
        "deferred": deferred,
        "dispatch_before_defer": ordering_valid,
        "visual_subflow_did_not_end_episode": termination_valid,
        "delivery_valid": (
            ordering_valid
            and termination_valid
            and (local_requests == 0 or dispatches >= 1)
        ),
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    summary = build_base_summary(artifacts, protocol)
    mechanism = [
        record for record in summary["records"]
        if record["condition"] == "mechanism"
    ]
    audits = {
        record["run_id"]: nbv_authority_audit(
            artifacts / "runs" / record["run_id"]
        )
        for record in mechanism
    }
    complete = summary["status"] == "complete"
    summary["nbv_authority_audits"] = audits
    summary["gates"]["canonical_nbv_delivery"] = complete and all(
        audit["delivery_valid"] for audit in audits.values()
    )
    summary["gates"]["visual_subflow_terminal_isolation"] = (
        complete and all(
            audit["visual_subflow_did_not_end_episode"]
            for audit in audits.values()
        )
    )
    summary["passed"] = complete and all(summary["gates"].values())
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts, load_protocol())
    output = artifacts / "experiments/EXP-173/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "nbv_authority_audits": summary["nbv_authority_audits"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP173_SMOKE_GATE_FAILED")


if __name__ == "__main__":
    main()
