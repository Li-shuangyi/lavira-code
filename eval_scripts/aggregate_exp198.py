#!/usr/bin/env python3
"""Evaluate restored Canonical-map domain coverage and terminal closure."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp170 import mechanism_audit, trace_events
from eval_scripts.aggregate_exp192 import terminal_closure_audit
from eval_scripts.aggregate_exp193 import nbv_bucket_arrival_audit
from eval_scripts.aggregate_exp194 import conditional_coverage_audit
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp198 import load_protocol


CANONICAL_RUN_ID = "exp198-u01-ep1301-mechanism"


def select_completed_run(artifacts: Path):
    for run_id in (f"{CANONICAL_RUN_ID}-retry1", CANONICAL_RUN_ID):
        run_root = artifacts / "runs" / run_id
        if has_episode_end(run_root):
            return run_id, run_root
    return None, None


def map_domain_audit(run_root: Path, protocol: dict) -> dict:
    events = trace_events(run_root)
    episode_start = next((
        event for event in events if event.get("event") == "episode_start"
    ), {})
    observed_map_resolution_cm = episode_start.get("map_resolution_cm")
    map_resolution_cm = observed_map_resolution_cm
    if map_resolution_cm is None:
        map_resolution_cm = protocol.get("map_domain_contract", {}).get(
            "map_resolution_cm"
        )
    if not isinstance(map_resolution_cm, (int, float)) or map_resolution_cm <= 0:
        map_resolution_cm = None
    expected_center = int(
        protocol["runtime_overrides"]["MAP.MAP_SIZE_CM"]
        / map_resolution_cm
        / 2
    ) if map_resolution_cm is not None else None
    first_state = next((
        event for event in events if event.get("event") == "step_state"
    ), {})
    initial_agent = first_state.get("agent_map") or []
    centered = bool(
        len(initial_agent) == 2
        and expected_center is not None
        and all(abs(int(value) - expected_center) <= 1 for value in initial_agent)
    )
    terminal_samples = [
        event for event in events
        if event.get("event") == "terminal_evidence_recorded"
    ]
    positive_depth = any(
        int(event.get("depth_sample_count", 0)) >= 3
        for event in terminal_samples
    )
    footprint_contexts = [
        event for event in events
        if event.get("event") == "terminal_occupancy_context"
    ]
    footprint_formed = any(
        int(event.get("persistent_footprint_cell_count", 0)) >= 3
        for event in footprint_contexts
    )
    outside_pose_failure = any(
        event.get("event") == "runtime_failure"
        and "outside canonical map" in str(event).lower()
        for event in events
    )
    return {
        "expected_center_cell": expected_center,
        "observed_map_resolution_cm": observed_map_resolution_cm,
        "effective_map_resolution_cm": map_resolution_cm,
        "initial_agent_map": initial_agent,
        "initial_pose_centered_in_48m_domain": centered,
        "terminal_observation_has_at_least_three_depth_samples": positive_depth,
        "persistent_terminal_footprint_formed": footprint_formed,
        "outside_pose_failure": outside_pose_failure,
        "valid": centered and positive_depth and footprint_formed and not outside_pose_failure,
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    run_id, run_root = select_completed_run(artifacts)
    operational = run_root is not None
    state_valid = treatment_valid = False
    if operational:
        state_path = run_root / "state_isolation.json"
        treatment_path = run_root / "treatment_delivery.json"
        state_valid = state_path.is_file() and json.loads(state_path.read_text()).get("valid") is True
        treatment_valid = treatment_path.is_file() and json.loads(treatment_path.read_text()).get("contract_valid") is True
    domain = map_domain_audit(run_root, protocol) if operational else {"valid": False}
    nbv = nbv_bucket_arrival_audit(run_root) if operational else {"valid": False}
    lifecycle = mechanism_audit(run_root) if operational else {}
    terminal = terminal_closure_audit(run_root) if operational else {"valid": False}
    immutable = protocol["immutable_exp193_ep655"]
    coverage = conditional_coverage_audit(
        artifacts / "runs" / immutable["run_id"], immutable["trace_sha256"]
    )
    lifecycle_valid = bool(
        lifecycle
        and lifecycle["ready_snapshots"] == 1
        and lifecycle["questions"] == 1
        and all(lifecycle["lifecycle"][key] for key in (
            "activation", "answer_confirmed", "objective_replaced",
            "route_invalidated", "replacement_stop_executed",
        ))
        and lifecycle["authority_violations"] == 0
    )
    episode_end = next((
        event for event in reversed(trace_events(run_root))
        if event.get("event") == "episode_end"
    ), {}) if operational else {}
    success = (episode_end.get("metrics") or {}).get("success") == 1.0
    gates = {
        "one_operational_run": operational,
        "state_isolation": state_valid,
        "treatment_configuration": treatment_valid,
        "canonical_map_domain_and_terminal_footprint": domain["valid"],
        "nbv_bucket_arrival": nbv["valid"],
        "ready_ask_replacement_stop_lifecycle": lifecycle_valid,
        "terminal_authority_invariant": terminal["valid"],
        "navigation_success": success,
        "ep655_conditional_coverage_transaction": coverage["valid"],
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if operational else "partial",
        "passed": operational and all(gates.values()),
        "selected_run_id": run_id,
        "gates": gates,
        "map_domain": domain,
        "nbv_bucket_arrival": nbv,
        "lifecycle": lifecycle,
        "terminal_closure": terminal,
        "episode_end": episode_end,
        "immutable_ep655_coverage": coverage,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-198/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "selected_run_id": summary["selected_run_id"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP198_CANONICAL_MAP_DOMAIN_GATE_FAILED")


if __name__ == "__main__":
    main()
