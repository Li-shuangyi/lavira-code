#!/usr/bin/env python3
"""Evaluate deterministic-prefix reproduction of the ep1056 NBV counterexample."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp176 import budget_audit, trace_events
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp177 import load_protocol


RUN_ID = "exp177-u01-ep1056-mechanism"


def replay_audit(run_root: Path, protocol: dict) -> dict:
    events = trace_events(run_root)
    contract = protocol["replay_contract"]
    replayed = []
    replay_indexes = []
    live = []
    for event in events:
        if event.get("event") not in {
            "language_action_decision", "vision_action_decision"
        }:
            continue
        output = event.get("decision") or event.get("bbox") or {}
        replay_metadata = output.get("_decision_replay")
        if replay_metadata is not None:
            replayed.append(event)
            replay_indexes.append(replay_metadata.get("index"))
        else:
            live.append(event)
    prefix = ROOT / contract["prefix_path"]
    prefix_valid = (
        prefix.is_file()
        and hashlib.sha256(prefix.read_bytes()).hexdigest()
        == contract["prefix_sha256"]
    )
    first_live = live[0] if live else {}
    atomic_indexes = [
        index for index, event in enumerate(events)
        if event.get("event") == "atomic_landmark_observation"
    ]
    dispatch_index = next((
        index for index, event in enumerate(events)
        if event.get("event") == "visual_reobservation_navigation_dispatched"
    ), None)
    atomic_before_dispatch = bool(
        atomic_indexes
        and dispatch_index is not None
        and atomic_indexes[0] < dispatch_index
    )
    return {
        "prefix_digest_exact": prefix_valid,
        "replay_events": len(replayed),
        "replayed_decisions": len(set(replay_indexes)),
        "replay_count_exact": (
            sorted(set(replay_indexes))
            == list(range(contract["decision_count"]))
        ),
        "first_live_kind": first_live.get("event"),
        "first_live_step": first_live.get("step"),
        "live_boundary_exact": (
            first_live.get("event") == "language_action_decision"
            and first_live.get("step") == contract["first_live_step"]
        ),
        "atomic_before_dispatch": atomic_before_dispatch,
        "counterexample_opportunity_reproduced": atomic_before_dispatch,
        "valid": (
            prefix_valid
            and sorted(set(replay_indexes))
            == list(range(contract["decision_count"]))
            and first_live.get("event") == "language_action_decision"
            and first_live.get("step") == contract["first_live_step"]
            and atomic_before_dispatch
        ),
    }


def build_summary(
    artifacts: Path, *, protocol: dict | None = None, run_id: str = RUN_ID
) -> dict:
    protocol = protocol or load_protocol()
    run_root = artifacts / "runs" / run_id
    operational = has_episode_end(run_root)
    state_path = run_root / "state_isolation.json"
    treatment_path = run_root / "treatment_delivery.json"
    state_valid = (
        state_path.is_file()
        and json.loads(state_path.read_text()).get("valid") is True
    )
    treatment_valid = (
        treatment_path.is_file()
        and json.loads(treatment_path.read_text()).get("contract_valid") is True
    )
    replay = replay_audit(run_root, protocol)
    budget = budget_audit(run_root)
    gates = {
        "one_operational_run": operational,
        "state_isolation": state_valid,
        "treatment_configuration": treatment_valid,
        "replay_boundary": replay["valid"],
        "nbv_total_budget_resolution": budget["valid"],
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if operational else "partial",
        "passed": all(gates.values()),
        "run_id": run_id,
        "gates": gates,
        "replay_audit": replay,
        "nbv_total_budget_audit": budget,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-177/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP177_REPLAYED_NBV_BUDGET_GATE_FAILED")


if __name__ == "__main__":
    main()
