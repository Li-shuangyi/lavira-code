#!/usr/bin/env python3
"""Continue EXP-204 after correcting only its evaluator composition."""

from __future__ import annotations

import copy
import hashlib
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import operational_retry_eligible
from eval_scripts.run_exp204 import load_protocol as load_exp204_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp205_exp204_evaluator_continuation.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp204_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp205.py",
        "eval_scripts/run_exp205.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-205"
    return protocol


def verify_reused_sources() -> None:
    frozen = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))[
        "immutable_exp204_unit1"
    ]
    paths = {
        "summary": ROOT / "artifacts/experiments/EXP-204/summary.json",
        **{
            condition: ROOT / (
                f"artifacts/runs/exp204-u01-ep371-{condition}/"
                "traces/episode_trace.jsonl"
            )
            for condition in ("normal", "injected", "mechanism")
        },
    }
    expected = {"summary": frozen["summary_sha256"], **frozen["trace_sha256"]}
    if any(
        not path.is_file()
        or hashlib.sha256(path.read_bytes()).hexdigest() != expected[name]
        for name, path in paths.items()
    ):
        raise RuntimeError("EXP205_IMMUTABLE_EXP204_SOURCE_MISMATCH")


def main() -> None:
    verify_reused_sources()
    protocol = load_protocol()
    original_plan_units = run_exp087.plan_units
    original_run_condition = run_exp087.run_condition
    retry_used = any((ROOT / "artifacts/runs").glob("exp205-*-retry1"))

    def run_with_one_operational_retry(*args, **kwargs):
        nonlocal retry_used
        kwargs["allow_retry"] = not retry_used
        completed = original_run_condition(*args, **kwargs)
        retry_used = retry_used or completed.endswith("-retry1")
        return completed

    run_exp087.load_protocol = lambda: protocol
    run_exp087.plan_units = lambda value: original_plan_units(value)[1:]
    run_exp087.run_condition = run_with_one_operational_retry
    run_exp087._terminal_failure = lambda run_root: not operational_retry_eligible(
        protocol, run_root
    )
    run_exp087.main()


if __name__ == "__main__":
    main()
