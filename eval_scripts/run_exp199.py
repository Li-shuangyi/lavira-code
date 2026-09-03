#!/usr/bin/env python3
"""Run the intervention-boundary-corrected successor to EXP-198."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087, run_exp194
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp194 import execute_replay, prepare_prefix, replay_overrides
from eval_scripts.run_exp195 import load_protocol as load_exp195_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp199_live_terminal_recovery_successor.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp195_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["treatment_contract"]["pilot_run_ids"] = [
        "exp199-u01-ep1301-mechanism"
    ]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-199"
    return protocol


def main() -> None:
    protocol = load_protocol()
    prepare_prefix(protocol)
    run_exp194.load_protocol = lambda: protocol
    run_exp087.load_protocol = lambda: protocol
    run_exp087.resolved_condition_overrides = replay_overrides
    run_exp087._execute = execute_replay
    run_exp087.validate_state_isolation = run_exp194.validate_replay_state
    base_plan_units = run_exp087.plan_units
    run_exp087.plan_units = lambda value: [
        {**unit, "conditions": ("mechanism",)}
        for unit in base_plan_units(value)
    ]
    run_exp087.main()


if __name__ == "__main__":
    main()
