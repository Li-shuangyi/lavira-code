#!/usr/bin/env python3
"""Replay accepted R3 terminal perception through the R4 visual producer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    EvidenceRelation,
    NormalizedBoundingBox,
    VisualGoalRegionObservation,
)
from vlnce_baselines.evidence.visual_goal_region import (
    VisualGoalRegionProducer,
)


DEFAULT_SUMMARY = (
    PROJECT_ROOT
    / "artifacts"
    / "experiments"
    / "RECONSTRUCTION-R3-VA-TERMINAL-ABLATION"
    / "summary.json"
)


def optional_bbox(value: Any) -> NormalizedBoundingBox:
    if not isinstance(value, list) or len(value) != 4:
        raise RuntimeError("accepted visible observation lacks a valid bbox")
    return NormalizedBoundingBox(*value)


def verify(summary_path: Path) -> Dict[str, Any]:
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if not summary.get("baseline_validity_gate_passed"):
        raise RuntimeError("R3 perception baseline is not accepted")
    results = summary.get("perception_results", [])
    if len(results) != 3:
        raise RuntimeError("Expected three accepted R3 perception repeats")

    producer = VisualGoalRegionProducer()
    replay = []
    for repeat, result in enumerate(results):
        observation = VisualGoalRegionObservation(
            landmark_label="lounge chairs",
            landmark_visible=result["lounge_chairs_visible"],
            landmark_bbox=optional_bbox(
                result["lounge_chairs_bbox_2d"]
            ),
            goal_region_label="poolside standing surface",
            goal_region_visible=(
                result["platform_or_standing_surface_visible"]
            ),
            goal_region_bbox=optional_bbox(
                result["platform_or_standing_surface_bbox_2d"]
            ),
            image_alone_proves_agent_in_goal_region=(
                result["image_alone_proves_agent_in_goal_region"]
            ),
            source_image_sha256=summary["image_sha256"],
        )
        items = producer.produce(
            episode_id="312",
            step=252,
            sequence_start=repeat * 3,
            observation=observation,
        )
        if len(items) != 3:
            raise RuntimeError("Producer did not emit three typed items")
        by_predicate = {item.claim["predicate"]: item for item in items}
        if (
            by_predicate["visible_in_image"].relation
            != EvidenceRelation.SUPPORTS
        ):
            raise RuntimeError("Landmark visibility was not preserved")
        if (
            by_predicate["identified_in_image"].relation
            != EvidenceRelation.SUPPORTS
        ):
            raise RuntimeError("Goal-region visibility was not preserved")
        if (
            by_predicate["agent_in_goal_region"].relation
            != EvidenceRelation.UNKNOWN
        ):
            raise RuntimeError("Image-only occupancy was overclaimed")
        replay.append(
            {
                "repeat": repeat + 1,
                "landmark_bbox": (
                    by_predicate["visible_in_image"]
                    .observation["bbox"]
                ),
                "goal_region_bbox": (
                    by_predicate["identified_in_image"]
                    .observation["bbox"]
                ),
                "occupancy_relation": (
                    by_predicate["agent_in_goal_region"].relation.value
                ),
            }
        )

    return {
        "summary": str(summary_path),
        "protocol_id": summary["protocol_id"],
        "image_sha256": summary["image_sha256"],
        "repeat_count": len(replay),
        "replay": replay,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    args = parser.parse_args()
    print(json.dumps(verify(args.summary), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
