#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from eval_scripts.evaluation_contract import materialize_evaluation_summary


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "artifacts/runs"
OUTPUT = ROOT / "artifacts/experiments/EXP-069"
PROTOCOL_PATH = ROOT / "experiment_protocols/exp069_canonical_task_state_5x3.json"
CONDITIONS = ("normal", "injected", "mechanism")


def load_run(path: Path):
    parts = path.name.split("-")
    if len(parts) < 4 or parts[0] != "exp069":
        return None
    episode_id, condition = parts[2][2:], parts[3]
    metrics_path = path / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    trace_path = path / "traces/episode_trace.jsonl"
    if not metrics_path.is_file() or not trace_path.is_file():
        return None
    events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not any(event.get("event") == "episode_end" for event in events):
        return None
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))[episode_id]
    return {
        "run_id": path.name,
        "replicate": 1,
        "episode_id": episode_id,
        "condition": condition,
        "metrics": metrics,
        "lifecycle": {
            "opportunity": any(e.get("event") == "landmark_mismatch_opportunity" for e in events),
            "activation": any(e.get("event") == "landmark_mismatch_recovery_activated" for e in events),
            "question": any(e.get("event") == "dialogue_help_requested" for e in events),
            "objective_replaced": any(e.get("event") == "confirmed_instruction_patch_applied" for e in events),
            "route_invalidated": any(e.get("event") == "stale_route_state_invalidated" for e in events),
            "state_commits": sum(e.get("event") == "canonical_task_state_committed" for e in events),
            "authority_violations": sum(e.get("event") == "authority_contract_violation" for e in events),
        },
    }


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    records = [record for path in sorted(RUNS.glob("exp069-*")) if (record := load_run(path))]
    condition_summary = {}
    for condition in CONDITIONS:
        selected = [record for record in records if record["condition"] == condition]
        condition_summary[condition] = {
            "n": len(selected),
            "successes": sum(float(r["metrics"]["success"]) for r in selected),
            "success_rate": mean(float(r["metrics"]["success"]) for r in selected) if selected else None,
            "mean_spl": mean(float(r["metrics"]["spl"]) for r in selected) if selected else None,
            "mean_ndtw": mean(float(r["metrics"]["ndtw"]) for r in selected) if selected else None,
            "mean_distance_to_goal": mean(float(r["metrics"]["distance_to_goal"]) for r in selected) if selected else None,
        }
    units = {}
    for record in records:
        units.setdefault((1, record["episode_id"]), {})[record["condition"]] = record
    complete = [unit for unit in units.values() if set(unit) == set(CONDITIONS)]
    wins = sum(u["mechanism"]["metrics"]["success"] > u["injected"]["metrics"]["success"] for u in complete)
    losses = sum(u["mechanism"]["metrics"]["success"] < u["injected"]["metrics"]["success"] for u in complete)
    mechanism = [r for r in records if r["condition"] == "mechanism"]
    summary = {
        "protocol_id": "EXP-069",
        "status": "complete" if len(records) == 15 else "partial",
        "canonical_runs": len(records),
        "planned_runs": 15,
        "complete_paired_units": len(complete),
        "condition_summary": condition_summary,
        "paired_mechanism_vs_injected": {"wins": wins, "losses": losses, "ties": len(complete) - wins - losses, "success_difference": sum(u["mechanism"]["metrics"]["success"] - u["injected"]["metrics"]["success"] for u in complete)},
        "mechanism_lifecycle": {key: sum(r["lifecycle"][key] for r in mechanism) for key in ("opportunity", "activation", "question", "objective_replaced", "route_invalidated", "state_commits", "authority_violations")},
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    materialize_evaluation_summary(
        protocol,
        summary,
        ROOT / "artifacts/experiments",
        require_complete=summary["status"] == "complete",
    )
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("status", "canonical_runs", "condition_summary", "paired_mechanism_vs_injected", "mechanism_lifecycle")}, indent=2))


if __name__ == "__main__":
    main()
