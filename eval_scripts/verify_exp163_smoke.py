#!/usr/bin/env python3
"""Fail closed before EXP-163 expands beyond its composition smoke."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from vlnce_baselines.utils.prompts import todo_completion_claim_is_consistent


def visual_terminal_composition_valid(run_root: Path) -> bool:
    events = [
        json.loads(line)
        for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines()
        if line.strip()
    ]
    pending = False
    deferrals = 0
    terminated = False
    for event in events:
        name = event.get("event")
        request = event.get("request", {})
        if name == "visual_reobservation_requested":
            if request.get("kind") == "local_next_best_view":
                pending = True
                deferrals = 0
            elif request.get("kind") == "exhausted":
                pending = False
        elif name == "atomic_landmark_observation" and pending:
            pending = False
        elif name == "visual_reobservation_deferred" and pending:
            deferrals += 1
            if deferrals > 3 or event.get("deferred_attempts") != deferrals:
                return False
        elif name == "visual_source_unavailable":
            if event.get("reason") == "next_best_view_not_reached":
                if not pending or deferrals != 3:
                    return False
            pending = False
        elif name in {
            "terminal_failure_deferred_for_visual_discriminator",
            "terminal_stop_deferred_for_visual_discriminator",
        }:
            if not pending or event.get("request_kind") not in {
                "reuse_panorama", "local_next_best_view"
            }:
                return False
        elif name == "terminal_stop_budget_exhausted" and pending:
            return False
        elif name == "bounded_visual_search_terminated":
            pending = False
            terminated = True
        elif terminated and name in {
            "language_action_decision", "vision_action_decision"
        }:
            return False
        elif name == "episode_end" and pending:
            return False
    return not pending


def target_identity_stop_guard_valid(run_root: Path) -> bool:
    """An accepted model STOP must follow atomic target verification."""
    atomic_observation_seen = False
    visual_discriminator_pending = False
    for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        name = event.get("event")
        request = event.get("request", {})
        if name == "visual_reobservation_requested":
            if request.get("kind") in {"reuse_panorama", "local_next_best_view"}:
                visual_discriminator_pending = True
            elif request.get("kind") == "exhausted":
                visual_discriminator_pending = False
        elif name == "atomic_landmark_observation":
            atomic_observation_seen = True
            visual_discriminator_pending = False
        elif name in {"visual_source_unavailable", "bounded_visual_search_terminated"}:
            visual_discriminator_pending = False
        elif (
            name == "stop_action_queued"
            and event.get("reason") == "accepted_model_stop"
            and (
                visual_discriminator_pending
                or not atomic_observation_seen
            )
        ):
            return False
    return True


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces/episode_trace.jsonl"
    return trace.exists() and any(
        json.loads(line).get("event") == "episode_end"
        for line in trace.read_text().splitlines()
        if line.strip()
    )


def no_stationary_depth_loop(run_root: Path) -> bool:
    """Reject a second visual-depth miss without any map-cell movement."""
    current_pose = None
    misses_at_pose = 0
    for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        agent_map = event.get("agent_map")
        if isinstance(agent_map, list) and len(agent_map) == 2:
            pose = tuple(agent_map)
            if pose != current_pose:
                current_pose = pose
                misses_at_pose = 0
        if event.get("event") == "visual_target_depth_unavailable":
            misses_at_pose += 1
            if misses_at_pose > 1:
                return False
    return True


def canonical_todo_contract_valid(run_root: Path) -> bool:
    """Completion prose may not repeatedly outrun Canonical TODO progress."""
    for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("event") != "language_action_decision":
            continue
        decision = event.get("decision", {})
        todos = event.get("todo_list_after", [])
        consistent = todo_completion_claim_is_consistent(
            {
                "reasoning_todo": decision.get("reasoning_todo", ""),
                "todo_updates": [],
            },
            current_todos=todos,
        )
        if not consistent and not decision.get(
            "todo_commit_correction_requested"
        ):
            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    args = parser.parse_args()
    protocol_id = os.environ.get("MIS_VLN_SMOKE_PROTOCOL_ID", "EXP-163")
    slug = protocol_id.lower().replace("-", "")
    root = args.artifacts_dir / "experiments" / protocol_id
    summary = json.loads((root / "summary.json").read_text())
    integrity = summary["integrity"]
    mechanism_runs = sorted(
        (args.artifacts_dir / "runs").glob(f"{slug}-u0[1-3]-*-mechanism*")
    )
    mechanism_runs = [run for run in mechanism_runs if has_episode_end(run)]
    gates = {
        "nine_canonical_runs": summary["canonical_runs"] == 9,
        "three_complete_units": summary["complete_paired_units"] == 3,
        "zero_authority_violations": integrity["authority_violations"] == 0,
        "valid_mechanism_configuration": not integrity["treatment_invalid_runs"],
        "state_isolation_valid": not integrity["state_isolation_invalid_runs"],
        "three_mechanism_runs": len(mechanism_runs) == 3,
        "visual_terminal_composition": (
            len(mechanism_runs) == 3
            and all(visual_terminal_composition_valid(run) for run in mechanism_runs)
        ),
        "no_stationary_depth_loop": (
            len(mechanism_runs) == 3
            and all(no_stationary_depth_loop(run) for run in mechanism_runs)
        ),
        "canonical_todo_contract": (
            len(mechanism_runs) == 3
            and all(canonical_todo_contract_valid(run) for run in mechanism_runs)
        ),
        "target_identity_stop_guard": (
            len(mechanism_runs) == 3
            and all(target_identity_stop_guard_valid(run) for run in mechanism_runs)
        ),
    }
    output = root / "smoke_gate.json"
    output.write_text(
        json.dumps({"passed": all(gates.values()), "gates": gates}, indent=2)
        + "\n"
    )
    if not all(gates.values()):
        raise RuntimeError(
            "EXP163_SMOKE_GATE_FAILED:" + json.dumps(gates, sort_keys=True)
        )
    print(json.dumps({"passed": True, "gates": gates}, indent=2))


if __name__ == "__main__":
    main()
