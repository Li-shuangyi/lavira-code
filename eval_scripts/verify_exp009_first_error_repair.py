#!/usr/bin/env python3
"""Replay EXP-009 detector evidence through FirstErrorReliabilityRepair."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)


def load_jsonl(path: Path) -> list[dict]:
    with path.open() as source:
        return [json.loads(line) for line in source]


def replay_trace(path: Path) -> dict:
    rows = load_jsonl(path)
    observations = [
        row for row in rows
        if row.get("event") == "landmark_observation"
        and row.get("relevant") is True
    ]
    episode_id = str(
        next(
            row["episode_id"] for row in rows
            if row.get("event") == "episode_start"
        )
    )
    if not observations:
        return {
            "episode_id": episode_id,
            "opportunity": False,
            "potential_activation": False,
            "verification_requested": False,
            "conflict_preserved": False,
        }
    landmark = observations[0]["landmark"]
    vision_decisions = {
        row["step"]: row.get("bbox", {})
        for row in rows
        if row.get("event") == "vision_action_decision"
    }
    detector = LandmarkNotObservedDetector(landmark)
    verification_requested = False
    conflict_preserved = False
    for row in observations:
        decision = vision_decisions.get(row["step"], {})
        positive_grounded = (
            row["source"] == "vision_frame"
            and row["visibility"] == "observed"
            and landmark.lower()
            in str(decision.get("target", "")).lower()
            and float(decision.get("width", 0)) > 0
            and float(decision.get("height", 0)) > 0
        )
        result = detector.observe(
            row["visibility"],
            row["source"],
            row["location_id"],
            positive_grounded=positive_grounded,
        )
        verification_requested |= result.verification_needed
        conflict_preserved |= result.conflicting
    return {
        "episode_id": episode_id,
        "opportunity": True,
        "potential_activation": detector.episode_detected,
        "verification_requested": verification_requested,
        "conflict_preserved": conflict_preserved,
    }


def verify() -> dict:
    traces = sorted(
        (ROOT / "artifacts" / "runs").glob(
            "exp009-*-mechanism/traces/episode_trace.jsonl"
        )
    )
    assert len(traces) == 10
    records = [replay_trace(path) for path in traces]
    opportunities = [
        row["episode_id"] for row in records if row["opportunity"]
    ]
    activations = [
        row["episode_id"]
        for row in records if row["potential_activation"]
    ]
    requests = [
        row["episode_id"]
        for row in records if row["verification_requested"]
    ]
    conflicts = [
        row["episode_id"]
        for row in records if row["conflict_preserved"]
    ]
    assert set(opportunities) == {"187", "454", "670", "705", "765", "1148"}
    assert set(activations) == {"187", "670"}
    assert set(requests) == {"187", "670", "705", "765", "1148"}
    assert conflicts == ["187"]
    return {
        "status": "verified",
        "historical_opportunities": opportunities,
        "potential_activations": activations,
        "verification_requests": requests,
        "preserved_conflicts": conflicts,
        "thresholds_unchanged": {
            "negative_observations": 3,
            "sources": 2,
            "locations": 2,
        },
        "claim_limit": (
            "Offline replay verifies detector-state behavior only; changed "
            "prompts and trajectories require a new live experiment."
        ),
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
