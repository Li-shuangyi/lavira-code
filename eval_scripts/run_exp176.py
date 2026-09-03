#!/usr/bin/env python3
"""Run the focused shared-budget local-NBV counterexample probe."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp175 import load_protocol as load_exp175_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp176_nbv_total_budget_probe.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp175_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    protocol["cohort_selection"]["episode_ids"] = ["1056"]
    protocol["design"]["worker_count"] = 1
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-176"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
