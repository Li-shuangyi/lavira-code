#!/usr/bin/env python3
"""Run the evidence-grounded atomic-belief transition validation."""

from __future__ import annotations

import json

from eval_scripts.exp009_common import ROOT
from eval_scripts import run_exp087
from eval_scripts.run_exp166 import load_protocol as load_exp166_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp168_grounded_atomic_belief_level1.json"


def load_protocol() -> dict:
    protocol = load_exp166_protocol()
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    selected = ("1061", "1307", "140", "432", "1301")
    blueprints = {
        item["episode_id"]: item
        for item in protocol["population_injection_blueprints"]
    }
    protocol["cohort_selection"] = {
        "episode_ids": list(selected),
        "selection_rule": overlay["selection_rule"],
    }
    protocol["population_injection_blueprints"] = [
        blueprints[episode_id] for episode_id in selected
    ]
    protocol["design"].update({
        "episodes": 5,
        "paired_units": 5,
        "conditions_per_unit": 1,
        "planned_runs": 5,
        "worker_count": 2,
        "smoke_units": 0,
    })
    protocol.pop("evaluation_contract", None)
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
