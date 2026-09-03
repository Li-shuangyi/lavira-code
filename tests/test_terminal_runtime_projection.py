import unittest
from types import SimpleNamespace

import numpy as np

from vlnce_baselines.control import SpatialSemanticsKernel
from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
    GateMode,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.evidence.terminal_evidence_aggregator import (
    TerminalEvidenceAggregator,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)
from vlnce_baselines.workflows.terminal_stop_runtime_projection import (
    TerminalStopRuntimeProjection,
)
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.control.contracts import freeze_value, thaw_value


class TerminalRuntimeProjectionTest(unittest.TestCase):
    def test_canonical_stop_bbox_is_thawed_before_reproposal_metadata(self):
        bbox = thaw_value(freeze_value({"action": "STOP"}))
        bbox["terminal_objective_id"] = "objective:643:1"
        self.assertEqual(bbox["terminal_objective_id"], "objective:643:1")

    def setUp(self):
        self.provider_calls = 0
        self.workflow = TerminalStopEnforcementWorkflow(
            gate=TerminalSelectiveDecisionGate(),
            dispatcher=TerminalStopEnforcementDispatcher(),
            max_verifications=1,
            max_deferrals=2,
        )

    def test_camera_intrinsics_use_consistent_radians(self):
        intrinsics = LaViRA._camera_intrinsics_from_hfov(
            width=640,
            height=480,
            hfov_degrees=79,
        )

        self.assertTrue(np.isfinite(intrinsics).all())
        self.assertGreater(intrinsics[0, 0], 0)
        self.assertGreater(intrinsics[1, 1], 0)
        self.assertAlmostEqual(intrinsics[0, 2], 320)
        self.assertAlmostEqual(intrinsics[1, 2], 240)

    def test_distant_visual_bbox_uses_intermediate_ground_pixel(self):
        depth = np.zeros((480, 640), dtype=np.float32)
        depth[312:, 150:191] = 4.0
        bbox = {"x1": 120, "y1": 140, "x2": 220, "y2": 312}

        pixel, selected_depth = LaViRA._select_bbox_target_pixel(
            bbox, depth, max_depth=5.0
        )

        self.assertEqual(pixel, (169, 312))
        self.assertEqual(selected_depth, 4.0)

    def test_terminal_recovery_target_uses_map_xy_order(self):
        status = {
            "relation": "unknown",
            "nearest_traversable_footprint_cell": (73, 309),
        }

        self.assertEqual(
            LaViRA._terminal_recovery_target(status),
            (309, 73),
        )
        self.assertIsNone(
            LaViRA._terminal_recovery_target(
                {
                    **status,
                    "relation": "supports",
                }
            )
        )

    def test_terminal_recovery_target_accepts_navigation_fallback(self):
        status = {
            "relation": "unknown",
            "nearest_traversable_footprint_cell": None,
            "nearest_terminal_navigation_cell": (73, 309),
        }

        self.assertEqual(
            LaViRA._terminal_recovery_target(status),
            (309, 73),
        )

    def test_terminal_recovery_reads_latest_footprint_target(self):
        status = {
            "relation": "unknown",
            "nearest_traversable_footprint_cell": [108, 155],
        }

        self.assertEqual(LaViRA._terminal_recovery_target(status), (155, 108))

    def test_terminal_verification_requires_selected_target_cell(self):
        self.assertFalse(
            LaViRA._precision_navigation_active(False, None)
        )
        self.assertTrue(
            LaViRA._precision_navigation_active(True, None)
        )
        self.assertTrue(
            LaViRA._precision_navigation_active(False, object())
        )
        self.assertTrue(
            LaViRA._precision_navigation_active(False, None, {
                "kind": "local_next_best_view",
                "navigation_attempted": True,
            })
        )
        self.assertFalse(
            SpatialSemanticsKernel.navigation_target_reached(
                (0, 0), (1, 1),
                precision_navigation=True,
                normal_threshold_cells=15.0,
            )
        )
        self.assertEqual(
            SpatialSemanticsKernel.navigation_target_reached(
                (0, 0), (15, 0),
                precision_navigation=False,
                normal_threshold_cells=15.0,
            ),
            True,
        )
        self.assertFalse(
            SpatialSemanticsKernel.navigation_target_reached(
                (0, 0), (1, 1),
                precision_navigation=True,
                normal_threshold_cells=15.0,
            )
        )
        self.assertTrue(
            SpatialSemanticsKernel.navigation_target_reached(
                (1, 1), (1, 1),
                precision_navigation=True,
                normal_threshold_cells=15.0,
            )
        )
        self.assertFalse(
            SpatialSemanticsKernel.navigation_target_reached(
                (0, 0), (1, 2),
                precision_navigation=True,
                normal_threshold_cells=15.0,
            )
        )
        self.assertIsNone(
            LaViRA._terminal_recovery_target(
                {
                    "relation": "unknown",
                    "nearest_traversable_footprint_cell": None,
                }
            )
        )

    def test_navigation_planner_stop_requires_reobservation(self):
        self.assertTrue(
            LaViRA._navigation_planner_stop_requires_reobservation(0)
        )
        self.assertFalse(
            LaViRA._navigation_planner_stop_requires_reobservation(1)
        )

    def test_invalid_depth_legacy_target_is_replay_prefix_only(self):
        runtime = object.__new__(LaViRA)
        runtime.decision_replay = SimpleNamespace(
            active=True,
            exhausted=False,
        )
        np.testing.assert_array_equal(
            runtime._legacy_replay_invalid_depth_target(),
            np.array([12.0, 12.0], dtype=np.float32),
        )

        runtime.decision_replay.exhausted = True
        self.assertIsNone(runtime._legacy_replay_invalid_depth_target())
        runtime.decision_replay = None
        self.assertIsNone(runtime._legacy_replay_invalid_depth_target())

    def test_stop_requires_final_todo_completion_before_verification(self):
        self.assertFalse(
            LaViRA._final_todo_completed(
                ({"content": "Enter bathroom", "status": "pending"},)
            )
        )
        self.assertFalse(
            LaViRA._final_todo_completed(
                ({"content": "Wait at sink", "status": "pending"},)
            )
        )
        self.assertTrue(
            LaViRA._final_todo_completed(
                ({"content": "Wait at sink", "status": "completed"},)
            )
        )

    def test_terminal_stop_reproposal_requires_supported_occupancy(self):
        pending = {"action": "STOP", "target": "goal region"}

        self.assertTrue(
            LaViRA._terminal_reproposal_ready(
                {"relation": "supports"}, pending
            )
        )
        self.assertFalse(
            LaViRA._terminal_reproposal_ready(
                {"relation": "unknown"}, pending
            )
        )
        self.assertFalse(
            LaViRA._terminal_reproposal_ready(
                {"relation": "supports"}, None
            )
        )

    def test_only_enforced_stop_can_ground_todo_progress(self):
        self.assertFalse(
            LaViRA._terminal_stop_has_grounding_authority(None)
        )
        self.assertFalse(
            LaViRA._terminal_stop_has_grounding_authority(
                SimpleNamespace(accept_candidate_stop=False)
            )
        )
        self.assertTrue(
            LaViRA._terminal_stop_has_grounding_authority(
                SimpleNamespace(accept_candidate_stop=True)
            )
        )

    def test_rejected_terminal_payload_cannot_consume_stop_budget(self):
        bbox = {
            "action": "STOP",
            "target": "wrong label",
            "terminal_evidence": {"goal_region_label": "standing area"},
        }

        self.assertTrue(
            LaViRA._downgrade_invalid_terminal_stop(bbox, True, None)
        )
        self.assertEqual(bbox["action"], "NAVIGATE")
        self.assertNotIn("terminal_evidence", bbox)
        self.assertFalse(
            LaViRA._should_queue_stop(bbox, "NAVIGATE", True)
        )

    def test_only_stop_proposal_can_reach_environment_stop_queue(self):
        self.assertTrue(
            LaViRA._should_queue_stop(
                {"action": "STOP"}, "STOP", True
            )
        )
        self.assertFalse(
            LaViRA._should_queue_stop(
                {"action": "NAVIGATE"}, "NAVIGATE", True
            )
        )

    @staticmethod
    def proposal(index, *, action="STOP"):
        return ActionProposal(
            proposal_id=f"proposal:runtime:{index}",
            episode_id="runtime",
            step=index,
            decision_kind=DecisionKind.VISION_ACTION,
            action=action,
            parameters={"target": "standing surface"},
            evidence_ids=(),
            belief_id=f"belief:runtime:{index}",
            expected_outcome={},
            producer="deterministic_runtime_fixture",
        )

    @staticmethod
    def supported_fixture():
        region = "standing surface"

        def item(index, producer, predicate, subject, object_, provenance=None):
            return EvidenceItem(
                evidence_id=f"evidence:runtime:source:{index}",
                episode_id="runtime",
                step=0,
                node_id="node:runtime:terminal",
                source_modality=EvidenceModality.EXECUTION,
                evidence_level=EvidenceLevel.DERIVED,
                producer=producer,
                claim={
                    "subject": subject,
                    "predicate": predicate,
                    "object": object_,
                },
                relation=EvidenceRelation.SUPPORTS,
                status=EvidenceStatus.PROVISIONAL,
                observation={},
                provenance=provenance or {},
            )

        visual = item(
            0,
            "visual_goal_region_producer",
            "identified_in_image",
            region,
            "image:runtime",
        )
        provenance = {
            "source_visual_evidence_id": visual.evidence_id,
        }
        sources = (
            visual,
            item(
                1,
                "goal_region_geometry_binder",
                "goal_region_reachable",
                region,
                "agent",
                provenance,
            ),
            item(
                2,
                "goal_region_geometry_binder",
                "agent_in_goal_region",
                "agent",
                region,
                provenance,
            ),
            item(
                3,
                "terminal_continuity_producer",
                "supports_terminal_transition",
                "la_va_terminal_continuity",
                "episode:runtime:terminal",
            ),
        )
        aggregate = TerminalEvidenceAggregator().aggregate(
            episode_id="runtime",
            step=0,
            sequence=4,
            goal_region_label=region,
            evidence_items=sources,
        )
        evidence = sources + (aggregate,)
        proposal = ActionProposal(
            proposal_id="proposal:runtime:supported",
            episode_id="runtime",
            step=0,
            decision_kind=DecisionKind.VISION_ACTION,
            action="STOP",
            parameters={"target": region},
            evidence_ids=tuple(
                evidence_item.evidence_id
                for evidence_item in evidence
            ),
            belief_id="belief:runtime:supported",
            expected_outcome={},
            producer="deterministic_runtime_fixture",
        )
        return proposal, evidence

    def test_registered_unsupported_sequence_projects_without_waypoint(self):
        controls = []
        directives = []
        for index in range(3):
            directive = self.workflow.evaluate_stop(
                proposal=self.proposal(index),
                evidence_items=(),
            )
            directives.append(directive)
            controls.append(
                TerminalStopRuntimeProjection.project(directive)
            )

        self.assertEqual(
            [
                directive.execution.disposition
                for directive in directives
            ],
            [
                ExecutionDisposition.DEFERRED,
                ExecutionDisposition.DEFERRED,
                ExecutionDisposition.DEFERRED,
            ],
        )
        self.assertEqual(
            sum(
                directive.verification_request is not None
                for directive in directives
            ),
            1,
        )
        self.assertEqual(
            [control.regenerate_candidate for control in controls],
            [True, True, True],
        )
        self.assertEqual(
            [control.queue_environment_stop for control in controls],
            [False, False, False],
        )
        self.assertIsNone(controls[-1].terminal_reason)
        self.assertEqual(self.provider_calls, 0)
        self.assertFalse(
            any(hasattr(control, "navigate_target") for control in controls)
        )

        metrics = {
            "success": 1.0,
            "spl": 0.4,
            "sdtw": 0.3,
        }
        self.workflow.apply_terminal_result(
            metrics,
            directive=directives[-1],
        )
        self.assertEqual(metrics["success"], 1.0)
        self.assertNotIn("terminal_reason", metrics)

    def test_registered_supported_stop_executes_exact_candidate(self):
        proposal, evidence = self.supported_fixture()

        directive = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=evidence,
        )
        control = TerminalStopRuntimeProjection.project(directive)

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )
        self.assertEqual(
            directive.execution.executed_action.proposal_id,
            proposal.proposal_id,
        )
        self.assertTrue(control.accept_candidate_stop)
        self.assertFalse(control.regenerate_candidate)
        self.assertFalse(control.queue_environment_stop)
        self.assertEqual(directive.deferral_count, 0)
        self.assertEqual(directive.verification_count, 0)
        self.assertEqual(self.provider_calls, 0)

    def test_navigate_remains_shadow_and_cannot_be_projected(self):
        proposal = self.proposal(9, action="NAVIGATE")
        result = self.workflow.gate.evaluate(
            proposal=proposal,
            belief=BeliefSnapshot(
                belief_id=proposal.belief_id,
                episode_id=proposal.episode_id,
                step=proposal.step,
                original_instruction="walk to the standing surface",
                active_instruction_patches=(),
                active_hypotheses=(),
                evidence_ids=(),
            ),
            evidence_items=(),
            hypotheses=(),
        )

        self.assertEqual(result.mode, GateMode.SHADOW)

    def test_proposal_replay_projects_idempotently(self):
        proposal = self.proposal(0)
        first = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=(),
        )
        second = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=(),
        )

        self.assertIs(first, second)
        self.assertEqual(
            TerminalStopRuntimeProjection.project(first),
            TerminalStopRuntimeProjection.project(second),
        )

    def test_state_or_pose_change_invalidates_authorized_stop(self):
        proposal, evidence = self.supported_fixture()
        proposal = ActionProposal(
            **{
                **proposal.__dict__,
                "parameters": {
                    **proposal.parameters,
                    "terminal_objective_id": "objective:1",
                    "terminal_state_version": 7,
                    "terminal_route_version": 2,
                    "terminal_pose": (1.0, 2.0, 3.0),
                },
            }
        )
        state = SimpleNamespace(
            objective_id="objective:1",
            state_version=7,
            route_version=2,
        )

        self.assertTrue(
            LaViRA._terminal_authority_is_current(
                proposal, state, (1.0, 2.0, 3.0)
            )
        )
        state.state_version = 8
        self.assertFalse(
            LaViRA._terminal_authority_is_current(
                proposal, state, (1.0, 2.0, 3.0)
            )
        )
        state.state_version = 7
        self.assertFalse(
            LaViRA._terminal_authority_is_current(
                proposal, state, (1.1, 2.0, 3.0)
            )
        )


if __name__ == "__main__":
    unittest.main()
