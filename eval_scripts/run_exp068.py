#!/usr/bin/env python3
"""Run the cross-episode repaired-mechanism comparison."""

import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main


def validate_pilot(protocol: dict, runs_root: Path) -> None:
    trace = runs_root / protocol["integration_pilot"]["run_id"] / "traces/episode_trace.jsonl"
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines() if line.strip()]

    def first(name: str) -> dict:
        return next((event for event in events if event.get("event") == name), {})

    step_events = ("landmark_mismatch_opportunity", "landmark_conflict_quorum_recorded", "hypothesis_transition_recorded", "landmark_mismatch_recovery_activated", "dialogue_help_requested", "dialogue_facts_updated", "confirmed_instruction_patch_applied")
    steps = {first(name).get("step") for name in step_events}
    answer = first("dialogue_facts_updated")
    if (first("landmark_mismatch_opportunity").get("source") != "replay_exhaustion_boundary" or None in steps or len(steps) != 1 or first("autonomous_recovery_assessed").get("completed_actions") != [] or answer.get("fact_status") != "confirmed" or answer.get("instruction_patch", {}).get("status") != "confirmed"):
        raise RuntimeError("EXP068_PILOT_INVARIANT_FAILED")


if __name__ == "__main__":
    main(ROOT / "experiment_protocols/exp068_cross_episode_repaired_mechanism.json", pilot_validator=validate_pilot)
