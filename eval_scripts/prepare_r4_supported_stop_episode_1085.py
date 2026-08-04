#!/usr/bin/env python3
"""Prepare the pre-registered episode-1085 near-goal source fixture."""

import copy
import gzip
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE = (
    ROOT
    / "data/datasets/R2R_VLNCE_v1-3_preprocessed"
    / "val_unseen/val_unseen.json.gz"
)
DESTINATION = (
    ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-SUPPORTED-STOP-EP1085"
    / "fixtures/episode_1085_penultimate_start.json.gz"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    with gzip.open(SOURCE, "rt", encoding="utf-8") as source:
        dataset = json.load(source)
    matches = [
        episode
        for episode in dataset["episodes"]
        if str(episode["episode_id"]) == "1085"
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one episode 1085, found {len(matches)}")
    episode = copy.deepcopy(matches[0])
    if len(episode["reference_path"]) < 2 or len(episode["goals"]) != 1:
        raise RuntimeError("episode 1085 source geometry changed")
    start = copy.deepcopy(episode["reference_path"][-2])
    goal = episode["goals"][0]["position"]
    delta_x = float(goal[0]) - float(start[0])
    delta_z = float(goal[2]) - float(start[2])
    distance = math.hypot(delta_x, delta_z)
    if not 0.25 < distance < 2.5:
        raise RuntimeError(f"unexpected final-segment distance: {distance}")
    yaw = math.atan2(-delta_x, -delta_z)
    episode["start_position"] = start
    episode["start_rotation"] = [
        0.0,
        math.sin(yaw / 2.0),
        0.0,
        math.cos(yaw / 2.0),
    ]
    fixture = {
        "episodes": [episode],
        "instruction_vocab": dataset["instruction_vocab"],
    }
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(DESTINATION, "wt", encoding="utf-8") as destination:
        json.dump(fixture, destination, separators=(",", ":"))
    print(
        json.dumps(
            {
                "episode_id": "1085",
                "fixture": str(DESTINATION.relative_to(ROOT)),
                "goal_distance_meters": distance,
                "rotation_faces_registered_goal": True,
                "sha256": sha256(DESTINATION),
                "start_position": start,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
