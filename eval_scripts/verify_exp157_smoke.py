#!/usr/bin/env python3
"""Fail closed before EXP-157 expands beyond its bounded-NBV smoke."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT


def bounded_nbv_valid(run_root: Path) -> bool:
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
        if name == "visual_reobservation_requested" and (
            event.get("request", {}).get("kind") == "local_next_best_view"
        ):
            pending = True
            deferrals = 0
        elif name == "visual_reobservation_deferred" and pending:
            deferrals += 1
            if deferrals > 3 or event.get("deferred_attempts") != deferrals:
                return False
        elif name == "visual_source_unavailable" and (
            event.get("reason") == "next_best_view_not_reached"
        ):
            if not pending or deferrals != 3:
                return False
            pending = False
        elif name == "bounded_visual_search_terminated":
            terminated = True
        elif terminated and name in {"language_action_decision", "vision_action_decision"}:
            return False
    return not pending


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces/episode_trace.jsonl"
    return trace.exists() and any(
        json.loads(line).get("event") == "episode_end"
        for line in trace.read_text().splitlines()
        if line.strip()
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    args = parser.parse_args()
    root = args.artifacts_dir / "experiments/EXP-157"
    summary = json.loads((root / "summary.json").read_text())
    integrity = summary["integrity"]
    mechanism_runs = sorted((args.artifacts_dir / "runs").glob("exp157-u0[1-3]-*-mechanism*"))
    mechanism_runs = [run for run in mechanism_runs if has_episode_end(run)]
    gates = {
        "nine_canonical_runs": summary["canonical_runs"] == 9,
        "three_complete_units": summary["complete_paired_units"] == 3,
        "zero_authority_violations": integrity["authority_violations"] == 0,
        "valid_mechanism_configuration": not integrity["treatment_invalid_runs"],
        "state_isolation_valid": not integrity["state_isolation_invalid_runs"],
        "three_mechanism_runs": len(mechanism_runs) == 3,
        "bounded_nbv_delivery": (
            len(mechanism_runs) == 3
            and all(bounded_nbv_valid(run) for run in mechanism_runs)
        ),
    }
    output = root / "smoke_gate.json"
    output.write_text(json.dumps({"passed": all(gates.values()), "gates": gates}, indent=2) + "\n")
    if not all(gates.values()):
        raise RuntimeError("EXP157_SMOKE_GATE_FAILED:" + json.dumps(gates, sort_keys=True))
    print(json.dumps({"passed": True, "gates": gates}, indent=2))


if __name__ == "__main__":
    main()
