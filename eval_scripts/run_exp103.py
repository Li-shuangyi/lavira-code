#!/usr/bin/env python3
"""Generate current-snapshot natural route-frontier source traces."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from vlnce_baselines.injection.landmark_not_observed_detector import (
    landmark_observation_is_relevant,
)


PROTOCOL = ROOT / "experiment_protocols/exp103_current_route_frontier_sources.json"


def source_fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def main() -> None:
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    fingerprint = source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP103_CODE_SNAPSHOT_MISMATCH")
    artifacts = ROOT / "artifacts"
    experiment = artifacts / "experiments/EXP-103"
    if experiment.exists():
        raise RuntimeError("EXP103_EXPERIMENT_ALREADY_EXISTS")
    experiment.mkdir(parents=True)
    records = []
    for index, unit in enumerate(protocol["units"], 1):
        run_root = artifacts / "runs" / unit["run_id"]
        code = execute(
            protocol=protocol,
            episode_id=unit["episode_id"],
            condition="normal",
            run_id=unit["run_id"],
            trial_index=index,
            artifacts=artifacts,
            prefix_path=None,
            resolved_overrides=resolved_condition_overrides(
                protocol, "normal", None
            ),
        )
        if code != 0 or not has_episode_end(run_root):
            raise RuntimeError(f"EXP103_OPERATIONAL_FAILURE:{unit['run_id']}")
        events = [
            json.loads(line)
            for line in (run_root / "traces/episode_trace.jsonl")
            .read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        eligibility = next(
            (
                event
                for event in events
                if event.get("event") == "language_action_decision"
                and landmark_observation_is_relevant(
                    event.get("todo_list_after"), unit["original_landmark"]
                )
            ),
            None,
        )
        end = next(
            event for event in events if event.get("event") == "episode_end"
        )
        records.append({
            "episode_id": unit["episode_id"],
            "run_id": unit["run_id"],
            "route_frontier_reached": eligibility is not None,
            "eligibility_step": (
                eligibility.get("step") if eligibility is not None else None
            ),
            "success": end["metrics"]["success"],
        })
        if source_fingerprint(protocol) != fingerprint:
            raise RuntimeError("EXP103_RUNTIME_SOURCE_CHANGED")
    passed = all(record["route_frontier_reached"] for record in records)
    summary = {
        "protocol_id": "EXP-103",
        "status": "complete",
        "verdict": "route_frontiers_available" if passed else "gate_failed",
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }
    (experiment / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    (experiment / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
