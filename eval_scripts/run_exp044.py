#!/usr/bin/env python3
"""Run the EXP-044 Early-Ask ablation."""

import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main


def validate_early_ask_pilot(protocol: dict, runs_root: Path) -> None:
    run_id = protocol["integration_pilot"]["run_id"]
    trace = runs_root / run_id / "traces/episode_trace.jsonl"
    events = [
        json.loads(line)
        for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    def first(name: str) -> dict:
        return next((event for event in events if event.get("event") == name), {})

    opportunity = first("landmark_mismatch_opportunity")
    activation = first("landmark_mismatch_recovery_activated")
    aggregate = first("landmark_conflict_quorum_recorded")
    hypothesis = first("hypothesis_transition_recorded")
    assessment = first("autonomous_recovery_assessed")
    question = first("dialogue_help_requested")
    replacement = next(
        (
            event for event in events
            if event.get("event") == "dialogue_execution_validated"
            and event.get("boundary") == "replacement_observation"
        ),
        {},
    )
    steps = {
        opportunity.get("step"),
        aggregate.get("step"),
        hypothesis.get("step"),
        activation.get("step"),
        question.get("step"),
    }
    if (
        None in steps
        or len(steps) != 1
        or assessment.get("completed_actions") != []
        or not replacement
    ):
        raise RuntimeError("EARLY_ASK_PILOT_INVARIANT_FAILED")


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp044_early_ask_ablation.json",
        pilot_validator=validate_early_ask_pilot,
    )
