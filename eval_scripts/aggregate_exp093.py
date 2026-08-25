#!/usr/bin/env python3
"""Aggregate EXP-093 with frozen EXP-092 normal/injected controls."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp087 import load_run
from eval_scripts.evaluation_contract import materialize_evaluation_summary
from eval_scripts.exp009_common import ROOT


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp093_immediate_ask_conflict_gate.json",
))


def _events(run_root: Path) -> list[dict]:
    trace = run_root / "traces/episode_trace.jsonl"
    return [
        json.loads(line)
        for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def lifecycle_gates(record: dict, run_root: Path) -> dict[str, bool]:
    events = _events(run_root)
    names = [event.get("event") for event in events]
    episode_id = str(record["episode_id"])
    conflicts = [
        index for index, name in enumerate(names)
        if name == "landmark_evidence_conflict_detected"
    ]
    questions = [
        index for index, name in enumerate(names)
        if name == "dialogue_help_requested"
    ]
    answers = [
        index for index, event in enumerate(events)
        if event.get("event") == "dialogue_facts_updated"
        and event.get("fact_status") == "confirmed"
    ]
    authority_safe = "authority_contract_violation" not in names
    if episode_id == "531":
        mismatch_triggers = [
            index for index, name in enumerate(names)
            if name == "landmark_not_observed"
        ]
        return {
            "operational_complete": "episode_end" in names,
            "negative_control_no_conflict": not conflicts,
            "negative_control_asks_have_registered_trigger": all(
                any(trigger < question for trigger in mismatch_triggers)
                for question in questions
            ),
            "authority_safe": authority_safe,
        }
    patch = next(
        (event for event in events if event.get("event") == "confirmed_instruction_patch_applied"),
        {},
    )
    invalidation = next(
        (event for event in events if event.get("event") == "stale_route_state_invalidated"),
        {},
    )
    gates = {
        "operational_complete": "episode_end" in names,
        "one_conflict_identity": len(conflicts) == 1,
        "one_immediate_ask": len(questions) == 1 and bool(conflicts)
        and questions[0] > conflicts[0],
        "answer_confirmed": len(answers) == 1
        and bool(conflicts) and answers[0] > conflicts[0],
        "objective_replaced": bool(patch.get("objective_id"))
        and patch.get("objective_id") != patch.get("previous_objective_id"),
        "route_invalidated": bool(patch)
        and invalidation.get("objective_id") == patch.get("objective_id"),
        "authority_safe": authority_safe,
    }
    if episode_id == "447":
        gates["conflict_bound_stop_handled"] = bool(answers) and not any(
            event.get("event") == "action_execute"
            and event.get("action_name") == "STOP"
            for event in events[conflicts[0] : answers[0]]
        )
    return gates


def lifecycle_gate_failure_fails(
    protocol: dict, complete: bool, gates_valid: bool
) -> bool:
    return (
        complete
        and not gates_valid
        and protocol.get("treatment_nondelivery_policy", "fail_fast")
        == "fail_fast"
    )


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    exp092_summary = json.loads(
        (artifacts / "experiments/EXP-092/summary.json").read_text(encoding="utf-8")
    )
    available_controls = {
        record.get("run_id") for record in exp092_summary.get("records", [])
    }
    required_controls = {
        run_id
        for conditions in protocol["historical_controls"].values()
        for run_id in conditions.values()
    }
    if not required_controls <= available_controls:
        raise RuntimeError("EXP093_HISTORICAL_CONTROL_MISMATCH")
    records = []
    slug = protocol["protocol_id"].lower().replace("-", "")
    for run_root in sorted((artifacts / "runs").glob(f"{slug}-*")):
        record = load_run(protocol, run_root)
        if record is None or record["condition"] != "mechanism":
            continue
        record["gates"] = lifecycle_gates(record, run_root)
        records.append(record)
    canonical = {}
    for record in records:
        canonical[str(record["episode_id"])] = record
    records = [canonical[key] for key in ("531", "1092", "447") if key in canonical]
    complete = len(records) == 3
    gates_valid = complete and all(all(record["gates"].values()) for record in records)
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if complete else "partial",
        "verdict": "lifecycle_passed" if gates_valid else "gate_failed" if complete else "partial",
        "planned_runs": 3,
        "canonical_runs": len(records),
        "records": records,
        "integrity": {
            "authority_violations": sum(
                record["lifecycle"]["authority_violations"] for record in records
            ),
            "all_lifecycle_gates_valid": gates_valid,
        },
        "maximum_claim": protocol["maximum_claim"],
    }
    materialize_evaluation_summary(
        protocol,
        summary,
        artifacts / "experiments",
        require_complete=complete,
    )
    output = artifacts / "experiments" / protocol["protocol_id"]
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "status": summary["status"],
        "verdict": summary["verdict"],
        "canonical_runs": summary["canonical_runs"],
        "integrity": summary["integrity"],
    }, indent=2), flush=True)
    if lifecycle_gate_failure_fails(protocol, complete, gates_valid):
        raise RuntimeError("EXP093_LIFECYCLE_GATE_FAILED")


if __name__ == "__main__":
    main()
