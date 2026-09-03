#!/usr/bin/env python3
"""Run the post-EXP-199 fresh three-condition admission smoke."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp191 import load_protocol as load_exp191_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp200_full_system_admission_smoke_3x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp191_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-200"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
