#!/usr/bin/env python3
"""Prepare the four pre-registered episode-513 terminal orientations."""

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
FIXTURE_DIR = (
    ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-SUPPORTED-STOP-EP513-ORIENTATIONS"
    / "fixtures"
)
OFFSETS_DEGREES = (0, 90, 180, 270)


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
        if str(episode["episode_id"]) == "513"
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one episode 513, found {len(matches)}")
    source_episode = matches[0]
    start = source_episode["reference_path"][-2]
    goal = source_episode["goals"][0]["position"]
    base_yaw = math.atan2(
        -(float(goal[0]) - float(start[0])),
        -(float(goal[2]) - float(start[2])),
    )
    outputs = []
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    for offset_degrees in OFFSETS_DEGREES:
        episode = copy.deepcopy(source_episode)
        yaw = base_yaw + math.radians(offset_degrees)
        episode["start_position"] = copy.deepcopy(start)
        episode["start_rotation"] = [
            0.0,
            math.sin(yaw / 2.0),
            0.0,
            math.cos(yaw / 2.0),
        ]
        episode["instruction"] = {
            "instruction_text": (
                "Stop in the area between the two white sofas, next to "
                "the entrance to the dining room. "
            ),
            "instruction_tokens": [
                101, 2644, 1999, 1996, 2181, 2090, 1996, 2048, 2317,
                10682, 2015, 1010, 2279, 2000, 1996, 4211, 2000, 1996,
                7759, 2282, 1012, 102,
            ] + [0] * 58,
        }
        path = FIXTURE_DIR / f"episode_513_orientation_{offset_degrees}.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as destination:
            json.dump(
                {
                    "episodes": [episode],
                    "instruction_vocab": dataset["instruction_vocab"],
                },
                destination,
                separators=(",", ":"),
            )
        outputs.append(
            {
                "offset_degrees": offset_degrees,
                "path": str(path.relative_to(ROOT)),
                "sha256": sha256(path),
            }
        )
    print(json.dumps(outputs, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
