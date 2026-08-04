#!/usr/bin/env python3
"""Run the repaired mechanism on the nine non-187 EXP-009 episodes."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from eval_scripts.exp009_common import ROOT, condition_overrides, load_protocol


PROTOCOL_ID = "EXP-022"
EPISODE_IDS = ("181", "232", "454", "643", "670", "705", "748", "765", "1148")


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces" / "episode_trace.jsonl"
    if not trace.is_file():
        return False
    with trace.open(encoding="utf-8") as source:
        return any(json.loads(line).get("event") == "episode_end" for line in source)


def execute(episode_id: str, run_id: str) -> int:
    exp009 = load_protocol()
    environment = os.environ.copy()
    environment.update(
        {
            "LAVIRA_EXP_NAME": run_id,
            "LAVIRA_PROTOCOL_ID": PROTOCOL_ID,
            "LAVIRA_TRIAL_INDEX": episode_id,
            "LAVIRA_SOURCE_RUN_ID": f"exp009-ep{episode_id}-injected",
        }
    )
    return subprocess.run(
        [
            str(ROOT / "eval_scripts" / "debug_r2r_episode.sh"),
            episode_id,
            *condition_overrides(exp009, "mechanism"),
        ],
        cwd=ROOT,
        env=environment,
    ).returncode


def main() -> None:
    for episode_id in EPISODE_IDS:
        base_id = f"exp022-ep{episode_id}-repaired-mechanism"
        primary = ROOT / "artifacts" / "runs" / base_id
        if has_episode_end(primary):
            print(f"[EXP-022] complete, skip {base_id}", flush=True)
            continue
        run_id = base_id
        if primary.exists():
            run_id = f"{base_id}-retry1"
            retry = ROOT / "artifacts" / "runs" / run_id
            if has_episode_end(retry):
                print(f"[EXP-022] retry complete, skip {run_id}", flush=True)
                continue
            if retry.exists():
                raise RuntimeError(f"technical retry already incomplete: {retry}")
        print(f"[EXP-022] episode={episode_id} run={run_id}", flush=True)
        exit_code = execute(episode_id, run_id)
        run_root = ROOT / "artifacts" / "runs" / run_id
        if exit_code == 0 and has_episode_end(run_root):
            continue
        if run_id.endswith("-retry1"):
            raise RuntimeError(f"technical retry failed: {run_id}")
        retry_id = f"{base_id}-retry1"
        print(f"[EXP-022] technical retry {retry_id}", flush=True)
        if execute(episode_id, retry_id) != 0 or not has_episode_end(
            ROOT / "artifacts" / "runs" / retry_id
        ):
            raise RuntimeError(f"technical retry failed: {retry_id}")


if __name__ == "__main__":
    main()
