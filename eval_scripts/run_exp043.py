#!/usr/bin/env python3
"""Run and aggregate the registered five-episode pre/post normal comparison."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_PATH = ROOT / "experiment_protocols/exp043_pre_post_normal_5ep.json"
EXPERIMENT_ROOT = ROOT / "artifacts/experiments/EXP-043"
PRE_WORKTREE = Path("/tmp/mis-vln-exp043-pre-911aaeb")
RUNTIME_SOURCES = (
    "run_mp.py",
    "vlnce_baselines/config/default.py",
    "vlnce_baselines/lavira_main.py",
    "vlnce_baselines/utils/api.py",
    "vlnce_baselines/utils/prompts.py",
)


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan(protocol: dict) -> list[dict]:
    items = []
    for episode_id in protocol["cohort_selection"]["episode_ids"]:
        for version in ("pre", "post"):
            items.append({
                "trial_index": len(items) + 1,
                "episode_id": episode_id,
                "version": version,
                "condition": f"{version}_refactor_normal",
                "run_id": f"exp043-repair1-{version}-ep{episode_id}-normal",
            })
    return items


def source_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in RUNTIME_SOURCES:
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def prepare_pre_worktree(protocol: dict) -> None:
    commit = protocol["versions"]["pre_refactor"]["git_commit"]
    if not PRE_WORKTREE.exists():
        subprocess.run(
            ["git", "worktree", "add", "--detach", str(PRE_WORKTREE), commit],
            cwd=ROOT,
            check=True,
        )
    actual = subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], cwd=PRE_WORKTREE, text=True
    ).strip()
    if actual != commit:
        raise RuntimeError(f"pre-refactor worktree mismatch: {actual} != {commit}")
    for name in (".venv", ".env.r2r", "data", "third_party"):
        target = PRE_WORKTREE / name
        source = ROOT / name
        if target.exists() or target.is_symlink():
            continue
        target.symlink_to(source, target_is_directory=source.is_dir())


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces/episode_trace.jsonl"
    if not trace.is_file():
        return False
    return any(
        json.loads(line).get("event") == "episode_end"
        for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def completed_run_id(run_id: str) -> str | None:
    for candidate in (run_id, f"{run_id}-retry1"):
        if has_episode_end(ROOT / "artifacts/runs" / candidate):
            return candidate
    return None


def run_item(protocol: dict, item: dict) -> str:
    completed = completed_run_id(item["run_id"])
    if completed:
        return completed
    run_root = PRE_WORKTREE if item["version"] == "pre" else ROOT
    overrides = [
        "TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS", "500",
        "SAVE_RGB", "False", "LIVE_VIEW", "False",
        *[
            value
            for pair in protocol["normal_contract"].items()
            if item["version"] == "post" or pair[0] != "EVIDENCE_GATE.MODE"
            for value in pair
        ],
    ]
    for attempt in (0, 1):
        run_id = item["run_id"] if attempt == 0 else f"{item['run_id']}-retry1"
        target = ROOT / "artifacts/runs" / run_id
        if target.exists():
            continue
        environment = os.environ.copy()
        environment.update({
            "ARTIFACTS_DIR": str(ROOT / "artifacts"),
            "LAVIRA_EXP_NAME": run_id,
            "LAVIRA_PROTOCOL_ID": protocol["protocol_id"],
            "LAVIRA_TRIAL_INDEX": str(item["trial_index"]),
            "LAVIRA_SOURCE_RUN_ID": (
                protocol["versions"]["pre_refactor"]["git_commit"]
                if item["version"] == "pre"
                else f"post-source-{source_fingerprint(ROOT)}"
            ),
        })
        command = [
            str(run_root / "eval_scripts/debug_r2r_episode.sh"),
            item["episode_id"],
            *overrides,
        ]
        code = subprocess.run(command, cwd=run_root, env=environment).returncode
        completed = completed_run_id(item["run_id"])
        if completed:
            return completed
        if code == 0 and has_episode_end(target):
            return run_id
    raise RuntimeError(f"technical retry failed: {item['run_id']}")


def episode_metrics(run_id: str) -> dict:
    trace = ROOT / "artifacts/runs" / run_id / "traces/episode_trace.jsonl"
    records = [
        json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ends = [record for record in records if record.get("event") == "episode_end"]
    if len(ends) != 1:
        raise RuntimeError(f"expected one episode_end in {run_id}")
    return ends[0]["metrics"]


def aggregate(protocol: dict, items: list[dict]) -> dict:
    records = []
    for item in items:
        run_id = completed_run_id(item["run_id"])
        if run_id is None:
            raise RuntimeError(f"incomplete Run: {item['run_id']}")
        records.append({**item, "actual_run_id": run_id, "metrics": episode_metrics(run_id)})
    conditions = {}
    for condition in ("pre_refactor_normal", "post_refactor_normal"):
        selected = [record for record in records if record["condition"] == condition]
        conditions[condition] = {
            "n": len(selected),
            "successes": sum(float(record["metrics"]["success"]) for record in selected),
            "success_rate": sum(float(record["metrics"]["success"]) for record in selected) / len(selected),
            **{
                f"mean_{metric}": sum(float(record["metrics"][metric]) for record in selected) / len(selected)
                for metric in ("spl", "ndtw", "distance_to_goal", "steps_taken")
            },
        }
    paired = {
        episode_id: {
            record["condition"]: record["metrics"]
            for record in records if record["episode_id"] == episode_id
        }
        for episode_id in protocol["cohort_selection"]["episode_ids"]
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete_descriptive",
        "planned_runs": 10,
        "completed_runs": len(records),
        "episode_sequence": protocol["cohort_selection"]["episode_ids"],
        "condition_summary": conditions,
        "paired_episode_results": paired,
        "records": records,
        "claim_boundary": protocol["maximum_claim"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return
    prepare_pre_worktree(protocol)
    fingerprint = source_fingerprint(ROOT)
    EXPERIMENT_ROOT.mkdir(parents=True, exist_ok=True)
    (EXPERIMENT_ROOT / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    for item in items:
        if item["version"] == "post" and source_fingerprint(ROOT) != fingerprint:
            raise RuntimeError("post-refactor runtime source changed during EXP-043")
        run_item(protocol, item)
    summary = aggregate(protocol, items)
    (EXPERIMENT_ROOT / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary["condition_summary"], indent=2))


if __name__ == "__main__":
    main()
