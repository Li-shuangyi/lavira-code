#!/usr/bin/env python3
"""Prepare episode 1085 with its terminal instruction clause only."""

import gzip
import hashlib
import json
from pathlib import Path

from prepare_r4_supported_stop_episode_1085 import (
    DESTINATION as SOURCE_FIXTURE,
    ROOT,
)


DESTINATION = (
    ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-SUPPORTED-STOP-EP1085-TERMINAL"
    / "fixtures/episode_1085_terminal_instruction.json.gz"
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    with gzip.open(SOURCE_FIXTURE, "rt", encoding="utf-8") as source:
        fixture = json.load(source)
    episode = fixture["episodes"][0]
    episode["instruction"] = {
        "instruction_text": "Wait near the sink. ",
        "instruction_tokens": [
            101, 3524, 2379, 1996, 7752, 1012, 102
        ] + [0] * 73,
    }
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(DESTINATION, "wt", encoding="utf-8") as destination:
        json.dump(fixture, destination, separators=(",", ":"))
    print(
        json.dumps(
            {
                "episode_id": "1085",
                "fixture": str(DESTINATION.relative_to(ROOT)),
                "instruction": episode["instruction"]["instruction_text"],
                "sha256": sha256(DESTINATION),
                "source_geometry_preserved": True,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
