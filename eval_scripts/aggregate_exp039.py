"""Fail-closed EXP-039 aggregate against frozen EXP-037 controls."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from eval_scripts.exp009_common import ROOT
from eval_scripts.evaluation_contract import materialize_evaluation_summary
from eval_scripts.run_exp039 import load_protocol
from eval_scripts.treatment_contract import evaluate_run, population_gate


RUNS = ROOT / "artifacts/runs"
OUTPUT = ROOT / "artifacts/experiments/EXP-039"
SOURCE = ROOT / "artifacts/experiments/EXP-037/summary.json"


def load_record(
    protocol: dict, path: Path, run_prefix: str = "exp039"
) -> dict | None:
    parts = path.name.split("-")
    if len(parts) < 4 or parts[0] != run_prefix or parts[3] != "mechanism":
        return None
    trace = path / "traces/episode_trace.jsonl"
    metrics = path / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    if not trace.is_file() or not metrics.is_file():
        return None
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    if not any(event.get("event") == "episode_end" for event in events):
        return None
    episode_id = parts[2][2:]
    return {
        "run_id": path.name,
        "replicate": int(parts[1][1:]),
        "episode_id": episode_id,
        "condition": "mechanism",
        "metrics": json.loads(metrics.read_text(encoding="utf-8"))[episode_id],
        "treatment": evaluate_run(protocol, path),
    }


def summarize(protocol: dict, records: list[dict], injected: dict, gate: dict) -> dict:
    keys = [(item["replicate"], item["episode_id"]) for item in records]
    unique = len(keys) == len(set(keys))
    contract_valid = all(item["treatment"]["contract_valid"] for item in records)
    safety_valid = all(
        item["treatment"]["authority_violations"] == 0 for item in records
    )
    complete = len(records) == protocol["resource_envelope"]["runs"]
    treatment_valid = complete and unique and contract_valid and safety_valid and gate["status"] == "passed"
    status = (
        "operationally_complete_treatment_valid" if treatment_valid else
        "operationally_complete_treatment_invalid" if complete else "partial"
    )
    paired = None
    if treatment_valid:
        pairs = [(item, injected[(item["replicate"], item["episode_id"])]) for item in records]
        wins = sum(m["metrics"]["success"] > i["metrics"]["success"] for m, i in pairs)
        losses = sum(m["metrics"]["success"] < i["metrics"]["success"] for m, i in pairs)
        paired = {"wins": wins, "losses": losses, "ties": len(pairs) - wins - losses}
    return {
        "protocol_id": protocol["protocol_id"],
        "status": status,
        "operationally_complete": complete,
        "treatment_valid": treatment_valid,
        "completed_runs": len(records),
        "planned_runs": protocol["resource_envelope"]["runs"],
        "contract_hash": gate["contract_hash"],
        "population_gate": gate,
        "integrity": {
            "unique_units": unique,
            "contract_valid": contract_valid,
            "safety_valid": safety_valid,
        },
        "mechanism_summary": {
            "n": len(records),
            "success_rate": mean(item["metrics"]["success"] for item in records) if records else None,
        },
        "paired_mechanism_vs_frozen_injected": paired,
        "claim_boundary": (
            protocol["maximum_claim"] if treatment_valid else
            "No effectiveness claim is permitted until operational, treatment-delivery, uniqueness and safety gates all pass."
        ),
        "records": records,
    }


def main() -> None:
    protocol = load_protocol()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    injected = {
        (item["replicate"], str(item["episode_id"])): item
        for item in source["records"] if item["condition"] == "injected"
    }
    records = [
        record for path in sorted(RUNS.glob("exp039-*-mechanism*"))
        if (record := load_record(protocol, path)) is not None
    ]
    gate = population_gate(protocol, RUNS)
    summary = summarize(protocol, records, injected, gate)
    if protocol.get("evaluation_contract"):
        materialize_evaluation_summary(
            protocol, summary, ROOT / "artifacts/experiments",
            require_complete=summary["operationally_complete"],
        )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (OUTPUT / "REPORT.md").write_text(
        f"# EXP-039 report\n\nStatus: {summary['status']}\n\n"
        f"Treatment valid: {summary['treatment_valid']}\n\n"
        f"{summary['claim_boundary']}\n",
        encoding="utf-8",
    )
    print(json.dumps({key: summary[key] for key in (
        "status", "completed_runs", "treatment_valid", "population_gate", "integrity"
    )}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
