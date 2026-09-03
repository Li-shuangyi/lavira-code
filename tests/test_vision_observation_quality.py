import unittest
from unittest.mock import Mock

import numpy as np

from vlnce_baselines.evidence.vision_observation_quality import (
    VisionObservationQualityTracker,
    vision_unknown_contract_error,
)
from vlnce_baselines.lavira_main import LaViRA, VLMReasoningAgent


class VisionObservationQualityTest(unittest.TestCase):
    def agent_with_outputs(self, *outputs):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.decision_replay = None
        agent.model = Mock()
        agent.model.generate.side_effect = outputs
        agent.img_to_base64 = Mock(return_value="image")
        agent._bbox_coordinate_instruction = Mock(return_value="pixels")
        agent.va_bbox_format = "pixels"
        agent.visualizer = Mock()
        return agent

    def query(self, agent):
        return agent.query_llm(
            instruction="find the red sofa",
            visited_targets=[{}],
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            width=8,
            height=8,
            current_step=1,
            expected_landmark="red sofa",
        )

    def test_parse_failure_receives_exactly_one_same_frame_repair(self):
        agent = self.agent_with_outputs(
            "not json",
            '{"action":"NAVIGATE","bbox_2d":[0,0,4,4],'
            '"target":"door","expected_landmark_visibility":"unknown",'
            '"expected_landmark_unknown_reason":"not_testable"}',
        )

        result = self.query(agent)

        self.assertEqual(agent.model.generate.call_count, 2)
        self.assertEqual(result["expected_landmark_unknown_reason"], "not_testable")
        self.assertNotIn("vision_parse_repair_exhausted", result)

    def test_repeated_parse_failure_becomes_audited_neutral_fallback(self):
        agent = self.agent_with_outputs("not json", "still not json")

        result = self.query(agent)

        self.assertEqual(agent.model.generate.call_count, 2)
        self.assertEqual(result["expected_landmark_visibility"], "unknown")
        self.assertEqual(result["expected_landmark_unknown_reason"], "parse_failure")
        self.assertTrue(result["vision_parse_repair_exhausted"])

    def test_pending_terminal_todo_repairs_stop_evidence_on_same_frame(self):
        agent = self.agent_with_outputs(
            '{"action":"STOP","bbox_2d":[0,0,4,4],'
            '"target":"doorway standing surface",'
            '"expected_landmark_visibility":"unknown",'
            '"clarification_landmark_visibility":"unknown"}',
            '{"action":"STOP","bbox_2d":[0,0,4,4],'
            '"target":"doorway standing surface",'
            '"expected_landmark_visibility":"unknown",'
            '"clarification_landmark_visibility":"unknown",'
            '"terminal_evidence":{'
            '"landmark_label":"doorway",'
            '"landmark_visible":true,'
            '"landmark_bbox_2d":[100,100,400,900],'
            '"goal_region_label":"doorway standing surface",'
            '"goal_region_visible":true,'
            '"goal_region_bbox_2d":[300,600,700,1000],'
            '"image_alone_proves_agent_in_goal_region":false}}',
        )

        result = agent.query_llm(
            instruction="walk forward and stop at the doorway",
            visited_targets=[{}],
            rgb_image=np.zeros((8, 8, 3), dtype=np.uint8),
            width=8,
            height=8,
            current_step=1,
            terminal_verification_final_todo_completed=False,
            terminal_evidence_enabled=True,
        )

        self.assertEqual(agent.model.generate.call_count, 2)
        correction = agent.model.generate.call_args_list[1].kwargs[
            "messages"
        ][0]["content"][-1]["text"]
        self.assertIn("preserve action STOP", correction)
        self.assertEqual(result["action"], "STOP")
        self.assertEqual(
            result["terminal_evidence"]["goal_region_label"],
            "doorway standing surface",
        )

    def test_unknown_requires_reason_but_determinate_does_not(self):
        self.assertIsNotNone(vision_unknown_contract_error(
            {"expected_landmark_visibility": "unknown"},
            expected_landmark="red sofa",
        ))
        self.assertIsNone(vision_unknown_contract_error(
            {
                "expected_landmark_visibility": "unknown",
                "expected_landmark_unknown_reason": "not_testable",
            },
            expected_landmark="red sofa",
        ))
        self.assertIsNone(vision_unknown_contract_error(
            {"expected_landmark_visibility": "not_observed"},
            expected_landmark="red sofa",
        ))

    def test_indeterminate_states_request_new_view_and_fail_closed(self):
        tracker = VisionObservationQualityTracker(3)
        for reason in ("parse_failure", "not_testable"):
            quality = tracker.observe({
                "expected_landmark_visibility": "unknown",
                "expected_landmark_unknown_reason": reason,
            })
            self.assertTrue(quality.requires_new_viewpoint)
            self.assertFalse(quality.determinate)
            self.assertFalse(quality.source_unavailable)

        quality = tracker.observe({
            "expected_landmark_visibility": "unknown",
            "expected_landmark_unknown_reason": "ambiguous",
        })
        self.assertTrue(quality.source_unavailable)
        self.assertTrue(quality.newly_source_unavailable)
        self.assertIn("different", tracker.prompt_context())
        self.assertIn("do not treat", tracker.prompt_context())

        recovered = tracker.observe({
            "expected_landmark_visibility": "not_observed",
        })
        self.assertTrue(recovered.determinate)
        self.assertFalse(recovered.source_unavailable)
        self.assertEqual(recovered.consecutive_indeterminate, 0)

    def test_runtime_records_unavailable_once_without_negative_evidence(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.vision_observation_quality_tracker = (
            VisionObservationQualityTracker(2)
        )
        trainer._trace = Mock()
        decision = {
            "expected_landmark_visibility": "unknown",
            "expected_landmark_unknown_reason": "ambiguous",
        }

        first = trainer._record_vision_observation_quality(
            decision, relevant=True
        )
        second = trainer._record_vision_observation_quality(
            decision, relevant=True
        )
        third = trainer._record_vision_observation_quality(
            decision, relevant=True
        )

        self.assertFalse(first.determinate)
        self.assertTrue(second.newly_source_unavailable)
        self.assertFalse(third.newly_source_unavailable)
        unavailable = [
            call for call in trainer._trace.call_args_list
            if call.args[0] == "visual_source_unavailable"
        ]
        self.assertEqual(len(unavailable), 1)


if __name__ == "__main__":
    unittest.main()
