#!/usr/bin/env python3
"""Run the admitted current full system on the frozen RGB-audited 30x3 cohort."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp072 import operational_retry_eligible
from eval_scripts.run_exp166 import load_protocol as load_population_protocol
from eval_scripts.run_exp201 import load_protocol as load_current_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp204_current_full_system_effectiveness_30x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_current_protocol())
    population = load_population_protocol()
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    for key in (
        "cohort_selection",
        "population_injection_blueprints",
        "absence_verification",
        "injection_config",
    ):
        protocol[key] = copy.deepcopy(population[key])
    protocol["source_protocols"] = [*protocol["source_protocols"], "EXP-203"]
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp203.py",
        "eval_scripts/aggregate_exp204.py",
        "eval_scripts/run_exp204.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition.update({"source_protocol": "EXP-204", "expected_runs": 30})
    return protocol


def main() -> None:
    protocol = load_protocol()
    original_run_condition = run_exp087.run_condition
    retry_used = False

    def run_with_one_operational_retry(*args, **kwargs):
        nonlocal retry_used
        kwargs["allow_retry"] = not retry_used
        completed = original_run_condition(*args, **kwargs)
        retry_used = retry_used or completed.endswith("-retry1")
        return completed

    run_exp087.load_protocol = lambda: protocol
    run_exp087.run_condition = run_with_one_operational_retry
    run_exp087._terminal_failure = lambda run_root: not operational_retry_eligible(
        protocol, run_root
    )
    run_exp087.main()


if __name__ == "__main__":
    main()
