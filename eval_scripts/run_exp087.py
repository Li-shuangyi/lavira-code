#!/usr/bin/env python3
"""Run an EXP-087-style two-worker independent-start population evaluation."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
from threading import Lock

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import (
    has_episode_end,
    resolved_condition_overrides,
)
from eval_scripts.run_exp072 import source_fingerprint
from eval_scripts.treatment_contract import (
    validate_resolved_config,
    write_run_evaluation,
)


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp087_unseen_multiworker_30x3.json",
))
TERMINAL_FAILURE_MARKERS = (
    "CUDA out of memory",
    "insufficient_quota",
    "invalid_api_key",
    "overdue-payment",
    "status_code=401",
    "status_code=403",
    "status_code=429",
)
_state_lock = Lock()
_active_runs: set[str] = set()


def treatment_nondelivery_fails(protocol: dict, treatment: dict) -> bool:
    return (
        treatment["delivery_required"]
        and not treatment["treatment_delivered"]
        and protocol.get("treatment_nondelivery_policy", "fail_fast")
        == "fail_fast"
    )


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan_units(protocol: dict) -> list[dict]:
    orders = (
        ("normal", "injected", "mechanism"),
        ("injected", "mechanism", "normal"),
        ("mechanism", "normal", "injected"),
    )
    units = []
    for index, episode_id in enumerate(protocol["cohort_selection"]["episode_ids"], 1):
        units.append({
            "unit_index": index,
            "replicate": 1,
            "episode_id": str(episode_id),
            "conditions": orders[(index - 1) % len(orders)],
        })
    return units


def run_id(unit: dict, condition: str) -> str:
    protocol_id = load_protocol()["protocol_id"].lower().replace("-", "")
    return (
        f"{protocol_id}-u{unit['unit_index']:02d}-ep{unit['episode_id']}-{condition}"
    )


def trial_index(unit: dict, condition: str) -> int:
    return (unit["unit_index"] - 1) * 3 + unit["conditions"].index(condition) + 1


def _checkpoint(run: str, action: str) -> None:
    path_value = os.environ.get("MIS_VLN_NIGHT_CHECKPOINT", "").strip()
    if not path_value:
        return
    with _state_lock:
        if action == "start":
            _active_runs.add(run)
        else:
            _active_runs.discard(run)
        path = Path(path_value)
        state = json.loads(path.read_text(encoding="utf-8"))
        state.update({
            "phase": "execute",
            "status": "running",
            "active_run_id": ",".join(sorted(_active_runs)) or None,
            "next_action": f"{load_protocol()['protocol_id']} {action}: {run}",
        })
        state["evidence"] = [
            *state.get("evidence", [])[-19:],
            f"{load_protocol()['protocol_id']} {action}: {run}",
        ]
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)


def _terminal_failure(run_root: Path) -> bool:
    console = run_root / "logs/console.log"
    if not console.is_file():
        return False
    text = console.read_text(encoding="utf-8", errors="replace")
    return any(marker in text for marker in TERMINAL_FAILURE_MARKERS)


def _completed_candidate(artifacts: Path, canonical_id: str) -> str | None:
    for candidate in (canonical_id, f"{canonical_id}-retry1"):
        if has_episode_end(artifacts / "runs" / candidate):
            return candidate
    return None


def _execute(
    *, protocol: dict, unit: dict, condition: str, candidate: str,
    artifacts: Path, overrides: list[str],
) -> int:
    command = [
        str(ROOT / "eval_scripts/debug_r2r_episode.sh"),
        unit["episode_id"],
        *overrides,
    ]
    environment = {
        **os.environ,
        "ARTIFACTS_DIR": str(artifacts),
        "LAVIRA_EXP_NAME": candidate,
        "LAVIRA_PROTOCOL_ID": protocol["protocol_id"],
        "LAVIRA_TRIAL_INDEX": str(trial_index(unit, condition)),
        "LAVIRA_SOURCE_RUN_ID": "independent_live_start",
    }
    return subprocess.run(command, cwd=ROOT, env=environment).returncode


def validate_state_isolation(run_root: Path, condition: str) -> dict:
    manifest = json.loads((run_root / "manifest.json").read_text(encoding="utf-8"))
    overrides = dict(zip(
        manifest["run"]["config_overrides"][::2],
        manifest["run"]["config_overrides"][1::2],
    ))
    events = [
        json.loads(line)
        for line in (run_root / "traces/episode_trace.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    start = next(event for event in events if event.get("event") == "episode_start")
    injection = start["instruction_injection"]
    expected_applied = condition != "normal"
    checks = {
        "replay_config_disabled": overrides.get("DECISION_REPLAY.ENABLED") == "False",
        "replay_runtime_disabled": start.get("decision_replay") == {"enabled": False},
        "independent_source_identity": manifest["run"].get("source_run_id") == "independent_live_start",
        "injection_applied_as_registered": injection.get("applied") is expected_applied,
        "effective_instruction_is_isolated": (
            injection.get("effective_instruction") == injection.get("original_instruction")
            if condition == "normal"
            else injection.get("effective_instruction")
            == (injection.get("injection") or {}).get("modified_instruction")
        ),
    }
    result = {"schema_version": 1, "condition": condition, "checks": checks, "valid": all(checks.values())}
    (run_root / "state_isolation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    if not result["valid"]:
        raise RuntimeError(f"STATE_ISOLATION_FAILED:{run_root.name}")
    return result


def run_condition(
    protocol: dict,
    unit: dict,
    condition: str,
    artifacts: Path,
    *,
    allow_retry: bool = True,
) -> str:
    canonical_id = run_id(unit, condition)
    completed = _completed_candidate(artifacts, canonical_id)
    if completed:
        run_root = artifacts / "runs" / completed
        validate_state_isolation(run_root, condition)
        if condition == "mechanism":
            treatment = write_run_evaluation(protocol, run_root)
            if not treatment["contract_valid"]:
                raise RuntimeError(f"TREATMENT_INVALID:{completed}")
            if treatment_nondelivery_fails(protocol, treatment):
                raise RuntimeError(f"PILOT_DELIVERY_FAILED:{completed}")
        return completed
    overrides = resolved_condition_overrides(protocol, condition, None)
    if condition == protocol["treatment_contract"]["condition"]:
        validate_resolved_config(protocol["treatment_contract"], overrides)
    candidates = (
        (canonical_id, f"{canonical_id}-retry1")
        if allow_retry
        else (canonical_id,)
    )
    for candidate in candidates:
        run_root = artifacts / "runs" / candidate
        if run_root.exists():
            if _terminal_failure(run_root):
                raise RuntimeError(f"TERMINAL_FAILURE:{candidate}")
            continue
        _checkpoint(candidate, "start")
        try:
            code = _execute(
                protocol=protocol, unit=unit, condition=condition,
                candidate=candidate, artifacts=artifacts, overrides=overrides,
            )
        finally:
            _checkpoint(candidate, "finish")
        if code == 0 and has_episode_end(run_root):
            validate_state_isolation(run_root, condition)
            if condition == "mechanism":
                treatment = write_run_evaluation(protocol, run_root)
                if not treatment["contract_valid"]:
                    raise RuntimeError(f"TREATMENT_INVALID:{candidate}")
                if treatment_nondelivery_fails(protocol, treatment):
                    raise RuntimeError(f"PILOT_DELIVERY_FAILED:{candidate}")
            return candidate
        if _terminal_failure(run_root):
            raise RuntimeError(f"TERMINAL_FAILURE:{candidate}")
    raise RuntimeError(f"TECHNICAL_RETRIES_EXHAUSTED:{canonical_id}")


def run_unit(protocol: dict, unit: dict, artifacts: Path) -> None:
    for condition in unit["conditions"]:
        run_condition(protocol, unit, condition, artifacts)


def _run_batch(protocol: dict, units: list[dict], artifacts: Path) -> None:
    with ThreadPoolExecutor(max_workers=len(units)) as pool:
        futures = [pool.submit(run_unit, protocol, unit, artifacts) for unit in units]
        for future in futures:
            future.result()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--stop-after-units", type=int)
    parser.add_argument("--only-unit", type=int)
    parser.add_argument("--only-condition", choices=("normal", "injected", "mechanism"))
    args = parser.parse_args()
    protocol = load_protocol()
    units = plan_units(protocol)
    fingerprint = source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps(units, indent=2))
        return
    if os.environ.get("CUDA_VISIBLE_DEVICES") != protocol["execution"]["required_environment"]["CUDA_VISIBLE_DEVICES"]:
        raise RuntimeError("GPU_BINDING_MISMATCH")
    experiment_root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    experiment_root.mkdir(parents=True, exist_ok=True)
    frozen = experiment_root / "protocol.json"
    if frozen.exists() and json.loads(frozen.read_text()) != protocol:
        raise RuntimeError("PROTOCOL_CHANGED_AFTER_START")
    frozen.write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
    (experiment_root / "source_manifest.json").write_text(json.dumps({
        "sha256": fingerprint,
        "files": protocol["code_snapshot"]["files"],
        "units": units,
    }, indent=2) + "\n", encoding="utf-8")
    limit = args.stop_after_units or len(units)
    selected = units[:limit]
    if args.only_unit is not None:
        selected = [unit for unit in units if unit["unit_index"] == args.only_unit]
        if not selected:
            raise RuntimeError(f"UNKNOWN_UNIT:{args.only_unit}")
    if args.only_condition is not None:
        selected = [
            {**unit, "conditions": (args.only_condition,)}
            for unit in selected
        ]
    worker_count = protocol["design"]["worker_count"]
    for offset in range(0, len(selected), worker_count):
        _run_batch(protocol, selected[offset:offset + worker_count], args.artifacts_dir)
        subprocess.run(
            [
                str(ROOT / ".venv/bin/python"), "-m",
                protocol.get("aggregate_module", "eval_scripts.aggregate_exp087"),
            ],
            cwd=ROOT,
            env={**os.environ, "ARTIFACTS_DIR": str(args.artifacts_dir)},
            check=True,
        )


if __name__ == "__main__":
    main()
