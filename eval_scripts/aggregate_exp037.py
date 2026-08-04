#!/usr/bin/env python3
"""Aggregate completed EXP-037 Runs without imputing missing conditions."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

from eval_scripts.evaluation_contract import materialize_evaluation_summary
from typing import Optional


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "artifacts/runs"
OUTPUT = ROOT / "artifacts/experiments/EXP-037"
CONDITIONS = ("normal", "injected", "mechanism")


def load_run(run_root: Path) -> Optional[dict]:
    parts = run_root.name.split("-")
    if len(parts) < 4 or parts[0] != "exp037":
        return None
    replicate = int(parts[1][1:])
    episode_id = parts[2][2:]
    condition = parts[3]
    metrics_path = run_root / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    trace_path = run_root / "traces/episode_trace.jsonl"
    if not metrics_path.is_file() or not trace_path.is_file():
        return None
    events = []
    with trace_path.open(encoding="utf-8") as source:
        for line in source:
            record = json.loads(line)
            events.append(record)
    if not any(event.get("event") == "episode_end" for event in events):
        return None
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))[episode_id]
    return {
        "run_id": run_root.name,
        "replicate": replicate,
        "episode_id": episode_id,
        "condition": condition,
        "metrics": metrics,
        "lifecycle": {
            "mismatch_activated": any(e.get("event") == "landmark_mismatch_recovery_activated" for e in events),
            "questions": sum(e.get("event") == "dialogue_help_requested" for e in events),
            "replacement_observed": any(
                e.get("event") == "dialogue_execution_validated"
                and e.get("boundary") == "replacement_observation"
                and e.get("observation", {}).get("clarification_landmark_visibility") == "observed"
                for e in events
            ),
            "timeout": any(e.get("event") == "recovery_terminal_selected" and e.get("terminal_reason") == "recovery_execution_timeout" for e in events),
            "terminal_evidence_recorded": any(e.get("event") == "terminal_evidence_recorded" for e in events),
            "authority_violations": sum(e.get("event") == "authority_contract_violation" for e in events),
        },
    }


def main() -> None:
    records = [record for path in sorted(RUNS.glob("exp037-*")) if (record := load_run(path))]
    by_condition = {}
    for condition in CONDITIONS:
        selected = [record for record in records if record["condition"] == condition]
        by_condition[condition] = {
            "n": len(selected),
            "successes": sum(record["metrics"]["success"] for record in selected),
            "success_rate": mean(record["metrics"]["success"] for record in selected) if selected else None,
            "mean_spl": mean(record["metrics"]["spl"] for record in selected) if selected else None,
            "mean_ndtw": mean(record["metrics"]["ndtw"] for record in selected) if selected else None,
            "mean_distance_to_goal": mean(record["metrics"]["distance_to_goal"] for record in selected) if selected else None,
        }
    units = {}
    for record in records:
        units.setdefault((record["replicate"], record["episode_id"]), {})[record["condition"]] = record
    complete = [unit for unit in units.values() if set(unit) == set(CONDITIONS)]
    wins = sum(unit["mechanism"]["metrics"]["success"] > unit["injected"]["metrics"]["success"] for unit in complete)
    losses = sum(unit["mechanism"]["metrics"]["success"] < unit["injected"]["metrics"]["success"] for unit in complete)
    mechanism = [record for record in records if record["condition"] == "mechanism"]
    summary = {
        "protocol_id": "EXP-037",
        "status": "complete_primary_treatment_invalid" if len(records) == 90 else "partial",
        "completed_runs": len(records),
        "planned_runs": 90,
        "complete_paired_units": len(complete),
        "planned_paired_units": 30,
        "condition_summary": by_condition,
        "paired_mechanism_vs_injected": {
            "wins": wins,
            "losses": losses,
            "ties": len(complete) - wins - losses,
            "success_difference": sum(unit["mechanism"]["metrics"]["success"] - unit["injected"]["metrics"]["success"] for unit in complete),
        },
        "mechanism_lifecycle": {
            "runs": len(mechanism),
            "activated": sum(record["lifecycle"]["mismatch_activated"] for record in mechanism),
            "questions": sum(record["lifecycle"]["questions"] for record in mechanism),
            "replacement_observed": sum(record["lifecycle"]["replacement_observed"] for record in mechanism),
            "timeouts": sum(record["lifecycle"]["timeout"] for record in mechanism),
            "terminal_evidence_recorded": sum(record["lifecycle"]["terminal_evidence_recorded"] for record in mechanism),
            "authority_violations": sum(record["lifecycle"]["authority_violations"] for record in mechanism),
        },
        "claim_boundary": (
            "Primary treatment was not delivered: all 30 mechanism Runs had "
            "zero mismatch opportunities and zero activations because replayed "
            "normal TODO state made the injected landmark ineligible. Normal "
            "and injected Runs remain frozen controls; mechanism effectiveness "
            "must not be inferred from EXP-037."
            if len(records) == 90
            else "Partial results are descriptive only; no EXP-037 effectiveness "
            "conclusion is permitted before 90/90 Runs."
        ),
        "records": records,
    }
    protocol = json.loads((ROOT / "experiment_protocols/exp037_shared_prefix_30x3.json").read_text(encoding="utf-8"))
    materialize_evaluation_summary(protocol, summary, ROOT / "artifacts/experiments")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# EXP-037 progress report",
        "",
        f"Status: {summary['status']} ({len(records)}/90 Runs; {len(complete)}/30 complete paired units).",
        "",
        "| Condition | N | Successes | Success rate | Mean SPL | Mean nDTW | Mean distance |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for condition in CONDITIONS:
        item = by_condition[condition]
        lines.append(f"| {condition} | {item['n']} | {item['successes']:.0f} | {item['success_rate']:.3f} | {item['mean_spl']:.3f} | {item['mean_ndtw']:.3f} | {item['mean_distance_to_goal']:.3f} |")
    lines += [
        "",
        f"Paired mechanism vs injected: wins={wins}, losses={losses}, ties={len(complete) - wins - losses}, success difference={summary['paired_mechanism_vs_injected']['success_difference']:.0f}.",
        "",
        "Mechanism lifecycle: " + json.dumps(summary["mechanism_lifecycle"], ensure_ascii=False),
        "",
        summary["claim_boundary"],
    ]
    (OUTPUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("status", "completed_runs", "complete_paired_units", "condition_summary", "paired_mechanism_vs_injected", "mechanism_lifecycle", "claim_boundary")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
