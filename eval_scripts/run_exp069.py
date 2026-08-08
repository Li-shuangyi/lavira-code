#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import (
    completed_run_id,
    extract_prefix,
    resolved_condition_overrides,
    run_once,
    validate_resume_state,
)


PROTOCOL_PATH = ROOT / "experiment_protocols/exp069_canonical_task_state_5x3.json"
SOURCE_FILES = (
    "vlnce_baselines/lavira_main.py",
    "vlnce_baselines/control/task_state.py",
)


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def source_fingerprint() -> str:
    digest = hashlib.sha256()
    for relative in SOURCE_FILES:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def plan(protocol: dict) -> list[dict]:
    items = []
    for episode_id in protocol["cohort_selection"]["episode_ids"]:
        order = ("injected", "mechanism") if int(episode_id) % 2 == 0 else ("mechanism", "injected")
        for condition in ("normal", *order):
            items.append({
                "trial_index": len(items) + 1,
                "replicate": 1,
                "episode_id": episode_id,
                "condition": condition,
                "run_id": f"exp069-r1-ep{episode_id}-{condition}",
            })
    return items


def trace_events(artifacts: Path, run_id: str) -> list[dict]:
    path = artifacts / "runs" / run_id / "traces/episode_trace.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_mechanism_lifecycle(artifacts: Path, run_id: str) -> None:
    events = trace_events(artifacts, run_id)
    names = {event.get("event") for event in events}
    required = {
        "landmark_mismatch_opportunity",
        "landmark_mismatch_recovery_activated",
        "dialogue_help_requested",
        "dialogue_facts_updated",
        "confirmed_instruction_patch_applied",
        "stale_route_state_invalidated",
    }
    missing = sorted(required - names)
    patches = [event for event in events if event.get("event") == "confirmed_instruction_patch_applied"]
    if missing or not patches or any(
        event.get("objective_id") == event.get("previous_objective_id")
        or int(event.get("route_version", 0)) < 1
        for event in patches
    ):
        raise RuntimeError(f"canonical task-state lifecycle failed for {run_id}: missing={missing}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return
    fingerprint = source_fingerprint()
    experiment_root = args.artifacts_dir / "experiments" / "EXP-069"
    experiment_root.mkdir(parents=True, exist_ok=True)
    (experiment_root / "source_manifest.json").write_text(
        json.dumps({"sha256": fingerprint, "files": SOURCE_FILES}, indent=2) + "\n",
        encoding="utf-8",
    )
    validate_resume_state(items, args.artifacts_dir)
    first_mechanism_checked = False
    for item in items:
        if source_fingerprint() != fingerprint:
            raise RuntimeError("EXP-069 runtime source changed during execution")
        prefix_path = experiment_root / "prefixes" / f"ep{item['episode_id']}.jsonl"
        prefix = None if item["condition"] == "normal" else prefix_path.resolve()
        if prefix is not None and not prefix_path.is_file():
            raise RuntimeError(f"missing normal-derived prefix: {prefix_path}")
        actual_id = run_once(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition=item["condition"],
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=args.artifacts_dir,
            prefix_path=prefix,
            planned_execution_runs=15,
            resolved_overrides=resolved_condition_overrides(protocol, item["condition"], prefix),
        )
        if item["condition"] == "normal" and not prefix_path.exists():
            extract_prefix(
                args.artifacts_dir / "runs" / actual_id / "traces/episode_trace.jsonl",
                prefix_path,
                protocol["design"]["shared_prefix_decisions"],
            )
        if item["condition"] == "mechanism":
            validate_mechanism_lifecycle(args.artifacts_dir, actual_id)
            first_mechanism_checked = True
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", "eval_scripts.aggregate_exp069"],
            cwd=ROOT,
            check=True,
        )
    if not first_mechanism_checked:
        raise RuntimeError("EXP-069 completed without a mechanism lifecycle check")


if __name__ == "__main__":
    main()
