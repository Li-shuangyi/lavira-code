#!/usr/bin/env python3
"""Verify the action-budget repair of the controlled STOP experiment."""

from __future__ import annotations

import json
from pathlib import Path

from verify_r4_controlled_stop_boundary import (
    decisions,
    exactly_one,
    load_json,
    load_jsonl,
    require,
    sha256,
    verify_run_metadata,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_PATH = (
    PROJECT_ROOT
    / "experiment_protocols"
    / "reconstruction_r4_controlled_stop_boundary_repair.json"
)
EXPERIMENT_DIR = (
    PROJECT_ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR"
)


def verify() -> dict:
    protocol = load_json(PROTOCOL_PATH)
    require(protocol["status"] == "precommitted", "protocol not precommitted")
    require(
        protocol["supersedes_rejected_protocol"]
        == "RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY",
        "repair provenance missing",
    )
    source = protocol["source"]
    require(
        sha256(PROJECT_ROOT / source["trace_path"]) == source["trace_sha256"],
        "source trace hash mismatch",
    )
    require(
        sha256(PROJECT_ROOT / source["derived_trace_path"])
        == source["derived_trace_sha256"],
        "derived trace hash mismatch",
    )

    control_id, treatment_id = [
        run["run_id"] for run in protocol["runs"]
    ]
    control_dir = PROJECT_ROOT / "artifacts/runs" / control_id
    treatment_dir = PROJECT_ROOT / "artifacts/runs" / treatment_id
    verify_run_metadata(
        control_dir,
        run_id=control_id,
        protocol_id=protocol["protocol_id"],
        trial_index=1,
        mode="selective_enforced",
        maximum_steps=500,
    )
    verify_run_metadata(
        treatment_dir,
        run_id=treatment_id,
        protocol_id=protocol["protocol_id"],
        trial_index=2,
        mode="terminal_enforced",
        maximum_steps=500,
    )

    control = load_jsonl(control_dir / "traces/episode_trace.jsonl")
    treatment = load_jsonl(treatment_dir / "traces/episode_trace.jsonl")
    control_decisions = decisions(control)
    treatment_decisions = decisions(treatment)
    require(
        control_decisions == treatment_decisions,
        "paired decisions diverged through STOP",
    )
    require(
        len(control_decisions) == 28
        and control_decisions[-1]["step"] == 252
        and control_decisions[-1]["decision"]["action"] == "STOP",
        "registered 28-decision trace did not end in step-252 STOP",
    )

    control_envelope = exactly_one(
        control, event="evidence_envelope_observed", step=252
    )["envelope"]
    treatment_envelope = exactly_one(
        treatment, event="evidence_envelope_observed", step=252
    )["envelope"]
    require(
        control_envelope["schema_version"] == "1.1.0"
        and control_envelope["gate_result"]["mode"] == "shadow",
        "control STOP did not remain schema-1.1 Shadow",
    )
    require(
        treatment_envelope["schema_version"] == "3.0.0"
        and treatment_envelope["gate_result"]["mode"] == "enforced",
        "treatment STOP did not enter schema-3 authority",
    )
    exactly_one(control, event="stop_action_queued", step=252)
    control_stop = exactly_one(control, event="action_execute", step=253)
    require(control_stop["action_name"] == "STOP", "control STOP not executed")

    terminal = exactly_one(
        treatment, event="terminal_evidence_recorded", step=252
    )
    require(
        terminal["aggregate_relation"] == "conflicts",
        "treatment aggregate did not preserve continuity conflict",
    )
    deferred = exactly_one(treatment, event="terminal_stop_deferred", step=252)
    require(
        deferred["deferral_count"] == 1
        and deferred["verification_count"] == 1
        and deferred["regenerate_candidate"] is True,
        "treatment first deferral changed",
    )
    exactly_one(treatment, event="terminal_verification_requested", step=252)
    require(
        not any(
            row.get("event") in {"stop_action_queued", "action_execute"}
            and row.get("step", 0) >= 252
            for row in treatment
        ),
        "treatment executed an action after unsupported STOP",
    )
    require(
        not any(
            row.get("event") == "visual_target_projected"
            and row.get("step", 0) >= 252
            for row in treatment
        ),
        "treatment projected STOP into a waypoint",
    )
    control_end = exactly_one(control, event="episode_end")
    treatment_end = exactly_one(treatment, event="episode_end")

    result = {
        "accepted": True,
        "control": {
            "metrics": control_end["metrics"],
            "mode": "shadow",
            "run_id": control_id,
            "schema": "1.1.0",
            "stop_executed": True,
        },
        "decision_count": 28,
        "paired_decisions_identical": True,
        "protocol_id": protocol["protocol_id"],
        "provider_calls": 0,
        "status": "accepted",
        "treatment": {
            "aggregate_relation": "conflicts",
            "disposition": "deferred",
            "metrics": treatment_end["metrics"],
            "mode": "enforced",
            "run_id": treatment_id,
            "schema": "3.0.0",
            "stop_executed": False,
            "verification_requests": 1,
            "waypoints_generated": 0,
        },
    }
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    (EXPERIMENT_DIR / "summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
