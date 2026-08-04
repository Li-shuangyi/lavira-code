#!/usr/bin/env python3
"""Aggregate EXP-038 mechanisms against frozen EXP-037 injected controls."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from eval_scripts.evaluation_contract import materialize_evaluation_summary


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "artifacts/runs"
OUTPUT = ROOT / "artifacts/experiments/EXP-038"
SOURCE = ROOT / "artifacts/experiments/EXP-037/summary.json"


def load_mechanism(path: Path) -> dict | None:
    parts = path.name.split("-")
    if len(parts) < 4 or parts[0] != "exp038" or parts[3] != "mechanism":
        return None
    replicate = int(parts[1][1:])
    episode_id = parts[2][2:]
    trace_path = path / "traces/episode_trace.jsonl"
    metrics_path = path / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    if not trace_path.is_file() or not metrics_path.is_file():
        return None
    events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
    if not any(event.get("event") == "episode_end" for event in events):
        return None
    return {
        "run_id": path.name,
        "replicate": replicate,
        "episode_id": episode_id,
        "condition": "mechanism",
        "metrics": json.loads(metrics_path.read_text(encoding="utf-8"))[episode_id],
        "lifecycle": {
            "opportunity": any(e.get("event") == "landmark_mismatch_opportunity" for e in events),
            "activated": any(e.get("event") == "landmark_mismatch_recovery_activated" for e in events),
            "questions": sum(e.get("event") == "dialogue_help_requested" for e in events),
            "replacement_observed": any(
                e.get("event") == "dialogue_execution_validated"
                and e.get("boundary") == "replacement_observation"
                for e in events
            ),
            "authority_violations": sum(e.get("event") == "authority_contract_violation" for e in events),
        },
    }


def main() -> None:
    protocol = json.loads(
        (ROOT / "experiment_protocols/exp038_repaired_mechanism_rerun.json")
        .read_text(encoding="utf-8")
    )
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    injected = {
        (item["replicate"], str(item["episode_id"])): item
        for item in source["records"]
        if item["condition"] == "injected"
    }
    records = [
        record for path in sorted(RUNS.glob("exp038-*-mechanism*"))
        if (record := load_mechanism(path)) is not None
    ]
    pairs = [(record, injected[(record["replicate"], record["episode_id"])]) for record in records]
    wins = sum(m["metrics"]["success"] > i["metrics"]["success"] for m, i in pairs)
    losses = sum(m["metrics"]["success"] < i["metrics"]["success"] for m, i in pairs)
    lifecycle = {
        "runs": len(records),
        "opportunities": sum(item["lifecycle"]["opportunity"] for item in records),
        "activated": sum(item["lifecycle"]["activated"] for item in records),
        "questions": sum(item["lifecycle"]["questions"] for item in records),
        "replacement_observed": sum(item["lifecycle"]["replacement_observed"] for item in records),
        "authority_violations": sum(item["lifecycle"]["authority_violations"] for item in records),
    }
    summary = {
        "protocol_id": "EXP-038",
        "status": (
            "stopped_before_pilot_completion"
            if protocol["status"] == "stopped_before_pilot_completion"
            else "complete" if len(records) == 30 else "partial"
        ),
        "completed_runs": len(records),
        "planned_runs": 30,
        "frozen_controls": {"protocol_id": "EXP-037", "injected_runs": 30},
        "mechanism_summary": {
            "n": len(records),
            "successes": sum(item["metrics"]["success"] for item in records),
            "success_rate": mean(item["metrics"]["success"] for item in records) if records else None,
            "mean_spl": mean(item["metrics"]["spl"] for item in records) if records else None,
            "mean_ndtw": mean(item["metrics"]["ndtw"] for item in records) if records else None,
            "mean_distance_to_goal": mean(item["metrics"]["distance_to_goal"] for item in records) if records else None,
        },
        "paired_mechanism_vs_frozen_injected": {
            "wins": wins,
            "losses": losses,
            "ties": len(pairs) - wins - losses,
            "success_difference": sum(m["metrics"]["success"] - i["metrics"]["success"] for m, i in pairs),
        },
        "mechanism_lifecycle": lifecycle,
        "claim_boundary": (
            "Zero Runs completed before the principal stopped pilot 1. The "
            "incomplete trace verifies configuration wiring and replay entry "
            "only; activation, recovery lifecycle, navigation effect, and "
            "population outcomes remain untested."
            if protocol["status"] == "stopped_before_pilot_completion"
            else "Frozen EXP-037 controls are reused; API-time drift remains "
            "a limitation. No unseen-cohort or mismatch-type-general claim "
            "is permitted."
        ),
        "records": records,
    }
    materialize_evaluation_summary(
        protocol, summary, ROOT / "artifacts/experiments",
        require_complete=len(records) == protocol["evaluation_contract"]["conditions"]["mechanism"]["expected_runs"],
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    m = summary["mechanism_summary"]
    paired = summary["paired_mechanism_vs_frozen_injected"]
    report = [
        "# EXP-038 progress report", "",
        f"Status: {summary['status']} ({len(records)}/30 repaired mechanism Runs).", "",
        "Frozen controls: EXP-037 normal=30 and injected=30; raw evidence unchanged.", "",
        f"Mechanism: successes={m['successes']:.0f}; success_rate={m['success_rate'] if m['success_rate'] is not None else 'n/a'}.", "",
        f"Paired vs frozen injected: wins={wins}, losses={losses}, ties={paired['ties']}, success difference={paired['success_difference']:.0f}.", "",
        "Lifecycle: " + json.dumps(lifecycle, ensure_ascii=False), "",
        summary["claim_boundary"],
    ]
    (OUTPUT / "REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("status", "completed_runs", "mechanism_summary", "paired_mechanism_vs_frozen_injected", "mechanism_lifecycle")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
