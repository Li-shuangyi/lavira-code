#!/usr/bin/env python3
"""Run the two fresh invariant-repair mechanism probes."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp191 import load_protocol as load_exp191_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp192_invariant_repair_live_probe.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp191_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["treatment_contract"]["pilot_run_ids"] = [
        "exp192-u01-ep655-mechanism",
        "exp192-u02-ep1301-mechanism",
    ]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-192"
    return protocol


def main() -> None:
    protocol = load_protocol()
    base_plan_units = run_exp087.plan_units
    run_exp087.load_protocol = lambda: protocol
    run_exp087.plan_units = lambda value: [
        {**unit, "conditions": ("mechanism",)}
        for unit in base_plan_units(value)
    ]
    run_exp087.main()


if __name__ == "__main__":
    main()
