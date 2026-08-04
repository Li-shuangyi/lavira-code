#!/usr/bin/env python3
"""Replay all R4 producers through terminal evidence aggregation."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DepthSample,
    EvidenceRelation,
    GoalRegionGeometryObservation,
    MapCell,
    NormalizedBoundingBox,
    TerminalContinuityContext,
    TerminalTodoStatus,
    VisualGoalRegionObservation,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.terminal_continuity import (
    TerminalContinuityProducer,
)


REGION = "poolside standing surface"


def verify() -> dict:
    builder = EvidenceEnvelopeBuilder(
        run_id="r4-terminal-aggregation-replay",
        experiment_id="R4-TERMINAL-AGGREGATION",
    )
    visual_items = builder.record_visual_goal_region(
        episode_id="312",
        step=252,
        observation=VisualGoalRegionObservation(
            landmark_label="lounge chairs",
            landmark_visible=True,
            landmark_bbox=NormalizedBoundingBox(375, 548, 691, 658),
            goal_region_label=REGION,
            goal_region_visible=True,
            goal_region_bbox=NormalizedBoundingBox(0, 610, 1000, 1000),
            image_alone_proves_agent_in_goal_region=False,
            source_image_sha256="synthetic-terminal-fixture",
        ),
    )
    visual_region = next(
        item
        for item in visual_items
        if item.claim["predicate"] == "identified_in_image"
    )
    geometry_items = builder.record_goal_region_geometry(
        episode_id="312",
        step=252,
        observation=GoalRegionGeometryObservation(
            observation_id="synthetic-terminal-view",
            goal_region_label=REGION,
            source_visual_evidence_id=visual_region.evidence_id,
            source_image_sha256="synthetic-terminal-fixture",
            depth_samples=(
                DepthSample(0, 0, 2.0),
                DepthSample(1, 0, 3.0),
                DepthSample(2, 0, 2.0),
            ),
            camera_intrinsics=CameraIntrinsics(1.0, 1.0, 1.0, 0.0),
            camera_pose=(10.0, 10.0, 0.0),
            current_agent_pose=(12.0, 10.0, 0.0),
            map_resolution_cm=100,
            map_shape=(30, 30),
            traversable_cells=(MapCell(10, 12),),
        ),
    )
    continuity_producer = TerminalContinuityProducer()
    support_continuity = continuity_producer.produce(
        episode_id="312",
        step=252,
        sequence=len(builder.evidence_store.ids_for_episode("312")),
        context=TerminalContinuityContext(
            preceding_language_step=251,
            preceding_language_action="NAVIGATE",
            final_todo_status=TerminalTodoStatus.COMPLETED,
            language_pose=(12.0, 10.0, 0.0),
            current_pose=(12.0, 10.0, 0.0),
            language_action_count=4,
            current_action_count=4,
        ),
    )
    builder.evidence_store.append(support_continuity)
    supported = builder.record_terminal_evidence_aggregate(
        episode_id="312",
        step=252,
        goal_region_label=REGION,
    )
    if supported.relation != EvidenceRelation.SUPPORTS:
        raise RuntimeError("complete producer chain did not support terminal")

    conflict_continuity = continuity_producer.produce(
        episode_id="312",
        step=253,
        sequence=len(builder.evidence_store.ids_for_episode("312")),
        context=TerminalContinuityContext(
            preceding_language_step=252,
            preceding_language_action="NAVIGATE",
            final_todo_status=TerminalTodoStatus.PENDING,
            language_pose=(12.0, 10.0, 0.0),
            current_pose=(12.0, 10.0, 0.0),
            language_action_count=4,
            current_action_count=4,
        ),
    )
    builder.evidence_store.append(conflict_continuity)
    conflicting = builder.record_terminal_evidence_aggregate(
        episode_id="312",
        step=253,
        goal_region_label=REGION,
    )
    if conflicting.relation != EvidenceRelation.CONFLICTS:
        raise RuntimeError("latest continuity conflict did not dominate")
    if conflicting.observation["conflicting_predicates"] != (
        "supports_terminal_transition",
    ):
        raise RuntimeError("conflict predicate was not preserved")

    return {
        "visual_region_evidence_id": visual_region.evidence_id,
        "geometry_evidence_ids": [
            item.evidence_id for item in geometry_items
        ],
        "support_continuity_evidence_id": (
            support_continuity.evidence_id
        ),
        "supported_aggregate_relation": supported.relation.value,
        "supported_contributing_evidence_ids": list(
            supported.observation["contributing_evidence_ids"]
        ),
        "conflict_continuity_evidence_id": (
            conflict_continuity.evidence_id
        ),
        "conflicting_aggregate_relation": conflicting.relation.value,
        "conflicting_predicates": list(
            conflicting.observation["conflicting_predicates"]
        ),
        "recommendation_applied": False,
    }


def main() -> None:
    print(json.dumps(verify(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
