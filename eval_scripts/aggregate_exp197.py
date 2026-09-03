#!/usr/bin/env python3
"""Evaluate the executable-map-interior successor."""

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
from eval_scripts.run_exp197 import load_protocol


CANONICAL_RUN_ID = "exp197-u01-ep1301-mechanism"


def select_completed_run(artifacts: Path):
    for run_id in (f"{CANONICAL_RUN_ID}-retry1", CANONICAL_RUN_ID):
        run_root = artifacts / "runs" / run_id
        if has_episode_end(run_root):
            return run_id, run_root
    return None, None


def projection_recovery_audit(run_root: Path, protocol: dict) -> dict:
    events = trace_events(run_root)
    expected = list(range(protocol["replay_contract"]["decision_count"]))
    replay = []
    replay_event_indexes = []
    for index, event in enumerate(events):
        if event.get("event") not in {"language_action_decision", "vision_action_decision"}:
            continue
        output = event.get("decision") or event.get("bbox") or {}
        metadata = output.get("_decision_replay")
        if metadata is not None:
            replay.append(metadata.get("index"))
            replay_event_indexes.append(index)
    last_replay = max(replay_event_indexes, default=-1)
    outside = next((
        index for index, event in enumerate(events)
        if index > last_replay and event.get("event") == "visual_target_outside_canonical_map"
    ), -1)
    next_decision = next((
        index for index, event in enumerate(events)
        if index > outside and event.get("event") in {"language_action_decision", "vision_action_decision"}
    ), len(events))
    outside_reductions = [
        index for index, event in enumerate(events)
        if outside < index < next_decision
        and event.get("event") == "visual_target_outside_map_depth_reduced"
    ]
    margin_rejections = [
        index for index, event in enumerate(events)
        if outside < index < next_decision
        and event.get("event") == "visual_target_insufficient_execution_margin"
    ]
    margin_reductions = [
        index for index, event in enumerate(events)
        if outside < index < next_decision
        and event.get("event") == "visual_target_execution_margin_depth_reduced"
    ]
    projected_index = next((
        index for index, event in enumerate(events)
        if outside < index < next_decision and event.get("event") == "visual_target_projected"
    ), -1)
    projected = events[projected_index] if projected_index >= 0 else {}
    target = projected.get("target_map") or []
    margin_cells = int(protocol["execution_margin_contract"]["minimum_margin_cells"])
    shape = tuple(protocol["execution_margin_contract"]["map_shape"])
    target_has_margin = bool(
        len(target) == 2
        and margin_cells <= int(target[0]) < shape[1] - margin_cells
        and margin_cells <= int(target[1]) < shape[0] - margin_cells
    )
    translated = any(
        index > projected_index
        and event.get("event") == "canonical_action_outcome_recorded"
        and (event.get("outcome") or {}).get("observations", {}).get("translated") is True
        for index, event in enumerate(events)
    )
    exhausted = any(
        outside < index < next_decision
        and event.get("event") == "visual_target_depth_exhausted"
        for index, event in enumerate(events)
    )
    valid = bool(
        sorted(set(replay)) == expected
        and last_replay < outside
        and outside_reductions
        and margin_rejections
        and len(margin_rejections) == len(margin_reductions)
        and margin_reductions[-1] < projected_index < next_decision
        and target_has_margin
        and translated
        and not exhausted
    )
    return {
        "replay_count_exact": sorted(set(replay)) == expected,
        "outside_map_depth_reductions": len(outside_reductions),
        "execution_margin_rejections": len(margin_rejections),
        "execution_margin_depth_reductions": len(margin_reductions),
        "projected_target_map": target,
        "projected_target_has_execution_margin": target_has_margin,
        "translation_observed_after_projection": translated,
        "depth_exhausted_before_projection": exhausted,
        "valid": valid,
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
    projection = projection_recovery_audit(run_root, protocol) if operational else {"valid": False}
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
        "map_interior_projection_recovered": projection["valid"],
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
        "projection_recovery": projection,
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
    output = artifacts / "experiments/EXP-197/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "selected_run_id": summary["selected_run_id"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP197_MAP_INTERIOR_PROJECTION_GATE_FAILED")


if __name__ == "__main__":
    main()
