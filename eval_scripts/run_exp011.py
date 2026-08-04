#!/usr/bin/env python3
"""Run the precommitted EXP-011 lifecycle-repair development episodes."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from exp009_common import ROOT, condition_overrides
from verify_exp011_protocol import load_protocol, verify


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces" / "episode_trace.jsonl"
    if not trace.is_file():
        return False
    return any(
        json.loads(line).get("event") == "episode_end"
        for line in trace.open()
    )


def execute(episode_id: str, run_id: str, artifacts: Path) -> int:
    exp009 = json.loads(
        (
            ROOT / "experiment_protocols"
            / "exp009_incorrect_landmark_10ep.json"
        ).read_text()
    )
    command = [
        str(ROOT / "eval_scripts" / "debug_r2r_episode.sh"),
        episode_id,
        *condition_overrides(exp009, "mechanism"),
    ]
    environment = os.environ.copy()
    environment.update(
        {
            "ARTIFACTS_DIR": str(artifacts),
            "LAVIRA_EXP_NAME": run_id,
            "LAVIRA_PROTOCOL_ID": "EXP-011",
            "LAVIRA_TRIAL_INDEX": episode_id,
            "LAVIRA_SOURCE_RUN_ID": "development:mechanism",
        }
    )
    return subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        check=False,
    ).returncode


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    verification = verify()
    protocol = load_protocol()
    plan = [
        {
            "episode_id": episode_id,
            "run_id": f"exp011-ep{episode_id}-mechanism",
        }
        for episode_id in protocol["episodes"]
    ]
    if args.dry_run:
        print(json.dumps({"verification": verification, "plan": plan}, indent=2))
        return 0
    artifacts = ROOT / "artifacts"
    for index, item in enumerate(plan, start=1):
        run_id = item["run_id"]
        run_root = artifacts / "runs" / run_id
        if has_episode_end(run_root):
            print(f"[EXP-011] skip complete {run_id}", flush=True)
            continue
        if run_root.exists():
            print(
                f"[EXP-011] preserve incomplete {run_id}",
                flush=True,
            )
        else:
            print(
                f"[EXP-011] {index}/3 episode={item['episode_id']} "
                f"run={run_id}",
                flush=True,
            )
            execute(item["episode_id"], run_id, artifacts)
            if has_episode_end(run_root):
                continue
        retry_id = f"{run_id}-retry1"
        retry_root = artifacts / "runs" / retry_id
        if retry_root.exists() and not has_episode_end(retry_root):
            print(
                f"[EXP-011] preserve incomplete {retry_id}; "
                "retry budget exhausted",
                flush=True,
            )
            return 1
        print(f"[EXP-011] technical retry {retry_id}", flush=True)
        execute(item["episode_id"], retry_id, artifacts)
        if not has_episode_end(retry_root):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
