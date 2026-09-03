import unittest
from unittest.mock import Mock
from types import SimpleNamespace

import numpy as np

from vlnce_baselines.control import CanonicalTaskStateStore
from vlnce_baselines.evidence.atomic_landmark_observation import (
    AtomicLandmarkObservationError,
    parse_atomic_landmark_observation,
)
from vlnce_baselines.workflows.visual_reobservation_workflow import (
    VisualReobservationWorkflow,
)
from vlnce_baselines.lavira_main import VLMReasoningAgent
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.evidence.atomic_landmark_observation import (
    AtomicLandmarkObservation,
)
from vlnce_baselines.evidence.contracts import NormalizedBoundingBox
from vlnce_baselines.workflows import RecoveryExecutionWorkflow


class AtomicLandmarkObservationTest(unittest.TestCase):
    def test_out_of_map_visual_projection_can_reduce_depth_until_in_bounds(self):
        depth = np.full((2, 2), 0.35, dtype=np.float32)
        reduced = LaViRA._reduce_visual_projection_depth(depth)
        self.assertIsNotNone(reduced)
        np.testing.assert_allclose(reduced, 0.25)

    def test_visual_projection_depth_reduction_fails_closed_when_exhausted(self):
        depth = np.full((2, 2), 0.15, dtype=np.float32)
        self.assertIsNone(LaViRA._reduce_visual_projection_depth(depth))

    def test_visual_target_requires_body_and_forward_step_map_margin(self):
        kwargs = {
            "map_shape": (480, 480),
            "map_resolution_cm": 5,
            "agent_radius_m": 0.1,
            "forward_step_m": 0.25,
        }
        self.assertFalse(
            LaViRA._visual_target_has_execution_margin((228, 0), **kwargs)
        )
        self.assertTrue(
            LaViRA._visual_target_has_execution_margin((228, 7), **kwargs)
        )

    def test_agent_atomic_query_repairs_once_and_returns_no_action(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.side_effect = [
            "not a valid token",
            "not_observed",
        ]
        agent.img_to_base64 = Mock(return_value="image")
        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            landmark="table",
            search_region="bathroom",
            heading_sector="forward",
        )
        self.assertEqual(agent.model.generate.call_count, 2)
        self.assertEqual(result.visibility, "not_observed")
        self.assertFalse(hasattr(result, "action"))

    def test_agent_atomic_query_maps_typed_unknown_token(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.return_value = "unknown_not_testable"
        agent.img_to_base64 = Mock(return_value="image")
        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            landmark="table",
            search_region="bathroom",
            heading_sector="forward",
        )
        self.assertEqual(result.visibility, "unknown")
        self.assertEqual(result.unknown_reason, "not_testable")

    def test_agent_atomic_observed_requires_same_frame_bbox_grounding(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.side_effect = [
            "observed",
            '{"landmark_label":"table","landmark_bbox_2d":[250,250,650,650]}',
            "confirmed",
        ]
        agent.img_to_base64 = Mock(return_value="image")

        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            landmark="table",
            search_region="bathroom",
            heading_sector="forward",
        )

        self.assertTrue(result.positive_grounded)
        self.assertEqual(result.landmark_bbox.to_tuple(), (250, 250, 650, 650))
        self.assertTrue(result.source_image_sha256)

    def test_bbox_positive_rejected_by_crop_verifier_loses_authority(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.side_effect = [
            "observed",
            '{"landmark_label":"fireplace","landmark_bbox_2d":[200,200,600,600]}',
            "rejected",
        ]
        agent.img_to_base64 = Mock(return_value="image")

        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((480, 640, 3), dtype=np.uint8),
            landmark="fireplace",
            search_region="route-terminal local area",
            heading_sector="left",
        )

        self.assertEqual(result.visibility, "unknown")
        self.assertEqual(result.unknown_reason, "ambiguous")
        self.assertFalse(result.positive_grounded)
        self.assertEqual(result.landmark_bbox.to_tuple(), (200, 200, 600, 600))
        self.assertEqual(result.positive_verification_status, "rejected")
        self.assertTrue(result.crop_image_sha256)
        self.assertEqual(agent.model.generate.call_count, 3)
        marked_frame = agent.img_to_base64.call_args_list[-2].args[0]
        crop = agent.img_to_base64.call_args_list[-1].args[0]
        self.assertEqual(marked_frame.size, (640, 480))
        self.assertEqual(crop.size, (384, 288))
        verification_content = agent.model.generate.call_args_list[-1].kwargs[
            "messages"
        ][0]["content"]
        self.assertEqual(
            sum(item["type"] == "image_url" for item in verification_content),
            2,
        )

    def test_incomplete_padded_crop_cannot_receive_positive_authority(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.side_effect = [
            "observed",
            '{"landmark_label":"piano","landmark_bbox_2d":[0,504,218,997]}',
        ]
        agent.img_to_base64 = Mock(return_value="image")

        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((480, 640, 3), dtype=np.uint8),
            landmark="piano",
            search_region="the room through the doorway ahead",
            heading_sector="left",
        )

        self.assertEqual(result.visibility, "unknown")
        self.assertEqual(result.unknown_reason, "ambiguous")
        self.assertFalse(result.positive_grounded)
        self.assertEqual(result.landmark_bbox.to_tuple(), (0, 504, 218, 997))
        self.assertEqual(
            result.positive_verification_status, "unknown_ambiguous"
        )
        self.assertIsNone(result.crop_image_sha256)
        self.assertEqual(agent.model.generate.call_count, 2)

    def test_agent_atomic_token_only_observed_loses_evidence_authority(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = Mock()
        agent.model.generate.side_effect = [
            "observed",
            '{"landmark_label":null,"landmark_bbox_2d":null}',
        ]
        agent.img_to_base64 = Mock(return_value="image")

        result = agent.query_atomic_landmark_observation(
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            landmark="table",
            search_region="bathroom",
            heading_sector="forward",
        )

        self.assertEqual(result.visibility, "unknown")
        self.assertEqual(result.unknown_reason, "ambiguous")
        self.assertFalse(result.positive_grounded)

    def test_atomic_contract_has_no_navigation_authority(self):
        observation = parse_atomic_landmark_observation({
            "visibility": "not_observed",
            "unknown_reason": None,
            "reasoning": "The visible bathroom sector contains no table.",
        })
        self.assertEqual(observation.visibility, "not_observed")
        self.assertTrue(observation.determinate)

        for forbidden in ("action", "target", "bbox_2d", "todos", "ask", "stop"):
            with self.subTest(forbidden=forbidden):
                with self.assertRaises(AtomicLandmarkObservationError):
                    parse_atomic_landmark_observation({
                        "visibility": "not_observed",
                        "unknown_reason": None,
                        forbidden: "forbidden",
                    })

    def test_unknown_requires_typed_reason(self):
        with self.assertRaises(AtomicLandmarkObservationError):
            parse_atomic_landmark_observation({"visibility": "unknown"})
        ambiguous = parse_atomic_landmark_observation({
            "visibility": "unknown",
            "unknown_reason": "ambiguous",
            "reasoning": "A partial candidate is occluded.",
        })
        self.assertFalse(ambiguous.determinate)


class VisualReobservationWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalTaskStateStore()
        self.store.start_episode("7", "Enter the bathroom and find the table")
        self.store.install_todos([
            {"content": "Enter the bathroom", "status": "completed", "result": "inside"},
            {"content": "Find the table", "status": "pending", "result": ""},
        ])
        self.workflow = VisualReobservationWorkflow(self.store)
        self.workflow.start("table", "bathroom")

    def record(self, heading, visibility="unknown", position=(10, 20)):
        return self.workflow.record_observation(
            position_bucket=position,
            heading_sector=heading,
            spatial_revision=self.store.state.spatial_revision,
            visibility=visibility,
            unknown_reason=("not_testable" if visibility == "unknown" else None),
            frame_id=f"frame:{position}:{heading}",
        )

    def test_duplicate_view_is_not_independent_evidence(self):
        self.record("forward", "not_observed")
        self.record("forward", "not_observed")
        state = self.store.state
        self.assertEqual(len(state.visual_coverage_observations), 1)
        self.assertEqual(state.visual_coverage_determinate_count, 1)

    def test_panorama_is_reused_before_one_local_nbv(self):
        route_before = self.store.state.route_version
        first = self.workflow.next_request(position_bucket=(10, 20))
        self.assertEqual(first.kind, "reuse_panorama")
        self.assertEqual(first.heading_sector, "forward")

        for heading in ("forward", "left", "behind", "right"):
            self.record(heading)
        nbv = self.workflow.next_request(position_bucket=(10, 20))
        self.assertEqual(nbv.kind, "local_next_best_view")
        self.assertEqual(nbv.search_region, "bathroom")
        self.assertFalse(
            self.workflow.accept_pending_position(position_bucket=(10, 20))
        )
        self.assertTrue(
            self.workflow.accept_pending_position(position_bucket=(11, 20))
        )
        exhausted = self.workflow.next_request(position_bucket=(11, 20))
        self.assertEqual(exhausted.kind, "exhausted")
        self.assertEqual(self.store.state.route_version, route_before)

    def test_objective_replacement_invalidates_coverage(self):
        self.record("forward", "not_observed")
        self.store.replace_objective("table", "sink")
        state = self.store.state
        self.assertEqual(state.visual_coverage_observations, ())
        self.assertIsNone(state.visual_coverage_landmark)

    def test_runtime_panorama_then_one_extra_position_is_bounded(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                ENABLED=True, POSITION_BUCKET_CELLS=20
            )
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.landmark_not_observed_detector = SimpleNamespace(landmark="table")
        trainer.landmark_relevance_landmark = "table"
        trainer.instruction = "Enter the bathroom and find the table"
        trainer.agent = SimpleNamespace(
            todo_list=self.store.state.todo_list(),
            query_atomic_landmark_observation=Mock(return_value=(
                AtomicLandmarkObservation(
                    visibility="unknown",
                    unknown_reason="not_testable",
                    reasoning="Occluded view.",
                )
            )),
        )
        trainer._landmark_observation_is_relevant = lambda: True
        trainer._record_landmark_observation = Mock()
        trainer._assess_bounded_landmark_beliefs = Mock()
        trainer._trace = Mock()
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
        )
        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 4)
        self.assertFalse(self.store.state.visual_coverage_extra_position_used)
        self.assertEqual(
            self.store.state.visual_coverage_pending_request["kind"],
            "local_next_best_view",
        )
        route_version = self.store.state.route_version

        for _ in range(2):
            trainer._run_atomic_panorama_verification(
                frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
            )
        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 4)
        self.assertFalse(self.store.state.visual_coverage_extra_position_used)
        waiting_events = [
            call for call in trainer._trace.call_args_list
            if call.args[0]
            == "visual_reobservation_awaiting_navigation_dispatch"
        ]
        self.assertEqual(len(waiting_events), 2)
        self.assertFalse(any(
            call.args[0] == "visual_reobservation_deferred"
            for call in trainer._trace.call_args_list
        ))

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=2, agent_map=(140, 200), search_region="bathroom"
        )
        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 8)
        self.assertTrue(self.store.state.visual_coverage_extra_position_used)
        self.assertEqual(self.store.state.visual_coverage_disposition, "exhausted")
        self.assertEqual(self.store.state.route_version, route_version)

    def test_runtime_unreachable_extra_position_exhausts_after_three_deferrals(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                ENABLED=True, POSITION_BUCKET_CELLS=20
            )
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.landmark_not_observed_detector = SimpleNamespace(landmark="table")
        trainer.landmark_relevance_landmark = "table"
        trainer.instruction = "Enter the bathroom and find the table"
        trainer.agent = SimpleNamespace(
            todo_list=self.store.state.todo_list(),
            query_atomic_landmark_observation=Mock(return_value=(
                AtomicLandmarkObservation(
                    visibility="unknown",
                    unknown_reason="not_testable",
                    reasoning="Occluded view.",
                )
            )),
        )
        trainer._landmark_observation_is_relevant = lambda: True
        trainer._record_landmark_observation = Mock()
        trainer._assess_bounded_landmark_beliefs = Mock()
        trainer._trace = Mock()
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
        )
        for _ in range(3):
            trainer.visual_reobservation_workflow.mark_navigation_attempt(
                target_xy=(140, 200)
            )
            trainer._run_atomic_panorama_verification(
                frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
            )

        state = self.store.state
        self.assertEqual(state.visual_coverage_disposition, "exhausted")
        self.assertEqual(
            state.visual_coverage_pending_request["reason"],
            "next_best_view_not_reached",
        )
        self.assertEqual(
            state.visual_coverage_pending_request["deferred_attempts"], 3
        )
        self.assertFalse(state.visual_coverage_extra_position_used)
        trainer._assess_bounded_landmark_beliefs.assert_called_once()

    def test_pending_nbv_does_not_consume_deferral_before_dispatch(self):
        for heading in ("forward", "left", "behind", "right"):
            self.record(heading)
        self.workflow.next_request(position_bucket=(10, 20))

        self.assertEqual(self.workflow.defer_pending_position(), (0, False))
        request = self.store.state.visual_coverage_pending_request
        self.assertNotIn("deferred_attempts", request)

    def test_dispatched_nbv_navigation_has_shared_total_action_budget(self):
        for heading in ("forward", "left", "behind", "right"):
            self.record(heading)
        self.workflow.next_request(position_bucket=(10, 20))
        self.workflow.mark_navigation_attempt(
            target_xy=(120, 200), start_action_count=100
        )

        self.assertFalse(self.workflow.navigation_action_budget_exhausted(
            current_action_count=119
        ))
        self.assertTrue(self.workflow.navigation_action_budget_exhausted(
            current_action_count=120
        ))

        self.assertEqual(self.workflow.defer_pending_position(), (1, False))
        request = self.store.state.visual_coverage_pending_request
        self.assertEqual(request["navigation_start_action_count"], 100)
        self.workflow.mark_navigation_attempt(
            target_xy=(121, 200), start_action_count=120
        )
        self.assertTrue(self.workflow.navigation_action_budget_exhausted(
            current_action_count=120
        ))

        self.assertEqual(
            self.workflow.defer_pending_position(
                exhausted_reason=(
                    "next_best_view_navigation_budget_exhausted"
                )
            ),
            (2, True),
        )
        state = self.store.state
        self.assertEqual(state.visual_coverage_disposition, "exhausted")
        self.assertEqual(
            state.visual_coverage_pending_request["reason"],
            "next_best_view_navigation_budget_exhausted",
        )

    def test_dispatched_nbv_uses_precision_arrival(self):
        request = {
            "kind": "local_next_best_view",
            "landmark": "table",
            "search_region": "bathroom",
            "origin_position_bucket": (10, 20),
            "navigation_attempted": True,
            "target_xy": (203, 318),
        }

        self.assertTrue(
            LaViRA._precision_navigation_active(False, None, request)
        )

    def test_dispatched_nbv_arrives_at_new_position_bucket(self):
        request = {
            "kind": "local_next_best_view",
            "origin_position_bucket": (11, 7),
            "navigation_attempted": True,
        }

        self.assertFalse(LaViRA._local_nbv_position_reached(
            agent_map=(239, 159),
            pending_visual_observation_request=request,
            bucket_cells=20,
        ))
        self.assertTrue(LaViRA._local_nbv_position_reached(
            agent_map=(234, 139),
            pending_visual_observation_request=request,
            bucket_cells=20,
        ))

    def test_existing_navigation_target_is_bound_to_pending_nbv_once(self):
        self.store.set_visual_observation_request({
            "kind": "local_next_best_view",
            "landmark": "table",
            "search_region": "bathroom",
            "origin_position_bucket": (10, 20),
        })
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.navigation_action_count = 7
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                POSITION_BUCKET_CELLS=20
            )
        )
        trainer._trace = Mock()

        self.assertTrue(trainer._bind_pending_local_nbv_navigation(
            agent_map=(200, 400), target_map=(208, 412)
        ))
        self.assertFalse(trainer._bind_pending_local_nbv_navigation(
            agent_map=(201, 401), target_map=(208, 412)
        ))

        request = (
            trainer.task_state_store.state.visual_coverage_pending_request
        )
        self.assertTrue(request["navigation_attempted"])
        self.assertEqual(request["target_xy"], (208, 412))
        self.assertEqual(request["navigation_start_action_count"], 7)
        trainer._trace.assert_called_once_with(
            "visual_reobservation_navigation_dispatched",
            origin_agent_map=[200, 400],
            target_map=[208, 412],
            distance_cells=np.linalg.norm(np.asarray((8, 12))),
            max_distance_cells=20,
            navigation_start_action_count=7,
            objective_id=trainer.task_state_store.state.objective_id,
            route_version=trainer.task_state_store.state.route_version,
        )

    def test_closed_coverage_suppresses_visual_search_prompts(self):
        for heading in ("forward", "left", "behind", "right"):
            self.record(heading, "not_observed")
        self.workflow.next_request(position_bucket=(10, 20))
        self.workflow.mark_navigation_attempt(target_xy=(140, 200))
        self.workflow.defer_pending_position(
            exhausted_reason="next_best_view_navigation_budget_exhausted"
        )
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.landmark_mismatch_recovery = None
        trainer.dialogue_recovery = None
        trainer.landmark_mismatch_verification_workflow = Mock()
        trainer.landmark_mismatch_verification_workflow.pending_directive.return_value = (
            SimpleNamespace(prompt_context="continue legacy visual search")
        )
        trainer.vision_observation_quality_tracker = Mock()
        trainer.vision_observation_quality_tracker.prompt_context.return_value = (
            "continue unknown-quality visual search"
        )

        self.assertIsNone(trainer._recovery_prompt_context())

    def test_local_nbv_target_is_bounded_to_one_position_bucket(self):
        target, original_distance, bounded = LaViRA._bound_local_nbv_target(
            agent_xy=(151, 308),
            target_xy=(228, 277),
            max_distance_cells=20,
        )

        self.assertTrue(bounded)
        self.assertGreater(original_distance, 80)
        self.assertLessEqual(
            np.linalg.norm(np.asarray(target) - np.asarray((151, 308))),
            20,
        )

    def test_nearby_nbv_target_is_unchanged(self):
        target, distance, bounded = LaViRA._bound_local_nbv_target(
            agent_xy=(100, 100),
            target_xy=(112, 105),
            max_distance_cells=20,
        )

        self.assertEqual(target, (112, 105))
        self.assertAlmostEqual(distance, 13.0)
        self.assertFalse(bounded)

    def test_exhausted_coverage_closes_only_visual_subflow(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.visual_reobservation_workflow.mark_extra_position_used()
        trainer.task_state_store.set_visual_observation_request({
            "kind": "exhausted",
            "landmark": "table",
            "search_region": "bathroom",
        })
        trainer._trace = Mock()
        trainer._calculate_metric = Mock()
        infos = {"metric": "value"}

        self.assertFalse(trainer._close_exhausted_visual_search(infos))
        trainer._calculate_metric.assert_not_called()
        payload = trainer._trace.call_args.kwargs
        self.assertFalse(payload["todo_progress_grounded"])
        self.assertFalse(payload["task_success_claimed"])
        self.assertFalse(payload["episode_terminated"])
        self.assertTrue(
            trainer.task_state_store.state
            .visual_coverage_pending_request["closure_reported"]
        )

        trainer._trace.reset_mock()
        self.assertFalse(trainer._close_exhausted_visual_search(infos))
        trainer._trace.assert_not_called()

    def test_active_visual_discriminator_vetoes_terminal_failure(self):
        self.store.set_visual_observation_request({
            "kind": "local_next_best_view",
            "landmark": "table",
            "search_region": "bathroom",
            "origin_position_bucket": (10, 20),
            "deferred_attempts": 1,
        })
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.current_episode_id = "7"
        trainer.terminal_stop_workflow = Mock()
        trainer._trace = Mock()
        trainer.pending_terminal_verification_request = object()
        trainer.canonical_terminal_goal_region_label = "table"
        trainer.terminal_verification_start_action_count = 3
        trainer.pending_terminal_stop_bbox = {"target": "table"}
        trainer.pending_terminal_visual_evidence_id = "evidence:visual"
        trainer.pending_terminal_source_image_sha256 = "frame"

        deferred = (
            trainer._defer_terminal_for_active_visual_discriminator(
                proposal_id="proposal:stop:3",
                trace_event=(
                    "terminal_failure_deferred_for_visual_discriminator"
                ),
            )
        )

        self.assertTrue(deferred)
        trainer.terminal_stop_workflow.reset_episode.assert_called_once_with("7")
        self.assertIsNone(trainer.pending_terminal_verification_request)
        self.assertIsNone(trainer.pending_terminal_stop_bbox)
        trainer._trace.assert_called_once_with(
            "terminal_failure_deferred_for_visual_discriminator",
            proposal_id="proposal:stop:3",
            request_kind="local_next_best_view",
            deferred_attempts=1,
        )

    def test_exhausted_visual_discriminator_does_not_veto_terminal_failure(self):
        self.store.set_visual_observation_request({
            "kind": "exhausted",
            "landmark": "table",
            "search_region": "bathroom",
            "reason": "next_best_view_not_reached",
            "deferred_attempts": 3,
        })
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)

        self.assertFalse(
            trainer._defer_terminal_for_active_visual_discriminator(
                proposal_id="proposal:stop:4",
                trace_event=(
                    "terminal_failure_deferred_for_visual_discriminator"
                ),
            )
        )

    def test_completed_target_still_requires_atomic_identity_check(self):
        store = CanonicalTaskStateStore()
        store.start_episode("7", "Go out the door and wait at the piano")
        store.install_todos([
            {"content": "Go out the door", "status": "completed", "result": "outside"},
            {"content": "Wait at the piano", "status": "completed", "result": "language claim"},
        ])
        trainer = LaViRA.__new__(LaViRA)
        trainer.landmark_not_observed_detector = SimpleNamespace(
            landmark="piano"
        )
        trainer.landmark_relevance_landmark = "piano"
        trainer.task_state_store = RecoveryExecutionWorkflow(store)
        trainer.agent = SimpleNamespace(todo_list=store.state.todo_list())

        self.assertTrue(trainer._atomic_visual_is_relevant())
        store.start_visual_coverage(
            landmark="piano", search_region="door"
        )
        store.complete_visual_coverage()
        self.assertFalse(trainer._atomic_visual_is_relevant())

    def test_active_visual_discriminator_vetoes_supported_stop(self):
        self.store.set_visual_observation_request({
            "kind": "reuse_panorama",
            "landmark": "piano",
            "search_region": "door",
            "deferred_attempts": 0,
        })
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.current_episode_id = "7"
        trainer.terminal_stop_workflow = Mock()
        trainer._trace = Mock()
        trainer.pending_terminal_verification_request = None
        trainer.canonical_terminal_goal_region_label = "piano"
        trainer.terminal_verification_start_action_count = None
        trainer.pending_terminal_stop_bbox = None
        trainer.pending_terminal_visual_evidence_id = None
        trainer.pending_terminal_source_image_sha256 = None

        deferred = trainer._defer_terminal_for_active_visual_discriminator(
            proposal_id="proposal:stop:supported",
            trace_event="terminal_stop_deferred_for_visual_discriminator",
        )

        self.assertTrue(deferred)
        trainer._trace.assert_called_once_with(
            "terminal_stop_deferred_for_visual_discriminator",
            proposal_id="proposal:stop:supported",
            request_kind="reuse_panorama",
            deferred_attempts=0,
        )

    def test_runtime_grounded_observed_landmark_stops_without_extra_search(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                ENABLED=True, POSITION_BUCKET_CELLS=20
            )
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.landmark_not_observed_detector = SimpleNamespace(landmark="table")
        trainer.landmark_relevance_landmark = "table"
        trainer.instruction = "Enter the bathroom and find the table"
        trainer.agent = SimpleNamespace(
            todo_list=self.store.state.todo_list(),
            query_atomic_landmark_observation=Mock(return_value=(
                AtomicLandmarkObservation(
                    visibility="observed",
                    unknown_reason=None,
                    reasoning="The table is visible.",
                    landmark_bbox=NormalizedBoundingBox(100, 200, 700, 800),
                    source_image_sha256="a" * 64,
                    positive_semantically_verified=True,
                )
            )),
        )
        trainer._landmark_observation_is_relevant = lambda: True
        trainer._record_landmark_observation = Mock()
        trainer._assess_bounded_landmark_beliefs = Mock()
        trainer._trace = Mock()
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
        )
        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=2, agent_map=(140, 200), search_region="bathroom"
        )

        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 1)
        self.assertEqual(self.store.state.visual_coverage_disposition, "sufficient")
        trainer._assess_bounded_landmark_beliefs.assert_called_once_with()

    def test_runtime_token_only_observed_continues_bounded_search(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                ENABLED=True, POSITION_BUCKET_CELLS=20
            )
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.landmark_not_observed_detector = SimpleNamespace(landmark="table")
        trainer.landmark_relevance_landmark = "table"
        trainer.instruction = "Enter the bathroom and find the table"
        trainer.agent = SimpleNamespace(
            todo_list=self.store.state.todo_list(),
            query_atomic_landmark_observation=Mock(return_value=(
                AtomicLandmarkObservation(
                    visibility="observed",
                    unknown_reason=None,
                    reasoning="Token-only claim.",
                )
            )),
        )
        trainer._landmark_observation_is_relevant = lambda: True
        trainer._record_landmark_observation = Mock()
        trainer._assess_bounded_landmark_beliefs = Mock()
        trainer._trace = Mock()
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
        )

        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 4)
        self.assertEqual(
            self.store.state.visual_coverage_pending_request["kind"],
            "local_next_best_view",
        )
        trainer._record_landmark_observation.assert_not_called()

    def test_runtime_negative_requires_one_new_position_then_exhausts(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(
                ENABLED=True, POSITION_BUCKET_CELLS=20
            )
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.visual_reobservation_workflow = VisualReobservationWorkflow(
            trainer.task_state_store
        )
        trainer.landmark_not_observed_detector = SimpleNamespace(landmark="table")
        trainer.landmark_relevance_landmark = "table"
        trainer.instruction = "Enter the bathroom and find the table"
        trainer.agent = SimpleNamespace(
            todo_list=self.store.state.todo_list(),
            query_atomic_landmark_observation=Mock(return_value=(
                AtomicLandmarkObservation(
                    visibility="not_observed",
                    unknown_reason=None,
                    reasoning="No table in this visible sector.",
                )
            )),
        )
        trainer._landmark_observation_is_relevant = lambda: True
        trainer._record_landmark_observation = Mock(return_value=SimpleNamespace(
            negative_quorum_met=False
        ))
        trainer._assess_bounded_landmark_beliefs = Mock()
        trainer._trace = Mock()
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4

        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=1, agent_map=(100, 200), search_region="bathroom"
        )
        self.assertEqual(
            self.store.state.visual_coverage_pending_request["kind"],
            "local_next_best_view",
        )
        trainer._run_atomic_panorama_verification(
            frames, waypoint_id=2, agent_map=(140, 200), search_region="bathroom"
        )

        self.assertEqual(trainer.agent.query_atomic_landmark_observation.call_count, 8)
        self.assertTrue(self.store.state.visual_coverage_extra_position_used)
        self.assertEqual(self.store.state.visual_coverage_disposition, "exhausted")

    def test_target_selection_reuses_latest_panorama_before_va_stop(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(ENABLED=True)
        )
        frames = [{"rgb": np.zeros((4, 4, 3), dtype=np.uint8)}] * 4
        trainer.visited_targets = [{
            "panorama_frames": frames,
            "search_region": "bathroom",
        }]
        trainer._atomic_visual_is_relevant = Mock(return_value=True)
        trainer._run_atomic_panorama_verification = Mock()

        trainer._run_atomic_target_selection_verification(agent_map=(80, 120))

        trainer._run_atomic_panorama_verification.assert_called_once_with(
            frames,
            waypoint_id=0,
            agent_map=(80, 120),
            search_region="bathroom",
        )

    def test_atomic_relevance_requires_immediate_route_predecessor(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.landmark_not_observed_detector = SimpleNamespace(
            landmark="table"
        )
        trainer.landmark_relevance_landmark = "table"
        trainer.agent = SimpleNamespace(todo_list=[
            {"content": "Enter bedroom", "status": "completed"},
            {"content": "Enter bathroom", "status": "pending"},
            {"content": "Find table", "status": "pending"},
        ])
        self.assertFalse(trainer._atomic_visual_is_relevant())
        trainer.agent.todo_list[1]["status"] = "completed"
        self.assertTrue(trainer._atomic_visual_is_relevant())

    def test_runtime_arrival_bridge_opens_frontier_with_bound_evidence(self):
        store = CanonicalTaskStateStore()
        store.start_episode("10", "Enter room, pass chandelier, find piano")
        store.install_todos([
            {"content": "Enter living room", "status": "completed", "result": "inside"},
            {"content": "Walk under the chandelier", "status": "pending", "result": ""},
            {"content": "Wait next to the grand piano", "status": "pending", "result": ""},
        ])
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(ENABLED=True)
        )
        trainer.task_state_store = RecoveryExecutionWorkflow(store)
        trainer.landmark_not_observed_detector = SimpleNamespace(
            landmark="grand piano"
        )
        trainer.landmark_relevance_landmark = "grand piano"
        trainer.agent = SimpleNamespace(todo_list=store.state.todo_list())
        trainer.visited_targets = [{
            "proposal_id": "proposal:10:vision:1",
            "objective_id": store.state.objective_id,
            "route_version": store.state.route_version,
            "description": "central area under the chandelier",
        }]
        trainer._trace = Mock()

        self.assertTrue(trainer._ground_arrived_landmark_prerequisite())
        self.assertTrue(trainer._atomic_visual_is_relevant())
        self.assertEqual(
            trainer._trace.call_args.args[0],
            "route_prerequisite_grounded_from_arrival",
        )

    def test_runtime_arrival_bridge_ignores_stale_route_evidence(self):
        store = CanonicalTaskStateStore()
        store.start_episode("10", "Enter room, pass chandelier, find piano")
        store.install_todos([
            {"content": "Enter living room", "status": "completed", "result": "inside"},
            {"content": "Walk under the chandelier", "status": "pending", "result": ""},
            {"content": "Wait next to the grand piano", "status": "pending", "result": ""},
        ])
        stale = store.state
        workflow = RecoveryExecutionWorkflow(store)
        workflow.replace_confirmed_objective("piano", "bathroom")
        trainer = LaViRA.__new__(LaViRA)
        trainer.config = SimpleNamespace(
            ATOMIC_VISUAL_VERIFICATION=SimpleNamespace(ENABLED=True)
        )
        trainer.task_state_store = workflow
        trainer.landmark_not_observed_detector = SimpleNamespace(
            landmark="grand piano"
        )
        trainer.landmark_relevance_landmark = "grand piano"
        trainer.agent = SimpleNamespace(todo_list=store.state.todo_list())
        trainer.visited_targets = [{
            "proposal_id": "proposal:10:vision:1",
            "objective_id": stale.objective_id,
            "route_version": stale.route_version,
            "description": "central area under the chandelier",
        }]
        trainer._trace = Mock()

        self.assertFalse(trainer._ground_arrived_landmark_prerequisite())
        self.assertEqual(store.state.todos[1]["status"], "pending")
        self.assertEqual(
            trainer._trace.call_args.args[0],
            "stale_route_prerequisite_arrival_ignored",
        )


if __name__ == "__main__":
    unittest.main()
