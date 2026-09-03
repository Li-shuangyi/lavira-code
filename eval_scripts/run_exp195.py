#!/usr/bin/env python3
"""Run the padded-crop and replay-evaluator successor to EXP-194."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp194 import (
    execute_replay,
    prepare_prefix,
    replay_overrides,
    validate_replay_state,
)
from eval_scripts.run_exp194 import load_protocol as load_exp194_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp195_padded_crop_replay_successor.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp194_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["treatment_contract"]["pilot_run_ids"] = [
        "exp195-u01-ep1301-mechanism"
    ]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-195"
    return protocol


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
