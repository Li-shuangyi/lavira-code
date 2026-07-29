#!/usr/bin/env python3
"""Run repeated episode-312 treatments with one fixed replay prefix."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import time


REPO_ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = (
    REPO_ROOT
    / "experiment_protocols"
    / "exp006_repeated_dialogue_treatment.json"
)


def build_command(source_trace: Path) -> list[str]:
    return [
        str(REPO_ROOT / "eval_scripts" / "debug_r2r_episode.sh"),
        "312",
        "INJECTION.ENABLED",
        "True",
        "INJECTION.CONFIG_PATH",
        "injection_configs/episode_312_incorrect_landmark.json",
        "LANDMARK_NOT_OBSERVED.ENABLED",
        "True",
        "LANDMARK_MISMATCH_RECOVERY.ENABLED",
        "True",
        "DIALOGUE_RECOVERY.ENABLED",
        "True",
        "DIALOGUE_RECOVERY.PROVIDER",
        "scripted",
        "DIALOGUE_RECOVERY.MAX_QUESTIONS",
        "4",
        "DECISION_REPLAY.ENABLED",
        "True",
        "DECISION_REPLAY.TRACE_PATH",
        str(source_trace),
        "DECISION_REPLAY.MODE",
        "prefix_until_recovery",
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", required=True)
    parser.add_argument("--trials", type=int)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    trials = args.trials or int(protocol["sample_size"])
    if trials < 1:
        raise ValueError("--trials must be positive")
    if args.start_index < 1:
        raise ValueError("--start-index must be positive")
    source_trace = (
        args.artifacts_dir
        / "runs"
        / args.source_run
        / "traces"
        / "episode_trace.jsonl"
    )
    if not source_trace.is_file() and not args.dry_run:
        raise FileNotFoundError(f"canonical trace not found: {source_trace}")

    command = build_command(source_trace)
    end_index = args.start_index + trials
    for trial_index in range(args.start_index, end_index):
        timestamp = time.strftime("%m%d-%H%M%S")
        experiment_id = f"exp006-t{trial_index:02d}-{timestamp}"
        environment = os.environ.copy()
        environment.update(
            {
                "ARTIFACTS_DIR": str(args.artifacts_dir),
                "LAVIRA_EXP_NAME": experiment_id,
                "LAVIRA_PROTOCOL_ID": protocol["protocol_id"],
                "LAVIRA_TRIAL_INDEX": str(trial_index),
                "LAVIRA_SOURCE_RUN_ID": args.source_run,
            }
        )
        print(
            f"[EXP-006] trial {trial_index}/{end_index - 1}: "
            f"{experiment_id}"
        )
        if args.dry_run:
            print(" ".join(command))
            continue
        result = subprocess.run(command, cwd=REPO_ROOT, env=environment)
        if result.returncode:
            print(
                f"[EXP-006] trial {trial_index} failed with "
                f"exit code {result.returncode}"
            )


if __name__ == "__main__":
    main()
