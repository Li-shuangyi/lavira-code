#!/usr/bin/env python3
"""Run the eligibility-boundary Ask isolation diagnostic."""

import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main
from eval_scripts.run_exp044 import validate_early_ask_pilot


def validate_boundary_ask_pilot(protocol: dict, runs_root: Path) -> None:
    validate_early_ask_pilot(protocol, runs_root)
    trace = (
        runs_root / protocol["integration_pilot"]["run_id"]
        / "traces/episode_trace.jsonl"
    )
    opportunity = next(
        (
            json.loads(line)
            for line in trace.read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("event") == "landmark_mismatch_opportunity"
        ),
        {},
    )
    if opportunity.get("source") != "eligibility_boundary":
        raise RuntimeError("BOUNDARY_ASK_PILOT_INVARIANT_FAILED")


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp047_boundary_ask_isolation.json",
        pilot_validator=validate_boundary_ask_pilot,
    )
