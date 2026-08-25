import unittest

import numpy as np

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DecisionKind,
    EvidenceRelation,
    ExecutionDisposition,
    GoalRegionGeometryObservation,
    MapCell,
)
from vlnce_baselines.evidence.envelope_builder import EvidenceEnvelopeBuilder
from vlnce_baselines.evidence.terminal_perception_parser import (
    TerminalPerceptionParser,
)
from vlnce_baselines.workflows.terminal_verification_workflow import (
    TerminalVerificationWorkflow,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)
from vlnce_baselines.workflows.evidence_decision_workflow import (
    EvidenceDecisionWorkflow,
)


class TerminalVerificationWorkflowTest(unittest.TestCase):
    @staticmethod
    def parsed_terminal_perception():
        return TerminalPerceptionParser().parse(
            payload={
                "landmark_label": "lounge chairs",
                "landmark_visible": True,
                "landmark_bbox_2d": [0, 0, 1000, 500],
                "goal_region_label": "poolside standing surface",
                "goal_region_visible": True,
                "goal_region_bbox_2d": [0, 0, 1000, 1000],
                "image_alone_proves_agent_in_goal_region": False,
            },
            image_width=5,
            image_height=5,
            source_image_sha256="image-sha256",
        )

    def test_coordinates_all_four_producers(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-runtime-wiring",
            experiment_id="R4-RUNTIME-WIRING",
        )
        builder.observe(
            decision={"action": "NAVIGATE", "target": "pool"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=251,
            belief_id="belief:312:251",
            decision_context={
                "todo_list": [{"status": "completed"}],
                "pose": (10.0, 10.0, 0.0),
                "navigation_action_count": 4,
            },
        )
        parsed = TerminalPerceptionParser().parse(
            payload={
                "landmark_label": "lounge chairs",
                "landmark_visible": True,
                "landmark_bbox_2d": [0, 0, 1000, 500],
                "goal_region_label": "poolside standing surface",
                "goal_region_visible": True,
                "goal_region_bbox_2d": [0, 0, 1000, 1000],
                "image_alone_proves_agent_in_goal_region": False,
            },
            image_width=5,
            image_height=5,
            source_image_sha256="image-sha256",
        )
        depth = np.array(
            [
                [2.0, 2.0, 3.0, 2.0, 2.0],
                [2.0, 2.0, 3.0, 2.0, 2.0],
                [2.0, 2.0, 3.0, 2.0, 2.0],
                [2.0, 2.0, 3.0, 2.0, 2.0],
                [2.0, 2.0, 3.0, 2.0, 2.0],
            ],
            dtype=np.float32,
        )
        workflow = TerminalVerificationWorkflow(builder=builder)

        bundle = workflow.record_stop_evidence(
            episode_id="312",
            step=252,
            stop_decision={
                "action": "STOP",
                "target": "poolside standing surface",
            },
            parsed_perception=parsed,
            depth_image_m=depth,
            camera_intrinsics=CameraIntrinsics(1.0, 1.0, 2.0, 2.0),
            camera_pose=(10.0, 10.0, 0.0),
            current_agent_pose=(12.0, 10.0, 0.0),
            map_resolution_cm=100,
            map_shape=(30, 30),
            traversable_cells=(MapCell(10, 12),),
            decision_context={
                "pose": (12.0, 10.0, 0.0),
                "navigation_action_count": 4,
            },
        )

        self.assertEqual(len(bundle.visual_items), 3)
        self.assertEqual(len(bundle.geometry_items), 3)
        proximity = next(
            item for item in bundle.geometry_items
            if item.claim.get("predicate") == "proximity"
        )
        self.assertEqual(proximity.observation["proximity"], "near")
        self.assertIsNotNone(bundle.continuity_item)
        self.assertEqual(
            bundle.aggregate_item.relation,
            EvidenceRelation.SUPPORTS,
        )
        self.assertEqual(bundle.depth_sample_count, 25)

    def test_visual_plus_proximity_stop_executes_without_hard_continuity(self):
        stop_workflow = TerminalStopEnforcementWorkflow(
            gate=TerminalSelectiveDecisionGate(),
            dispatcher=TerminalStopEnforcementDispatcher(),
        )
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-positive-loop",
            experiment_id="R4-POSITIVE-LOOP",
            gate_policy=stop_workflow.gate,
            terminal_continuity_enabled=True,
        )
        decision_workflow = EvidenceDecisionWorkflow(
            builder=builder,
            terminal_stop_workflow=stop_workflow,
        )
        verification = TerminalVerificationWorkflow(builder=builder)
        decision_workflow.observe(
            decision={"action": "NAVIGATE", "target": "pool"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=251,
            belief_id="belief:312:251",
            decision_context={
                "pose": (10.0, 10.0, 0.0),
                "navigation_action_count": 4,
                "todo_list": [{"status": "completed"}],
            },
        )
        stop = {
            "action": "STOP",
            "target": "poolside standing surface",
        }
        common = {
            "episode_id": "312",
            "stop_decision": stop,
            "parsed_perception": self.parsed_terminal_perception(),
            "depth_image_m": np.array(
                [
                    [2.0, 2.0, 3.0, 2.0, 2.0],
                    [2.0, 2.0, 3.0, 2.0, 2.0],
                    [2.0, 2.0, 3.0, 2.0, 2.0],
                    [2.0, 2.0, 3.0, 2.0, 2.0],
                    [2.0, 2.0, 3.0, 2.0, 2.0],
                ],
                dtype=np.float32,
            ),
            "camera_intrinsics": CameraIntrinsics(
                1.0, 1.0, 2.0, 2.0
            ),
            "camera_pose": (10.0, 10.0, 0.0),
            "map_resolution_cm": 100,
            "map_shape": (30, 30),
            "traversable_cells": (MapCell(10, 12),),
        }
        first_bundle = verification.record_stop_evidence(
            **common,
            step=252,
            current_agent_pose=(10.0, 10.0, 0.0),
            decision_context={
                "pose": (10.0, 10.0, 0.0),
                "navigation_action_count": 4,
            },
        )
        _, first_envelope = decision_workflow.observe(
            decision=stop,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252",
        )
        first = decision_workflow.terminal_stop_directive_for(
            first_envelope.proposal.proposal_id
        )

        self.assertEqual(
            first.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )
        self.assertIsNone(first.verification_request)

        decision_workflow.observe(
            decision={"action": "NAVIGATE", "target": "poolside"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=253,
            belief_id="belief:312:253",
            decision_context={
                "pose": (12.0, 10.0, 0.0),
                "navigation_action_count": 5,
                "todo_list": [{"status": "completed"}],
            },
        )
        # Runtime route/state invalidation clears the old terminal authority
        # before a moved pose may propose a fresh STOP.
        stop_workflow.reset_episode("312")
        source_visual = next(
            item
            for item in first_bundle.visual_items
            if item.claim.get("predicate") == "identified_in_image"
        )
        builder.record_goal_region_geometry(
            observation=GoalRegionGeometryObservation(
                observation_id="terminal-occupancy-recheck:312:254",
                goal_region_label="poolside standing surface",
                source_visual_evidence_id=source_visual.evidence_id,
                source_image_sha256="image-sha256",
                depth_samples=(),
                camera_intrinsics=common["camera_intrinsics"],
                camera_pose=common["camera_pose"],
                current_agent_pose=(12.0, 10.0, 0.0),
                map_resolution_cm=common["map_resolution_cm"],
                map_shape=common["map_shape"],
                traversable_cells=common["traversable_cells"],
            ),
            episode_id="312",
            step=254,
        )
        builder.record_terminal_continuity_for_stop(
            decision=stop,
            episode_id="312",
            step=254,
            decision_context={
                "pose": (12.0, 10.0, 0.0),
                "navigation_action_count": 5,
            },
        )
        builder.record_terminal_evidence_aggregate(
            episode_id="312",
            step=254,
            goal_region_label="poolside standing surface",
        )
        _, second_envelope = decision_workflow.observe(
            decision=stop,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=254,
            belief_id="belief:312:254",
        )
        second = decision_workflow.terminal_stop_directive_for(
            second_envelope.proposal.proposal_id
        )

        self.assertEqual(
            second.execution.disposition,
            ExecutionDisposition.EXECUTED,
            second.gate_result,
        )
        self.assertIsNone(second.verification_request)


if __name__ == "__main__":
    unittest.main()
