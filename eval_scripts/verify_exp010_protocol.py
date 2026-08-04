#!/usr/bin/env python3
"""Fail-closed static verification for EXP-010."""

from __future__ import annotations

import json
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from exp009_common import condition_overrides, sha256


PROTOCOL_PATH = (
    ROOT / "experiment_protocols"
    / "exp010_first_error_reliability_pilot.json"
)


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text())


def verify() -> dict:
    protocol = load_protocol()
    assert protocol["protocol_id"] == "EXP-010"
    assert protocol["status"] == "precommitted"
    assert protocol["episodes"] == ["187", "765", "670"]
    assert len(set(protocol["episodes"])) == 3
    injection = protocol["injection_config"]
    assert sha256(ROOT / injection["path"]) == injection["sha256"]
    exp009 = json.loads(
        (
            ROOT / "experiment_protocols"
            / "exp009_incorrect_landmark_10ep.json"
        ).read_text()
    )
    assert set(protocol["episodes"]) <= set(
        exp009["cohort_selection"]["episode_ids"]
    )
    overrides = condition_overrides(exp009, "mechanism")
    joined = " ".join(overrides)
    assert "terminal_enforced" in joined
    assert "LANDMARK_NOT_OBSERVED.ENABLED True" in joined
    assert "DIALOGUE_RECOVERY.ENABLED True" in joined
    assert protocol["locked_constraints"] == {
        "negative_observation_threshold": 3,
        "required_sources": 2,
        "required_locations": 2,
        "terminal_gate_mode": "terminal_enforced",
        "no_synthetic_navigation_action": True,
        "no_threshold_tuning": True,
        "no_episode_replacement": True
    }
    return {
        "status": "verified",
        "protocol_id": protocol["protocol_id"],
        "episodes": protocol["episodes"],
        "planned_runs": 3,
        "condition_overrides": overrides,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
