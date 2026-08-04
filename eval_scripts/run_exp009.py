#!/usr/bin/env python3
"""Execute the frozen EXP-009 plan sequentially with one technical retry."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from exp009_common import ROOT, condition_overrides, load_protocol, run_plan
from verify_exp009_protocol import verify


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces" / "episode_trace.jsonl"
    if not trace.is_file():
        return False
    with trace.open() as source:
        return any(
            json.loads(line).get("event") == "episode_end"
            for line in source
        )


def execute(item: dict, run_id: str, artifacts: Path) -> int:
    protocol = load_protocol()
    command = [
        str(ROOT / "eval_scripts" / "debug_r2r_episode.sh"),
        item["episode_id"],
        *condition_overrides(protocol, item["condition"]),
    ]
    environment = os.environ.copy()
    environment.update(
        {
            "ARTIFACTS_DIR": str(artifacts),
            "LAVIRA_EXP_NAME": run_id,
            "LAVIRA_PROTOCOL_ID": protocol["protocol_id"],
            "LAVIRA_TRIAL_INDEX": str(item["trial_index"]),
            "LAVIRA_SOURCE_RUN_ID": (
                f"condition:{item['condition']}"
            ),
        }
    )
    return subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
    ).returncode


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    report = verify()
    protocol = load_protocol()
    plan = run_plan(protocol)
    if args.dry_run:
        print(json.dumps({"verification": report, "plan": plan}, indent=2))
        return

    for item in plan:
        primary = args.artifacts_dir / "runs" / item["run_id"]
        if has_episode_end(primary):
            print(f"[EXP-009] complete, skip {item['run_id']}", flush=True)
            continue
        run_id = item["run_id"]
        if primary.exists():
            run_id = f"{run_id}-retry1"
            retry = args.artifacts_dir / "runs" / run_id
            if has_episode_end(retry):
                print(f"[EXP-009] retry complete, skip {run_id}", flush=True)
                continue
            if retry.exists():
                raise RuntimeError(
                    f"technical retry already incomplete: {retry}"
                )
        print(
            f"[EXP-009] {item['trial_index']}/30 "
            f"episode={item['episode_id']} "
            f"condition={item['condition']} run={run_id}",
            flush=True,
        )
        exit_code = execute(item, run_id, args.artifacts_dir)
        run_root = args.artifacts_dir / "runs" / run_id
        if exit_code == 0 and has_episode_end(run_root):
            continue
        if run_id.endswith("-retry1"):
            raise RuntimeError(f"technical retry failed: {run_id}")
        retry_id = f"{item['run_id']}-retry1"
        print(f"[EXP-009] technical retry {retry_id}", flush=True)
        retry_exit = execute(item, retry_id, args.artifacts_dir)
        if (
            retry_exit != 0
            or not has_episode_end(args.artifacts_dir / "runs" / retry_id)
        ):
            raise RuntimeError(f"technical retry failed: {retry_id}")


if __name__ == "__main__":
    main()
