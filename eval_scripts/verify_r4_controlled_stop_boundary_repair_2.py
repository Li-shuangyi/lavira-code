#!/usr/bin/env python3
"""Verify lifecycle repair 2 of the controlled STOP experiment."""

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


ROOT = Path(__file__).resolve().parent.parent
PROTOCOL = (
    ROOT / "experiment_protocols/reconstruction_r4_controlled_stop_boundary_repair_2.json"
)
EXPERIMENT_DIR = (
    ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR-2"
)


def verify() -> dict:
    protocol = load_json(PROTOCOL)
    require(protocol["status"] == "precommitted", "protocol not precommitted")
    source = protocol["source"]
    require(
        sha256(ROOT / source["trace_path"]) == source["trace_sha256"],
        "source trace hash mismatch",
    )
    require(
        sha256(ROOT / source["derived_trace_path"])
        == source["derived_trace_sha256"],
        "derived trace hash mismatch",
    )
    control_id, treatment_id = [run["run_id"] for run in protocol["runs"]]
    control_dir = ROOT / "artifacts/runs" / control_id
    treatment_dir = ROOT / "artifacts/runs" / treatment_id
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
    control_config = (control_dir / "effective_config.yaml").read_text()
    treatment_config = (treatment_dir / "effective_config.yaml").read_text()
    require(
        "end_after_terminal_deferral: false" in control_config.lower(),
        "control lifecycle seam was not disabled",
    )
    require(
        "end_after_terminal_deferral: true" in treatment_config.lower(),
        "treatment lifecycle seam was not enabled",
    )

    control = load_jsonl(control_dir / "traces/episode_trace.jsonl")
    treatment = load_jsonl(treatment_dir / "traces/episode_trace.jsonl")
    paired = decisions(control)
    require(paired == decisions(treatment), "paired decisions diverged")
    require(
        len(paired) == 28
        and paired[-1]["step"] == 252
        and paired[-1]["decision"]["action"] == "STOP",
        "pair did not end with registered STOP",
    )
    control_envelope = exactly_one(
        control, event="evidence_envelope_observed", step=252
    )["envelope"]
    treatment_envelope = exactly_one(
        treatment, event="evidence_envelope_observed", step=252
    )["envelope"]
    require(
        (
            control_envelope["schema_version"],
            control_envelope["gate_result"]["mode"],
        )
        == ("1.1.0", "shadow"),
        "control schema/mode mismatch",
    )
    require(
        (
            treatment_envelope["schema_version"],
            treatment_envelope["gate_result"]["mode"],
        )
        == ("3.0.0", "enforced"),
        "treatment schema/mode mismatch",
    )
    exactly_one(control, event="stop_action_queued", step=252)
    require(
        exactly_one(control, event="action_execute", step=253)["action_name"]
        == "STOP",
        "control STOP not executed",
    )
    terminal = exactly_one(
        treatment, event="terminal_evidence_recorded", step=252
    )
    require(
        terminal["aggregate_relation"] == "conflicts",
        "aggregate did not conflict",
    )
    deferred = exactly_one(treatment, event="terminal_stop_deferred", step=252)
    require(
        (
            deferred["deferral_count"],
            deferred["verification_count"],
            deferred["regenerate_candidate"],
        )
        == (1, 1, True),
        "first deferral changed",
    )
    exactly_one(treatment, event="terminal_verification_requested", step=252)
    boundary = exactly_one(
        treatment, event="controlled_terminal_boundary_complete", step=252
    )
    require(
        boundary["replay_cursor"] == 28
        and boundary["replay_decision_count"] == 28,
        "lifecycle seam activated before replay exhaustion",
    )
    require(
        not any(
            row.get("event") in {"stop_action_queued", "action_execute"}
            and row.get("step", 0) >= 252
            for row in treatment
        ),
        "treatment executed an action after STOP",
    )
    require(
        not any(
            row.get("event") == "visual_target_projected"
            and row.get("step", 0) >= 252
            for row in treatment
        ),
        "treatment generated a waypoint after STOP",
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
            "boundary_complete_cursor": "28/28",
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
        json.dumps(result, indent=2, sort_keys=True) + "\n"
    )
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
