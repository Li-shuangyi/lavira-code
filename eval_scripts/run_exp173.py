#!/usr/bin/env python3
"""Run the Canonical-bound NBV and terminal-authority EXP-173 smoke."""

from __future__ import annotations

import copy
import json

from eval_scripts import run_exp087
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp172 import load_protocol as load_exp172_protocol


OVERLAY_PATH = ROOT / "experiment_protocols/exp173_nbv_authority_smoke_3x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp172_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text())
    protocol.update(overlay["overrides"])
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-173"
    return protocol


def main() -> None:
    protocol = load_protocol()
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
