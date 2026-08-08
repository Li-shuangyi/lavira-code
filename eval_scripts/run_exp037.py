#!/usr/bin/env python3
"""Run 30 paired triplets with a normal-derived shared decision prefix."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Optional

from eval_scripts.exp009_common import ROOT, condition_overrides


PROTOCOL_PATH = ROOT / "experiment_protocols/exp037_shared_prefix_30x3.json"
MAX_TECHNICAL_RETRIES = 2


def technical_run_ids(run_id: str) -> tuple[str, ...]:
    return (run_id, *(f"{run_id}-retry{index}" for index in range(1, MAX_TECHNICAL_RETRIES + 1)))


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def has_episode_end(run_root: Path) -> bool:
    trace = run_root / "traces/episode_trace.jsonl"
    if not trace.is_file():
        return False
    with trace.open(encoding="utf-8") as source:
        return any(json.loads(line).get("event") == "episode_end" for line in source)


def completed_run_id(artifacts: Path, run_id: str) -> Optional[str]:
    for candidate in technical_run_ids(run_id):
        if has_episode_end(artifacts / "runs" / candidate):
            return candidate
    return None


def validate_resume_state(items: list[dict], artifacts: Path) -> int:
    """Require completed Runs to be one contiguous plan prefix."""
    first_incomplete = len(items)
    for index, item in enumerate(items):
        if completed_run_id(artifacts, item["run_id"]) is None:
            first_incomplete = index
            break
    for item in items[first_incomplete + 1:]:
        if any(
            (artifacts / "runs" / candidate).exists()
            for candidate in technical_run_ids(item["run_id"])
        ):
            raise RuntimeError(
                "non-contiguous EXP-037 resume state after trial "
                f"{first_incomplete + 1}: {item['run_id']} already exists"
            )
    return first_incomplete + 1


def update_night_checkpoint(*, active_run_id: Optional[str], evidence: str) -> None:
    path_value = os.environ.get("MIS_VLN_NIGHT_CHECKPOINT", "").strip()
    if not path_value:
        return
    path = Path(path_value)
    state = json.loads(path.read_text(encoding="utf-8"))
    state.update({
        "phase": "execute",
        "status": "running",
        "active_run_id": active_run_id,
        "next_action": evidence,
    })
    state["evidence"] = [*state.get("evidence", [])[-19:], evidence]
    from datetime import datetime
    from zoneinfo import ZoneInfo
    state["updated_at"] = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def extract_prefix(source_trace: Path, target: Path, decision_count: int) -> tuple[str, int]:
    selected = []
    decisions = 0
    with source_trace.open(encoding="utf-8") as source:
        for line in source:
            record = json.loads(line)
            if record.get("event") in {"language_action_decision", "vision_action_decision"}:
                if decisions >= decision_count:
                    break
                selected.append(json.dumps(record, ensure_ascii=False))
                decisions += 1
    if decisions == 0:
        raise RuntimeError("source trace has no replayable prefix decisions")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = "\n".join(selected) + "\n"
    target.write_text(payload, encoding="utf-8")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest(), decisions


def resolved_condition_overrides(
    protocol: dict, condition: str, prefix_path: Optional[Path]
) -> list[str]:
    overrides = condition_overrides(protocol, condition)
    if condition == "mechanism":
        overrides += [
            "DIALOGUE_RECOVERY.MAX_EXECUTION_STEPS",
            str(protocol["design"]["recovery_max_execution_steps"]),
        ]
    if prefix_path is not None:
        overrides += [
            "DECISION_REPLAY.ENABLED", "True",
            "DECISION_REPLAY.TRACE_PATH", str(prefix_path),
            "DECISION_REPLAY.MODE", "prefix_until_exhausted",
        ]
    contract = protocol.get("treatment_contract")
    if contract and condition == contract["condition"]:
        required = contract["required_config"]
        resolved = dict(zip(overrides[::2], overrides[1::2]))
        resolved.update({key: str(value) for key, value in required.items()})
        overrides = [value for pair in resolved.items() for value in pair]
    return overrides


def execute(
    *, protocol: dict, episode_id: str, condition: str, run_id: str,
    trial_index: int, artifacts: Path, prefix_path: Optional[Path],
    resolved_overrides: Optional[list[str]] = None,
) -> int:
    overrides = resolved_overrides or resolved_condition_overrides(
        protocol, condition, prefix_path
    )
    command = [
        str(ROOT / "eval_scripts/debug_r2r_episode.sh"), episode_id,
        *overrides,
    ]
    environment = os.environ.copy()
    environment.update({
        "ARTIFACTS_DIR": str(artifacts),
        "LAVIRA_EXP_NAME": run_id,
        "LAVIRA_PROTOCOL_ID": protocol["protocol_id"],
        "LAVIRA_TRIAL_INDEX": str(trial_index),
        "LAVIRA_SOURCE_RUN_ID": (
            str(prefix_path) if prefix_path is not None else "live_normal_source"
        ),
    })
    return subprocess.run(command, cwd=ROOT, env=environment).returncode


def run_once(**kwargs) -> str:
    artifacts = kwargs["artifacts"]
    run_id = kwargs["run_id"]
    protocol_id = kwargs["protocol"]["protocol_id"]
    def fail(reason: str) -> None:
        failure_path = os.environ.get("MIS_VLN_TREATMENT_FAILURE")
        if failure_path:
            target = Path(failure_path)
            temporary = target.with_suffix(".json.tmp")
            temporary.write_text(json.dumps({
                "schema_version": 1,
                "protocol_id": protocol_id,
                "status": "failed",
                "gate_reason": "TECHNICAL_RUN_FAILURE",
                "failure_classes": ["TECHNICAL_RUN_FAILURE"],
                "repairable": True,
                "run_id": kwargs["run_id"],
                "reason": reason,
            }, indent=2) + "\n", encoding="utf-8")
            temporary.replace(target)
        raise RuntimeError(reason)
    planned_runs = kwargs.pop(
        "planned_execution_runs",
        kwargs["protocol"]["resource_envelope"]["runs"],
    )
    candidates = technical_run_ids(run_id)
    completed = completed_run_id(artifacts, run_id)
    if completed is not None:
        return completed
    actual_index = next(
        (index for index, candidate in enumerate(candidates)
         if not (artifacts / "runs" / candidate).exists()),
        None,
    )
    if actual_index is None:
        fail(f"technical retries exhausted: {run_id}")
    actual_id = candidates[actual_index]
    update_night_checkpoint(
        active_run_id=actual_id,
        evidence=(
            f"{protocol_id} trial {kwargs['trial_index']}/{planned_runs} "
            f"executing as {actual_id}"
        ),
    )
    kwargs["run_id"] = actual_id
    code = execute(**kwargs)
    if code == 0 and has_episode_end(artifacts / "runs" / actual_id):
        return actual_id
    if actual_index == len(candidates) - 1:
        fail(f"technical retry failed: {actual_id}")
    kwargs["run_id"] = candidates[actual_index + 1]
    update_night_checkpoint(
        active_run_id=kwargs["run_id"],
        evidence=(
            f"{protocol_id} trial {kwargs['trial_index']}/{planned_runs} retrying as "
            f"{kwargs['run_id']}"
        ),
    )
    code = execute(**kwargs)
    if code != 0 or not has_episode_end(artifacts / "runs" / kwargs["run_id"]):
        fail(f"technical retry failed: {kwargs['run_id']}")
    return kwargs["run_id"]


def plan(protocol: dict) -> list[dict]:
    result = []
    trial = 1
    for replicate in range(1, protocol["design"]["replicates"] + 1):
        for episode_id in protocol["cohort_selection"]["episode_ids"]:
            post_source_order = (
                ("injected", "mechanism")
                if (replicate + int(episode_id)) % 2 == 0
                else ("mechanism", "injected")
            )
            for condition in ("normal", *post_source_order):
                result.append({
                    "trial_index": trial,
                    "replicate": replicate,
                    "episode_id": str(episode_id),
                    "condition": condition,
                    "run_id": (
                        f"exp037-r{replicate}-ep{episode_id}-{condition}"
                    ),
                })
                trial += 1
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--stop-after-trial", type=int)
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return
    next_trial = validate_resume_state(items, args.artifacts_dir)
    print(f"[EXP-037] resume preflight: trial {next_trial}/90", flush=True)
    experiment_root = args.artifacts_dir / "experiments" / "EXP-037"
    prefix_manifest = experiment_root / "prefix_manifest.jsonl"
    for item in items:
        if (
            args.stop_after_trial is not None
            and item["trial_index"] > args.stop_after_trial
        ):
            print(
                f"[EXP-037] registered stop after trial "
                f"{args.stop_after_trial}",
                flush=True,
            )
            return
        prefix_path = experiment_root / "prefixes" / (
            f"r{item['replicate']}-ep{item['episode_id']}.jsonl"
        )
        if item["condition"] == "normal":
            prefix = None
        else:
            if not prefix_path.is_file():
                raise RuntimeError(f"missing normal-derived prefix: {prefix_path}")
            prefix = prefix_path.resolve()
        print(
            f"[EXP-037] {item['trial_index']}/90 r={item['replicate']} "
            f"ep={item['episode_id']} condition={item['condition']}",
            flush=True,
        )
        update_night_checkpoint(
            active_run_id=item["run_id"],
            evidence=f"EXP-037 trial {item['trial_index']}/90 started",
        )
        actual_id = run_once(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition=item["condition"],
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=args.artifacts_dir,
            prefix_path=prefix,
        )
        if item["condition"] == "normal" and not prefix_path.exists():
            digest, actual_decision_count = extract_prefix(
                args.artifacts_dir / "runs" / actual_id / "traces/episode_trace.jsonl",
                prefix_path,
                protocol["design"]["shared_prefix_decisions"],
            )
            prefix_manifest.parent.mkdir(parents=True, exist_ok=True)
            with prefix_manifest.open("a", encoding="utf-8") as output:
                output.write(json.dumps({
                    "replicate": item["replicate"],
                    "episode_id": item["episode_id"],
                    "source_run_id": actual_id,
                    "decision_count": actual_decision_count,
                    "maximum_decision_count": protocol["design"]["shared_prefix_decisions"],
                    "sha256": digest,
                    "path": str(prefix_path),
                }) + "\n")
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", "eval_scripts.aggregate_exp037"],
            cwd=ROOT,
            check=True,
        )
        update_night_checkpoint(
            active_run_id=None,
            evidence=(
                f"EXP-037 trial {item['trial_index']}/90 completed as {actual_id}"
            ),
        )


if __name__ == "__main__":
    main()
