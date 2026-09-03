#!/usr/bin/env python3
"""Resume EXP-205 after its API-account operational interruption."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp205 import load_protocol as load_exp205_protocol
from eval_scripts.treatment_contract import evaluate_run


OVERLAY_PATH = ROOT / "experiment_protocols/exp206_exp205_api_recovery.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp205_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp206.py",
        "eval_scripts/run_exp206.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-206"
    return protocol


def verify_frozen_sources() -> dict[str, str]:
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    sources = overlay["immutable_completed_sources"]
    for alias, item in sources.items():
        trace = ROOT / f"artifacts/runs/{item['run_id']}/traces/episode_trace.jsonl"
        if (
            not trace.is_file()
            or hashlib.sha256(trace.read_bytes()).hexdigest() != item["trace_sha256"]
        ):
            raise RuntimeError(f"EXP206_IMMUTABLE_SOURCE_MISMATCH:{alias}")
    failed = ROOT / overlay["operational_failure_source"]["console_path"]
    failure = overlay["operational_failure_source"]
    if (
        not failed.is_file()
        or hashlib.sha256(failed.read_bytes()).hexdigest() != failure["sha256"]
        or "Arrearage" not in failed.read_text(encoding="utf-8", errors="replace")
    ):
        raise RuntimeError("EXP206_API_OPERATIONAL_SOURCE_MISMATCH")
    return {alias: item["run_id"] for alias, item in sources.items()}


def main() -> None:
    protocol = load_protocol()
    inherited = verify_frozen_sources()
    original_run_condition = run_exp087.run_condition

    def run_with_completed_sources(*args, **kwargs):
        unit, condition, artifacts = args[1], args[2], args[3]
        alias = (
            f"exp206-u{unit['unit_index']:02d}-ep{unit['episode_id']}-{condition}"
        )
        source = inherited.get(alias)
        if source:
            source_root = artifacts / "runs" / source
            if not has_episode_end(source_root):
                raise RuntimeError(f"EXP206_INHERITED_RUN_INCOMPLETE:{source}")
            run_exp087.validate_state_isolation(source_root, condition)
            if condition == "mechanism":
                treatment = evaluate_run(protocol, source_root)
                if not treatment["contract_valid"]:
                    raise RuntimeError(f"EXP206_INHERITED_TREATMENT_INVALID:{source}")
            return source
        kwargs["allow_retry"] = False
        return original_run_condition(*args, **kwargs)

    run_exp087.load_protocol = lambda: protocol
    run_exp087.run_condition = run_with_completed_sources
    run_exp087.main()


if __name__ == "__main__":
    main()
