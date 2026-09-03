#!/usr/bin/env python3
"""Run the terminal evidence-repair successor to EXP-171."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp171 import load_protocol as load_exp171_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp172_terminal_evidence_repair_smoke_3x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp171_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-172"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
