#!/usr/bin/env python3
"""Provenance-neutral Canonical grounding audit over EXP-168 traces."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT


EXPECTED_EPISODES = {"1061", "1307", "140", "432", "1301"}


def record(run_root: Path) -> dict | None:
    trace = run_root / "traces/episode_trace.jsonl"
    isolation = run_root / "state_isolation.json"
    if not trace.is_file() or not isolation.is_file():
        return None
    events = [
        json.loads(line)
        for line in trace.read_text().splitlines()
        if line.strip()
    ]
    end = next(
        (item for item in reversed(events) if item.get("event") == "episode_end"),
        None,
    )
    if end is None:
        return None
    language_grounding = [
        item for item in events
        if item.get("event") == "evidence_item_recorded"
        and item.get("evidence_item", {}).get("producer")
        == "language_panorama_todo_observation"
    ]
    arrival_grounding = [
        item for item in events
        if item.get("event") == "route_prerequisite_grounded_from_arrival"
        and len(item.get("evidence_ids", ())) >= 2
        and item.get("objective_id")
        and item.get("route_version") is not None
    ]
    snapshots = [
        item for item in events
        if item.get("event") == "landmark_belief_snapshot_committed"
    ]
    ready = [item for item in snapshots if item.get("ask_ready")]
    questions = [
        item for item in events
        if item.get("event") == "dialogue_help_requested"
    ]
    assessments = {
        belief["belief_type"]: belief["assessment"]
        for snapshot in snapshots
        for belief in snapshot["belief_set"]["beliefs"]
    }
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
        "objective_replaced": any(
            item.get("event") == "confirmed_instruction_patch_applied"
            for item in events
        ),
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
    ready_lifecycle = (
        len(ready) == 1
        and len(questions) == 1
        and all(lifecycle.values())
    )
    conditional_valid = (
        ready_lifecycle
        if ready
        else not questions and not lifecycle["activation"]
    )
    atomic = [
        item for item in events
        if item.get("event") == "atomic_landmark_observation"
    ]
    return {
        "run_id": run_root.name,
        "episode_id": str(end["episode_id"]),
        "grounding_provenance": {
            "language": len(language_grounding),
            "proposal_bound_arrival": len(arrival_grounding),
        },
        "grounding_delivered": bool(language_grounding or arrival_grounding),
        "atomic_observation_count": len(atomic),
        "snapshot_count": len(snapshots),
        "ready_count": len(ready),
        "question_count": len(questions),
        "assessments": assessments,
        "lifecycle": lifecycle,
        "conditional_valid": conditional_valid,
        "state_isolation_valid": json.loads(isolation.read_text())["valid"],
    }


def build_summary(artifacts: Path) -> dict:
    records = [
        item
        for path in sorted((artifacts / "runs").glob("exp168-*-mechanism*"))
        if (item := record(path)) is not None
    ]
    complete = {item["episode_id"] for item in records} == EXPECTED_EPISODES
    categories = {
        "ready": sum(item["ready_count"] == 1 for item in records),
        "contradicted": sum(
            item["assessments"].get("expected_landmark_mismatch")
            == "contradicted"
            for item in records
        ),
        "inconclusive": sum(
            item["assessments"].get("bounded_visual_verification_complete")
            == "inconclusive"
            for item in records
        ),
    }
    gates = {
        "five_operational_runs": complete,
        "canonical_grounding_delivered": complete and all(
            item["grounding_delivered"] for item in records
        ),
        "atomic_observation_delivered": complete and all(
            item["atomic_observation_count"] >= 1 for item in records
        ),
        "belief_snapshot_delivered": complete and all(
            item["snapshot_count"] >= 1 for item in records
        ),
        "conditional_authorization": complete and all(
            item["conditional_valid"] for item in records
        ),
        "state_isolation": complete and all(
            item["state_isolation_valid"] for item in records
        ),
        "ready_branch_delivered": complete and categories["ready"] >= 1,
        "contradicted_branch_delivered": (
            complete and categories["contradicted"] >= 1
        ),
        "inconclusive_branch_delivered": (
            complete and categories["inconclusive"] >= 1
        ),
    }
    return {
        "protocol_id": "EXP-169",
        "source_protocol_id": "EXP-168",
        "status": "complete" if complete else "incomplete",
        "passed": complete and all(gates.values()),
        "categories": categories,
        "gates": gates,
        "records": records,
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-169/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if not summary["passed"]:
        raise RuntimeError("EXP169_GATE_FAILED")


if __name__ == "__main__":
    main()
