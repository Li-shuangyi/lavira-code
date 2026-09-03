#!/usr/bin/env python3
"""Evaluate the focused shared-budget local-NBV counterexample probe."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp176 import load_protocol


RUN_ID = "exp176-u01-ep1056-mechanism"


def trace_events(run_root: Path) -> list[dict]:
    trace = run_root / "traces/episode_trace.jsonl"
    if not trace.is_file():
        return []
    return [json.loads(line) for line in trace.read_text().splitlines() if line]


def budget_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
    dispatches = [
        event for event in events
        if event.get("event") == "visual_reobservation_navigation_dispatched"
    ]
    exhausted = [
        event for event in events
        if event.get("event")
        == "visual_reobservation_navigation_budget_exhausted"
    ]
    first_dispatch_index = next((
        index for index, event in enumerate(events)
        if event.get("event") == "visual_reobservation_navigation_dispatched"
    ), None)
    first_exhausted_index = next((
        index for index, event in enumerate(events)
        if event.get("event")
        == "visual_reobservation_navigation_budget_exhausted"
    ), None)
    episode_end_index = next((
        index for index, event in enumerate(events)
        if event.get("event") == "episode_end"
    ), None)
    budget_records_valid = bool(exhausted) and all(
        event.get("max_navigation_actions") == 20
        and event.get("navigation_actions_used") == 20
        for event in exhausted
    )
    exhausted_subflow = any(
        event.get("event") == "visual_source_unavailable"
        and event.get("reason")
        == "next_best_view_navigation_budget_exhausted"
        for event in events
    )
    delivered_new_position = False
    if first_dispatch_index is not None:
        before_positions = {
            tuple(event.get("position_bucket") or ())
            for event in events[:first_dispatch_index]
            if event.get("event") == "atomic_landmark_observation"
        }
        delivered_new_position = any(
            event.get("event") == "atomic_landmark_observation"
            and tuple(event.get("position_bucket") or ()) not in before_positions
            for event in events[first_dispatch_index + 1:]
        )
    resolved_before_episode_end = (
        first_dispatch_index is not None
        and episode_end_index is not None
        and (
            delivered_new_position
            or (
                first_exhausted_index is not None
                and first_dispatch_index < first_exhausted_index < episode_end_index
                and exhausted_subflow
            )
        )
    )
    return {
        "dispatches": len(dispatches),
        "budget_exhaustions": len(exhausted),
        "budget_records_valid": budget_records_valid,
        "delivered_new_position": delivered_new_position,
        "exhausted_subflow": exhausted_subflow,
        "resolved_before_episode_end": resolved_before_episode_end,
        "valid": bool(dispatches) and resolved_before_episode_end and (
            delivered_new_position or budget_records_valid
        ),
    }


def build_summary(artifacts: Path) -> dict:
    run_root = artifacts / "runs" / RUN_ID
    operational = has_episode_end(run_root)
    state_path = run_root / "state_isolation.json"
    treatment_path = run_root / "treatment_delivery.json"
    state_valid = (
        state_path.is_file() and json.loads(state_path.read_text()).get("valid") is True
    )
    treatment_valid = (
        treatment_path.is_file()
        and json.loads(treatment_path.read_text()).get("contract_valid") is True
    )
    audit = budget_audit(run_root)
    gates = {
        "one_operational_run": operational,
        "state_isolation": state_valid,
        "treatment_configuration": treatment_valid,
        "nbv_total_budget_resolution": audit["valid"],
    }
    return {
        "protocol_id": "EXP-176",
        "status": "complete" if operational else "partial",
        "passed": all(gates.values()),
        "run_id": RUN_ID,
        "gates": gates,
        "nbv_total_budget_audit": audit,
        "maximum_claim": (
            "The ep1056 counterexample no longer permits one local-NBV "
            "subflow to consume the episode unchecked; no system-effect claim."
        ),
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-176/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP176_NBV_TOTAL_BUDGET_GATE_FAILED")


if __name__ == "__main__":
    main()
