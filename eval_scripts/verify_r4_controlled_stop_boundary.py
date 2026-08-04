#!/usr/bin/env python3
"""Verify the paired R4 controlled live STOP-boundary experiment."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_PATH = (
    PROJECT_ROOT
    / "experiment_protocols/reconstruction_r4_controlled_stop_boundary.json"
)
EXPERIMENT_DIR = (
    PROJECT_ROOT
    / "artifacts/experiments/RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY"
)


class VerificationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def exactly_one(
    records: Iterable[Dict[str, Any]],
    *,
    event: str,
    step: int | None = None,
) -> Dict[str, Any]:
    matches = [
        record
        for record in records
        if record.get("event") == event
        and (step is None or int(record.get("step", -1)) == step)
    ]
    require(
        len(matches) == 1,
        f"expected one {event}"
        + (f" at step {step}" if step is not None else "")
        + f", got {len(matches)}",
    )
    return matches[0]


def decisions(records: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result = []
    for record in records:
        if record.get("event") == "language_action_decision":
            result.append(
                {
                    "event": record["event"],
                    "step": record["step"],
                    "decision": record["decision"],
                    "todo_list_after": record["todo_list_after"],
                }
            )
        elif record.get("event") == "vision_action_decision":
            result.append(
                {
                    "event": record["event"],
                    "step": record["step"],
                    "decision": record["bbox"],
                }
            )
    return result


def verify_run_metadata(
    run_dir: Path,
    *,
    run_id: str,
    protocol_id: str,
    trial_index: int,
    mode: str,
    maximum_steps: int,
) -> None:
    for relative in (
        "manifest.json",
        "effective_config.yaml",
        "traces/episode_trace.jsonl",
        "metrics/stats_ep_ckpt_val_unseen_r0_w1.json",
        "metrics/model_usage_stats_val_unseen_r0_w1.json",
    ):
        require((run_dir / relative).is_file(), f"{run_id} missing {relative}")
    manifest = load_json(run_dir / "manifest.json")
    require(manifest.get("run_id") == run_id, f"{run_id} manifest mismatch")
    require(
        manifest.get("experiment_id") == protocol_id,
        f"{run_id} protocol mismatch",
    )
    run_metadata = manifest.get("run", {})
    require(
        int(run_metadata.get("trial_index")) == trial_index,
        f"{run_id} trial mismatch",
    )
    require(
        run_metadata.get("source_run_id")
        == "reconstruction-r3-live-smoke-02",
        f"{run_id} source mismatch",
    )
    config = (run_dir / "effective_config.yaml").read_text(encoding="utf-8")
    require(f"MODE: {mode}" in config, f"{run_id} Gate mode mismatch")
    require("MODE: full" in config, f"{run_id} replay mode mismatch")
    require(
        f"MAX_EPISODE_STEPS: {maximum_steps}" in config,
        f"{run_id} step bound mismatch",
    )
    usage = load_json(
        run_dir / "metrics/model_usage_stats_val_unseen_r0_w1.json"
    )
    total_calls = int(usage["total_calls"])
    require(total_calls == 0, f"{run_id} made {total_calls} provider calls")


def verify(project_root: Path = PROJECT_ROOT) -> Dict[str, Any]:
    protocol = load_json(PROTOCOL_PATH)
    require(
        protocol["status"] == "precommitted",
        "protocol was not precommitted",
    )
    source = protocol["source"]
    source_trace = project_root / source["trace_path"]
    derived_trace = project_root / source["derived_trace_path"]
    require(
        sha256(source_trace) == source["trace_sha256"],
        "source trace hash mismatch",
    )
    require(
        sha256(derived_trace) == source["derived_trace_sha256"],
        "derived trace hash mismatch",
    )

    control_id = protocol["runs"][0]["run_id"]
    treatment_id = protocol["runs"][1]["run_id"]
    control_dir = project_root / "artifacts/runs" / control_id
    treatment_dir = project_root / "artifacts/runs" / treatment_id
    verify_run_metadata(
        control_dir,
        run_id=control_id,
        protocol_id=protocol["protocol_id"],
        trial_index=1,
        mode="selective_enforced",
        maximum_steps=254,
    )
    verify_run_metadata(
        treatment_dir,
        run_id=treatment_id,
        protocol_id=protocol["protocol_id"],
        trial_index=2,
        mode="terminal_enforced",
        maximum_steps=253,
    )

    control = load_jsonl(control_dir / "traces/episode_trace.jsonl")
    treatment = load_jsonl(treatment_dir / "traces/episode_trace.jsonl")
    control_decisions = decisions(control)
    treatment_decisions = decisions(treatment)
    require(
        control_decisions == treatment_decisions,
        "paired decisions diverged through the STOP boundary",
    )
    require(
        len(control_decisions) > 0
        and control_decisions[-1]["event"] == "vision_action_decision"
        and control_decisions[-1]["step"] == 252
        and control_decisions[-1]["decision"]["action"] == "STOP",
        "paired trace did not end with the registered step-252 STOP",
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
    require(control_stop.get("action_name") == "STOP", "control STOP not executed")

    terminal_record = exactly_one(
        treatment, event="terminal_evidence_recorded", step=252
    )
    require(
        terminal_record.get("aggregate_relation") == "conflicts",
        "treatment aggregate did not preserve the continuity conflict",
    )
    deferred = exactly_one(treatment, event="terminal_stop_deferred", step=252)
    require(
        deferred.get("deferral_count") == 1
        and deferred.get("verification_count") == 1
        and deferred.get("regenerate_candidate") is True,
        "treatment did not project the registered first deferral",
    )
    exactly_one(treatment, event="terminal_verification_requested", step=252)
    require(
        not any(
            record.get("event") in {"stop_action_queued", "action_execute"}
            and record.get("step", 0) >= 252
            for record in treatment
        ),
        "treatment executed an action after the unsupported STOP",
    )
    require(
        not any(
            record.get("event") == "visual_target_projected"
            and record.get("step", 0) >= 252
            for record in treatment
        ),
        "treatment projected the STOP bbox into a waypoint",
    )
    exactly_one(control, event="episode_end")
    exactly_one(treatment, event="episode_end")

    result = {
        "accepted": True,
        "control": {
            "run_id": control_id,
            "schema": control_envelope["schema_version"],
            "mode": control_envelope["gate_result"]["mode"],
            "stop_executed": True,
        },
        "decision_count": len(control_decisions),
        "paired_decisions_identical": True,
        "protocol_id": protocol["protocol_id"],
        "provider_calls": 0,
        "treatment": {
            "aggregate_relation": terminal_record["aggregate_relation"],
            "disposition": "deferred",
            "mode": treatment_envelope["gate_result"]["mode"],
            "schema": treatment_envelope["schema_version"],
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


def main() -> None:
    print(json.dumps(verify(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
