#!/usr/bin/env python3
"""Complete EXP-201 after its evaluator-only failure without rerunning unit 1."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp201 import load_protocol as load_exp201_protocol
from eval_scripts.treatment_contract import evaluate_run


OVERLAY_PATH = ROOT / "experiment_protocols/exp202_exp201_evaluator_continuation.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp201_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp202.py",
        "eval_scripts/run_exp202.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-202-composite"
    return protocol


def inherited_run(protocol: dict, artifacts: Path, unit: dict, condition: str) -> str:
    source_id = f"exp201-u01-ep1056-{condition}"
    source_root = artifacts / "runs" / source_id
    if not has_episode_end(source_root):
        raise RuntimeError(f"INHERITED_RUN_INCOMPLETE:{source_id}")
    run_exp087.validate_state_isolation(source_root, condition)
    if condition == "mechanism":
        treatment = evaluate_run(protocol, source_root)
        if not treatment["contract_valid"]:
            raise RuntimeError(f"INHERITED_TREATMENT_INVALID:{source_id}")
    return source_id


def main() -> None:
    protocol = load_protocol()
    original_run_condition = run_exp087.run_condition

    def run_with_inherited_unit(*args, **kwargs):
        unit = args[1]
        condition = args[2]
        artifacts = args[3]
        if unit["unit_index"] == 1:
            return inherited_run(protocol, artifacts, unit, condition)
        kwargs["allow_retry"] = False
        return original_run_condition(*args, **kwargs)

    run_exp087.load_protocol = lambda: protocol
    run_exp087.run_condition = run_with_inherited_unit
    run_exp087.main()


if __name__ == "__main__":
    main()
