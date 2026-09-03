#!/usr/bin/env python3
"""Fail-closed aggregate for the EXP-170 three-condition system smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path
from statistics import mean

from eval_scripts.aggregate_exp087 import load_run
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp170 import load_protocol


CONDITIONS = ("normal", "injected", "mechanism")


def trace_events(run_root: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines()
        if line.strip()
    ]


def mechanism_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
    snapshots = [
        item for item in events
        if item.get("event") == "landmark_belief_snapshot_committed"
    ]
    ready = [item for item in snapshots if item.get("ask_ready")]
    questions = [
        item for item in events
        if item.get("event") == "dialogue_help_requested"
    ]
    patch_index = next((
        index for index, item in enumerate(events)
        if item.get("event") == "confirmed_instruction_patch_applied"
    ), None)
    post_patch = events[patch_index + 1:] if patch_index is not None else []
    lifecycle = {
        "activation": any(
            item.get("event") == "landmark_mismatch_recovery_activated"
            for item in events
        ),
        "answer_confirmed": any(
            item.get("event") == "dialogue_facts_updated"
            and item.get("fact_status") == "confirmed"
            for item in events
        ),
        "objective_replaced": patch_index is not None,
        "route_invalidated": any(
            item.get("event") == "stale_route_state_invalidated"
            for item in events
        ),
        "replacement_stop_executed": any(
            item.get("event") == "stop_action_queued"
            and item.get("final_disposition") == "evidence_supported"
            for item in post_patch
        ),
    }
    conditional_valid = (
        len(ready) == 1
        and len(questions) == 1
        and all(lifecycle.values())
        if ready
        else not questions and not lifecycle["activation"]
    )
    return {
        "atomic_observations": sum(
            item.get("event") == "atomic_landmark_observation"
            for item in events
        ),
        "observed_injected_landmark": any(
            item.get("event") == "atomic_landmark_observation"
            and item.get("visibility") == "observed"
            for item in events
        ),
        "belief_snapshots": len(snapshots),
        "ready_snapshots": len(ready),
        "questions": len(questions),
        "conditional_valid": conditional_valid,
        "lifecycle": lifecycle,
        "authority_violations": sum(
            item.get("event") == "authority_contract_violation"
            for item in events
        ),
    }


def rgb_audit_valid(protocol: dict) -> bool:
    records = {}
    for protocol_id in ("EXP-164", "EXP-165"):
        source = ROOT / f"artifacts/experiments/{protocol_id}/summary.json"
        if source.is_file():
            records.update({
                str(item["episode_id"]): item
                for item in json.loads(source.read_text())["records"]
            })
    return all(
        episode_id in records
        and records[episode_id].get("verdict") == "eligible_grounding_absent"
        and records[episode_id].get("position_verdicts")
        == ["not_observed", "not_observed"]
        for episode_id in protocol["cohort_selection"]["episode_ids"]
    )


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    slug = protocol["protocol_id"].lower().replace("-", "")
    records = [
        item for path in sorted((artifacts / "runs").glob(f"{slug}-*"))
        if (item := load_run(protocol, path)) is not None
    ]
    canonical = {
        (item["unit_index"], item["condition"]): item
        for item in records
    }
    records = sorted(
        canonical.values(),
        key=lambda item: (
            item["unit_index"], CONDITIONS.index(item["condition"])
        ),
    )
    units = {}
    for item in records:
        units.setdefault(item["unit_index"], {})[item["condition"]] = item
    complete_units = [
        unit for unit in units.values() if set(unit) == set(CONDITIONS)
    ]
    complete = len(records) == 9 and len(complete_units) == 3
    mechanism = [
        item for item in records if item["condition"] == "mechanism"
    ]
    mechanism_audits = {
        item["run_id"]: mechanism_audit(artifacts / "runs" / item["run_id"])
        for item in mechanism
    }
    summaries = {}
    for condition in CONDITIONS:
        selected = [item for item in records if item["condition"] == condition]
        summaries[condition] = {
            "n": len(selected),
            "successes": sum(item["metrics"]["success"] for item in selected),
            "mean_ndtw": mean(
                item["metrics"]["ndtw"] for item in selected
            ) if selected else None,
        }
    mechanism_wins = sum(
        unit["mechanism"]["metrics"]["success"]
        > unit["injected"]["metrics"]["success"]
        for unit in complete_units
    )
    mechanism_losses = sum(
        unit["mechanism"]["metrics"]["success"]
        < unit["injected"]["metrics"]["success"]
        for unit in complete_units
    )
    normal_wins = sum(
        unit["normal"]["metrics"]["success"]
        > unit["injected"]["metrics"]["success"]
        for unit in complete_units
    )
    ready_successes = sum(
        audit["ready_snapshots"] == 1
        and record["metrics"]["success"] == 1
        for record in mechanism
        for audit in (mechanism_audits[record["run_id"]],)
    )
    gates = {
        "nine_operational_runs": complete,
        "three_complete_paired_units": complete,
        "registered_rgb_negative_injections": rgb_audit_valid(protocol),
        "state_isolation": complete and all(
            item["state_isolation"]["valid"] for item in records
        ),
        "treatment_configuration": complete and all(
            item["treatment"] and item["treatment"]["contract_valid"]
            for item in mechanism
        ),
        "zero_authority_violations": complete and all(
            audit["authority_violations"] == 0
            for audit in mechanism_audits.values()
        ),
        "mechanism_evidence_delivery": complete and all(
            audit["atomic_observations"] >= 1
            and audit["belief_snapshots"] >= 1
            for audit in mechanism_audits.values()
        ),
        "runtime_injected_landmark_not_observed": complete and all(
            not audit["observed_injected_landmark"]
            for audit in mechanism_audits.values()
        ),
        "conditional_ask_authorization": complete and all(
            audit["conditional_valid"]
            for audit in mechanism_audits.values()
        ),
        "at_least_one_successful_ready_recovery": complete and ready_successes >= 1,
        "injection_has_observed_harm": complete and normal_wins >= 1,
        "mechanism_directionally_improves": (
            complete
            and summaries["mechanism"]["successes"]
            > summaries["injected"]["successes"]
            and mechanism_wins > mechanism_losses
        ),
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if complete else "partial",
        "passed": complete and all(gates.values()),
        "gates": gates,
        "condition_summary": summaries,
        "paired": {
            "mechanism_wins": mechanism_wins,
            "mechanism_losses": mechanism_losses,
            "normal_wins_over_injected": normal_wins,
            "ready_recovery_successes": ready_successes,
        },
        "mechanism_audits": mechanism_audits,
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments" / summary["protocol_id"] / "summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "condition_summary": summary["condition_summary"],
        "paired": summary["paired"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP170_SMOKE_GATE_FAILED")


if __name__ == "__main__":
    main()
