#!/usr/bin/env python3
"""Prepare the frozen episode-312 goal-position dataset fixture."""

import copy
import gzip
import hashlib
import json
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
    / "RECONSTRUCTION-R4-CONTROLLED-SUPPORTED-STOP-BOUNDARY-REPAIR"
    / "fixtures/episode_312_goal_near_start.json.gz"
)
GOAL_OFFSET_METERS = (0.25, 0.0, 0.0)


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
        if str(episode["episode_id"]) == "312"
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one episode 312, found {len(matches)}")
    episode = copy.deepcopy(matches[0])
    if len(episode.get("goals", ())) != 1:
        raise RuntimeError("episode 312 must have exactly one registered goal")
    goal_position = episode["goals"][0]["position"]
    episode["start_position"] = [
        float(value) + offset
        for value, offset in zip(goal_position, GOAL_OFFSET_METERS)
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
                "episode_id": "312",
                "fixture": str(DESTINATION.relative_to(ROOT)),
                "goal_near_start_position": episode["start_position"],
                "goal_offset_meters": GOAL_OFFSET_METERS,
                "sha256": sha256(DESTINATION),
                "source_start_rotation_preserved": True,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
