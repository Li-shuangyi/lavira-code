#!/usr/bin/env python3
"""Evaluate the padded-crop and replay-order successor."""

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
from eval_scripts.run_exp195 import load_protocol


CANONICAL_RUN_ID = "exp195-u01-ep1301-mechanism"


def select_completed_run(artifacts: Path) -> tuple[str, Path] | tuple[None, None]:
    for run_id in (f"{CANONICAL_RUN_ID}-retry1", CANONICAL_RUN_ID):
        run_root = artifacts / "runs" / run_id
        if has_episode_end(run_root):
            return run_id, run_root
    return None, None


def replay_order_audit(run_root: Path, protocol: dict) -> dict:
    events = trace_events(run_root)
    contract = protocol["replay_contract"]
    replay_indexes = []
    replay_event_indexes = []
    live_decision_indexes = []
    atomic_indexes = []
    reached_indexes = []
    for event_index, event in enumerate(events):
        if event.get("event") in {
            "language_action_decision", "vision_action_decision"
        }:
            output = event.get("decision") or event.get("bbox") or {}
            metadata = output.get("_decision_replay")
            if metadata is None:
                live_decision_indexes.append(event_index)
            else:
                replay_indexes.append(metadata.get("index"))
                replay_event_indexes.append(event_index)
        elif event.get("event") == "atomic_landmark_observation":
            atomic_indexes.append(event_index)
        elif event.get("event") == "visual_reobservation_position_reached":
            reached_indexes.append(event_index)
    expected = list(range(contract["decision_count"]))
    last_replay = max(replay_event_indexes, default=-1)
    first_atomic = min(atomic_indexes, default=-1)
    first_live = min(live_decision_indexes, default=len(events))
    first_reached = min(reached_indexes, default=-1)
    atomic_after_reached = any(index > first_reached for index in atomic_indexes)
    valid = (
        sorted(set(replay_indexes)) == expected
        and last_replay >= 0
        and last_replay < first_atomic < first_live
        and first_atomic < first_reached
        and atomic_after_reached
    )
    return {
        "replayed_decisions": len(set(replay_indexes)),
        "replay_count_exact": sorted(set(replay_indexes)) == expected,
        "last_replay_event_index": last_replay,
        "first_live_atomic_event_index": first_atomic,
        "first_live_decision_event_index": (
            first_live if first_live < len(events) else None
        ),
        "position_reached_event_index": first_reached,
        "second_position_atomic_observed": atomic_after_reached,
        "valid": valid,
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    run_id, run_root = select_completed_run(artifacts)
    operational = run_root is not None
    state_valid = False
    treatment_valid = False
    if operational:
        state_path = run_root / "state_isolation.json"
        treatment_path = run_root / "treatment_delivery.json"
        state_valid = state_path.is_file() and json.loads(
            state_path.read_text()
        ).get("valid") is True
        treatment_valid = treatment_path.is_file() and json.loads(
            treatment_path.read_text()
        ).get("contract_valid") is True
    replay = replay_order_audit(run_root, protocol) if operational else {"valid": False}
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
            "activation", "answer_confirmed", "objective_replaced", "route_invalidated",
        ))
        and lifecycle["authority_violations"] == 0
    )
    gates = {
        "one_operational_run": operational,
        "completed_retry_selection": operational,
        "state_isolation": state_valid,
        "treatment_configuration": treatment_valid,
        "replay_event_order": replay["valid"],
        "nbv_bucket_arrival": nbv["valid"],
        "ready_ask_replacement_lifecycle": lifecycle_valid,
        "terminal_authority_invariant": terminal["valid"],
        "ep655_conditional_coverage_transaction": coverage["valid"],
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if operational else "partial",
        "passed": operational and all(gates.values()),
        "selected_run_id": run_id,
        "gates": gates,
        "replay_order_audit": replay,
        "nbv_bucket_arrival": nbv,
        "lifecycle": lifecycle,
        "terminal_closure": terminal,
        "immutable_ep655_coverage": coverage,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-195/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "selected_run_id": summary["selected_run_id"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP195_PADDED_CROP_REPLAY_GATE_FAILED")


if __name__ == "__main__":
    main()
