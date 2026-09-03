#!/usr/bin/env python3
"""Run the single-worker fresh-ID technical retry of EXP-200."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp200 import load_protocol as load_exp200_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp201_exp200_oom_technical_retry.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp200_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp201.py",
        "eval_scripts/run_exp201.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-201"
    return protocol


def main() -> None:
    protocol = load_protocol()
    original_run_condition = run_exp087.run_condition

    def run_without_another_retry(*args, **kwargs):
        kwargs["allow_retry"] = False
        return original_run_condition(*args, **kwargs)

    run_exp087.load_protocol = lambda: protocol
    run_exp087.run_condition = run_without_another_retry
    run_exp087.main()


if __name__ == "__main__":
    main()
