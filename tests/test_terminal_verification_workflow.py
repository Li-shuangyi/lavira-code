import unittest

import numpy as np

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DecisionKind,
    EvidenceRelation,
    ExecutionDisposition,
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
        self.assertEqual(len(bundle.geometry_items), 2)
        self.assertIsNotNone(bundle.continuity_item)
        self.assertEqual(
            bundle.aggregate_item.relation,
            EvidenceRelation.SUPPORTS,
        )
        self.assertEqual(bundle.depth_sample_count, 25)

    def test_deferred_stop_navigation_then_same_region_stop_executes(self):
        stop_workflow = TerminalStopEnforcementWorkflow(
            gate=TerminalSelectiveDecisionGate(),
            dispatcher=TerminalStopEnforcementDispatcher(),
        )
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-positive-loop",
            experiment_id="R4-POSITIVE-LOOP",
            gate_policy=stop_workflow.gate,
            terminal_continuity_enabled=True,
            terminal_stop_workflow=stop_workflow,
        )
        verification = TerminalVerificationWorkflow(builder=builder)
        builder.observe(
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
        verification.record_stop_evidence(
            **common,
            step=252,
            current_agent_pose=(10.0, 10.0, 0.0),
            decision_context={
                "pose": (10.0, 10.0, 0.0),
                "navigation_action_count": 4,
            },
        )
        _, first_envelope = builder.observe(
            decision=stop,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252",
        )
        first = builder.terminal_stop_directive_for(
            first_envelope.proposal.proposal_id
        )

        self.assertEqual(
            first.execution.disposition,
            ExecutionDisposition.DEFERRED,
        )
        self.assertIsNotNone(first.verification_request)

        builder.observe(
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
        verification.record_stop_evidence(
            **common,
            step=254,
            current_agent_pose=(12.0, 10.0, 0.0),
            decision_context={
                "pose": (12.0, 10.0, 0.0),
                "navigation_action_count": 5,
            },
        )
        _, second_envelope = builder.observe(
            decision=stop,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=254,
            belief_id="belief:312:254",
        )
        second = builder.terminal_stop_directive_for(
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
