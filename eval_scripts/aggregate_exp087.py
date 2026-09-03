#!/usr/bin/env python3
"""Aggregate EXP-087 without imputing incomplete paired units."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from statistics import mean

from eval_scripts.evaluation_contract import materialize_evaluation_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.treatment_contract import evaluate_run, write_run_evaluation


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp087_unseen_multiworker_30x3.json",
))
CONDITIONS = ("normal", "injected", "mechanism")


def load_run(protocol: dict, path: Path) -> dict | None:
    slug = protocol["protocol_id"].lower().replace("-", "")
    pattern = re.compile(
        rf"^{slug}-u(?P<unit>\d+)-ep(?P<episode>\d+)-"
        r"(?P<condition>normal|injected|mechanism)(?:-retry\d+)?$"
    )
    match = pattern.match(path.name)
    if not match:
        return None
    episode_id = match.group("episode")
    metrics_path = path / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    trace_path = path / "traces/episode_trace.jsonl"
    if not metrics_path.is_file() or not trace_path.is_file():
        return None
    events = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not any(event.get("event") == "episode_end" for event in events):
        return None
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))[episode_id]
    condition = match.group("condition")
    isolation_path = path / "state_isolation.json"
    isolation = (
        json.loads(isolation_path.read_text(encoding="utf-8"))
        if isolation_path.is_file()
        else {"valid": False, "checks": {}}
    )
    treatment = None
    if condition == "mechanism":
        treatment = evaluate_run(protocol, path)
        if not (path / "treatment_delivery.json").is_file():
            treatment = write_run_evaluation(protocol, path)
    activation = any(e.get("event") == "landmark_mismatch_recovery_activated" for e in events)
    conflict = any(e.get("event") == "landmark_observation" and e.get("conflicting") for e in events)
    belief_snapshots = [
        e for e in events if e.get("event") == "landmark_belief_snapshot_committed"
    ]
    questions = [e for e in events if e.get("event") == "dialogue_help_requested"]
    ready_beliefs = sum(bool(e.get("ask_ready")) for e in belief_snapshots)
    return {
        "run_id": path.name,
        "unit_index": int(match.group("unit")),
        "replicate": 1,
        "episode_id": episode_id,
        "condition": condition,
        "metrics": {
            key: metrics[key]
            for key in (
                "success", "oracle_success", "spl", "ndtw",
                "distance_to_goal", "path_length", "steps_taken",
            )
        },
        "lifecycle": {
            "opportunity": any(e.get("event") == "landmark_mismatch_opportunity" for e in events),
            "activation": activation,
            "conflict": conflict,
            "unresolved_conflict": conflict and not activation,
            "question": bool(questions),
            "questions": len(questions),
            "belief_snapshots": len(belief_snapshots),
            "ready_belief_snapshots": ready_beliefs,
            "belief_ask_mismatch": (
                (ready_beliefs > 0 and len(questions) != 1)
                or (ready_beliefs == 0 and len(questions) != 0)
            ),
            "duplicate_questions": max(0, len(questions) - 1),
            "answer_confirmed": any(e.get("event") == "dialogue_facts_updated" and e.get("fact_status") == "confirmed" for e in events),
            "objective_replaced": any(e.get("event") == "confirmed_instruction_patch_applied" for e in events),
            "route_invalidated": any(e.get("event") == "stale_route_state_invalidated" for e in events),
            "authority_violations": sum(e.get("event") == "authority_contract_violation" for e in events),
        },
        "treatment": treatment,
        "state_isolation": isolation,
    }


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    records = [
        record
        for path in sorted((artifacts / "runs").glob(
            f"{protocol['protocol_id'].lower().replace('-', '')}-*"
        ))
        if (record := load_run(protocol, path))
    ]
    # Prefer a completed retry over its incomplete canonical predecessor.
    canonical = {}
    for record in records:
        key = (record["unit_index"], record["condition"])
        canonical[key] = record
    records = sorted(canonical.values(), key=lambda item: (item["unit_index"], CONDITIONS.index(item["condition"])))
    condition_summary = {}
    for condition in CONDITIONS:
        selected = [record for record in records if record["condition"] == condition]
        condition_summary[condition] = {
            "n": len(selected),
            "successes": sum(float(record["metrics"]["success"]) for record in selected),
            "success_rate": mean(float(record["metrics"]["success"]) for record in selected) if selected else None,
            "mean_spl": mean(float(record["metrics"]["spl"]) for record in selected) if selected else None,
            "mean_ndtw": mean(float(record["metrics"]["ndtw"]) for record in selected) if selected else None,
            "mean_distance_to_goal": mean(float(record["metrics"]["distance_to_goal"]) for record in selected) if selected else None,
        }
    units = {}
    for record in records:
        units.setdefault((1, record["episode_id"]), {})[record["condition"]] = record
    complete_units = [unit for unit in units.values() if set(unit) == set(CONDITIONS)]
    wins = sum(unit["mechanism"]["metrics"]["success"] > unit["injected"]["metrics"]["success"] for unit in complete_units)
    losses = sum(unit["mechanism"]["metrics"]["success"] < unit["injected"]["metrics"]["success"] for unit in complete_units)
    injection_harm = sum(unit["normal"]["metrics"]["success"] > unit["injected"]["metrics"]["success"] for unit in complete_units)
    injection_improvements = sum(unit["normal"]["metrics"]["success"] < unit["injected"]["metrics"]["success"] for unit in complete_units)
    mechanism = [record for record in records if record["condition"] == "mechanism"]
    authority_violations = sum(record["lifecycle"]["authority_violations"] for record in records)
    treatment_invalid = [
        record["run_id"]
        for record in mechanism
        if record["treatment"] and not record["treatment"]["contract_valid"]
    ]
    isolation_invalid = [
        record["run_id"] for record in records
        if not record["state_isolation"]["valid"]
    ]
    complete = len(records) == protocol["design"]["planned_runs"] and len(complete_units) == 30
    positive = complete and (
        condition_summary["mechanism"]["successes"] > condition_summary["injected"]["successes"]
        and wins > losses
        and authority_violations == 0
        and not treatment_invalid
        and not isolation_invalid
    )
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if complete else "partial",
        "verdict": "positive_signal" if positive else "no_positive_signal" if complete else "partial",
        "canonical_runs": len(records),
        "planned_runs": protocol["design"]["planned_runs"],
        "complete_paired_units": len(complete_units),
        "planned_paired_units": 30,
        "condition_summary": condition_summary,
        "paired_mechanism_vs_injected": {
            "wins": wins,
            "losses": losses,
            "ties": len(complete_units) - wins - losses,
            "success_difference": sum(
                unit["mechanism"]["metrics"]["success"] - unit["injected"]["metrics"]["success"]
                for unit in complete_units
            ),
        },
        "paired_normal_vs_injected": {
            "normal_wins": injection_harm,
            "injected_wins": injection_improvements,
            "ties": len(complete_units) - injection_harm - injection_improvements,
            "success_difference": sum(
                unit["normal"]["metrics"]["success"] - unit["injected"]["metrics"]["success"]
                for unit in complete_units
            ),
        },
        "normal_minus_mechanism_success_gap": (
            condition_summary["normal"]["successes"]
            - condition_summary["mechanism"]["successes"]
        ),
        "mechanism_lifecycle": {
            key: sum(record["lifecycle"][key] for record in mechanism)
            for key in (
                "opportunity", "activation", "question", "answer_confirmed",
                "objective_replaced", "route_invalidated", "conflict",
                "unresolved_conflict", "questions", "belief_snapshots",
                "ready_belief_snapshots", "belief_ask_mismatch",
                "duplicate_questions",
            )
        },
        "integrity": {
            "authority_violations": authority_violations,
            "treatment_invalid_runs": treatment_invalid,
            "state_isolation_invalid_runs": isolation_invalid,
            "gpu_telemetry": str(
                artifacts / "experiments" / protocol["protocol_id"] /
                "gpu_telemetry.csv"
            ),
        },
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }
    output = artifacts / "experiments" / protocol["protocol_id"]
    output.mkdir(parents=True, exist_ok=True)
    materialize_evaluation_summary(
        protocol,
        summary,
        artifacts / "experiments",
        require_complete=complete,
    )
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        key: summary[key]
        for key in (
            "status", "verdict", "canonical_runs", "complete_paired_units",
            "condition_summary", "paired_mechanism_vs_injected",
            "paired_normal_vs_injected", "normal_minus_mechanism_success_gap",
            "mechanism_lifecycle", "integrity",
        )
    }, indent=2))


if __name__ == "__main__":
    main()
