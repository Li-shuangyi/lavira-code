#!/usr/bin/env python3
"""Replay ep1301 to the atomic-vision entrance, then test the live mechanism."""

from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import extract_prefix, resolved_condition_overrides
from eval_scripts.run_exp193 import load_protocol as load_exp193_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp194_replayed_nbv_invariant_probe.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp193_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["treatment_contract"]["pilot_run_ids"] = [
        "exp194-u01-ep1301-mechanism"
    ]
    protocol["treatment_contract"]["required_config"][
        "DECISION_REPLAY.ENABLED"
    ] = "True"
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-194"
    return protocol


def prepare_prefix(protocol: dict) -> Path:
    contract = protocol["replay_contract"]
    source = ROOT / contract["source_trace"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != contract["source_sha256"]:
        raise RuntimeError("EXP194_SOURCE_TRACE_MISMATCH")
    target = ROOT / contract["prefix_path"]
    digest, count = extract_prefix(source, target, contract["decision_count"])
    if digest != contract["prefix_sha256"] or count != contract["decision_count"]:
        raise RuntimeError("EXP194_PREFIX_MISMATCH")
    return target.resolve()


def replay_overrides(protocol: dict, condition: str, _prefix: Path | None) -> list[str]:
    if condition != "mechanism":
        raise RuntimeError("EXP194_MECHANISM_ONLY")
    return resolved_condition_overrides(protocol, condition, prepare_prefix(protocol))


def execute_replay(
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
        "LAVIRA_TRIAL_INDEX": "1",
        "LAVIRA_SOURCE_RUN_ID": protocol["replay_contract"]["source_run_id"],
    }
    return subprocess.run(command, cwd=ROOT, env=environment).returncode


def validate_replay_state(run_root: Path, condition: str) -> dict:
    protocol = load_protocol()
    contract = protocol["replay_contract"]
    manifest = json.loads((run_root / "manifest.json").read_text(encoding="utf-8"))
    overrides = dict(zip(
        manifest["run"]["config_overrides"][::2],
        manifest["run"]["config_overrides"][1::2],
    ))
    events = [
        json.loads(line)
        for line in (run_root / "traces/episode_trace.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]
    start = next(event for event in events if event.get("event") == "episode_start")
    replay = start.get("decision_replay") or {}
    injection = start["instruction_injection"]
    prefix_path = Path(overrides.get("DECISION_REPLAY.TRACE_PATH", ""))
    checks = {
        "replay_config_enabled": overrides.get("DECISION_REPLAY.ENABLED") == "True",
        "replay_mode_exact": overrides.get("DECISION_REPLAY.MODE") == "prefix_until_exhausted",
        "replay_runtime_enabled": replay.get("enabled") is True,
        "replay_decision_count_exact": replay.get("decision_count") == contract["decision_count"],
        "prefix_digest_exact": (
            prefix_path.is_file()
            and hashlib.sha256(prefix_path.read_bytes()).hexdigest()
            == contract["prefix_sha256"]
        ),
        "source_identity_exact": (
            manifest["run"].get("source_run_id") == contract["source_run_id"]
        ),
        "injection_applied": injection.get("applied") is True,
        "effective_instruction_exact": (
            injection.get("effective_instruction")
            == (injection.get("injection") or {}).get("modified_instruction")
        ),
    }
    result = {
        "schema_version": 1,
        "condition": condition,
        "checks": checks,
        "valid": all(checks.values()),
    }
    (run_root / "state_isolation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    if not result["valid"]:
        raise RuntimeError(f"STATE_ISOLATION_FAILED:{run_root.name}")
    return result


def main() -> None:
    protocol = load_protocol()
    prepare_prefix(protocol)
    run_exp087.load_protocol = lambda: protocol
    run_exp087.resolved_condition_overrides = replay_overrides
    run_exp087._execute = execute_replay
    run_exp087.validate_state_isolation = validate_replay_state
    base_plan_units = run_exp087.plan_units
    run_exp087.plan_units = lambda value: [
        {**unit, "conditions": ("mechanism",)}
        for unit in base_plan_units(value)
    ]
    run_exp087.main()


if __name__ == "__main__":
    main()
