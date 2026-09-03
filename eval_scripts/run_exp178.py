#!/usr/bin/env python3
"""Run the Canonical-closure successor to EXP-177."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087, run_exp177
from eval_scripts.exp009_common import ROOT


OVERLAY_PATH = ROOT / "experiment_protocols/exp178_nbv_budget_closure_probe.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(run_exp177.load_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-178"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp177.load_protocol = lambda: protocol
    run_exp177.prepare_prefix(protocol)
    run_exp087.load_protocol = lambda: protocol
    run_exp087.resolved_condition_overrides = run_exp177.replay_overrides
    run_exp087._execute = run_exp177.execute_replay
    run_exp087.validate_state_isolation = run_exp177.validate_replay_state
    run_exp087.main()


if __name__ == "__main__":
    main()
