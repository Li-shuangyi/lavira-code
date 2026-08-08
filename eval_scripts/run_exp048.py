#!/usr/bin/env python3
"""Run the replay-exhaustion Ask recovery-isolation diagnostic."""

import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main
from eval_scripts.run_exp044 import validate_early_ask_pilot


def validate_replay_exhaustion_ask_pilot(
    protocol: dict, runs_root: Path
) -> None:
    validate_early_ask_pilot(protocol, runs_root)
    trace = (
        runs_root / protocol["integration_pilot"]["run_id"]
        / "traces/episode_trace.jsonl"
    )
    opportunity = next(
        (
            event for event in (
                json.loads(line)
                for line in trace.read_text(encoding="utf-8").splitlines()
            )
            if event.get("event") == "landmark_mismatch_opportunity"
        ),
        {},
    )
    if opportunity.get("source") != "replay_exhaustion_boundary":
        raise RuntimeError("REPLAY_EXHAUSTION_ASK_PILOT_INVARIANT_FAILED")


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp048_recovery_isolation.json",
        pilot_validator=validate_replay_exhaustion_ask_pilot,
    )
