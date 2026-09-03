#!/usr/bin/env python3
"""Run the spatially supported terminal-STOP EXP-175 system smoke."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp174 import load_protocol as load_exp174_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp175_spatial_terminal_stop_smoke_3x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp174_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-175"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
