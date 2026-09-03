#!/usr/bin/env python3
"""Run the bounded three-condition system smoke after EXP-169."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp166 import load_protocol as load_exp166_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp170_full_system_smoke_3x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp166_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    selected = tuple(overlay["cohort_selection"]["episode_ids"])
    blueprints = {
        item["episode_id"]: item
        for item in protocol["population_injection_blueprints"]
    }
    protocol["cohort_selection"] = copy.deepcopy(
        overlay["cohort_selection"]
    )
    protocol["population_injection_blueprints"] = [
        blueprints[episode_id] for episode_id in selected
    ]
    protocol["design"].update({
        "episodes": 3,
        "paired_units": 3,
        "planned_runs": 9,
        "worker_count": 2,
        "smoke_units": 3,
    })
    protocol["evaluation_contract"]["expected_units"] = 3
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-170"
        condition["expected_runs"] = 3
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
