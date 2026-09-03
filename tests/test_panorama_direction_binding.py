import unittest

import numpy as np

from vlnce_baselines.lavira_main import VLMReasoningAgent


class CapturingModel:
    def __init__(self):
        self.messages = None
        self.temperature = None

    def generate(self, messages, **kwargs):
        self.messages = messages
        self.temperature = kwargs.get("temperature")
        return """{
          "progress_analysis": "inspect views",
          "reasoning_todo": "no update",
          "todo_updates": [],
          "reasoning_action": "continue",
          "expected_landmark_visibility": "unknown",
          "clarification_landmark_visibility": "unknown",
          "action": "navigate to forward"
        }"""


class RouteCorrectionModel:
    def __init__(self):
        self.calls = 0
        self.messages = None

    def generate(self, messages, **kwargs):
        self.calls += 1
        self.messages = messages
        if self.calls == 1:
            return """{
              "progress_analysis": "already in bathroom",
              "reasoning_todo": "complete bedroom early",
              "todo_updates": [{"index": 2, "status": "completed", "result": "inside"}],
              "reasoning_action": "approach wrong sink",
              "expected_landmark_visibility": "unknown",
              "clarification_landmark_visibility": "observed",
              "action": "navigate to right"
            }"""
        return """{
          "progress_analysis": "return to unresolved turn",
          "reasoning_todo": "leave state pending",
          "todo_updates": [{"index": 1, "status": "completed", "result": "unverified"}],
          "reasoning_action": "backtrack",
          "expected_landmark_visibility": "unknown",
          "clarification_landmark_visibility": "unknown",
          "action": "backtrack to 0"
        }"""


class TerminalProgressModel:
    def __init__(self):
        self.calls = 0

    def generate(self, messages, **kwargs):
        self.calls += 1
        return """{
          "progress_analysis": "inside bathroom at confirmed sink",
          "reasoning_todo": "bathroom directly observed",
          "todo_updates": [{"index": 2, "status": "completed", "result": "vanity, shower, and toilet visible"}],
          "reasoning_action": "approach the sink",
          "expected_landmark_visibility": "not_observed",
          "clarification_landmark_visibility": "observed",
          "action": "navigate to forward"
        }"""


class MissingTodoCommitModel:
    def __init__(self):
        self.calls = 0
        self.messages = None

    def generate(self, messages, **kwargs):
        self.calls += 1
        self.messages = messages
        if self.calls == 1:
            return """{
              "progress_analysis": "already inside the kitchen",
              "reasoning_todo": "Items 0-1 are effectively completed",
              "todo_updates": [],
              "reasoning_action": "continue through the kitchen",
              "expected_landmark_visibility": "not_observed",
              "clarification_landmark_visibility": "unknown",
              "action": "navigate to forward"
            }"""
        return """{
          "progress_analysis": "inside the kitchen",
          "reasoning_todo": "complete the reached kitchen stage with direct visual evidence",
          "todo_updates": [{"index": 1, "status": "completed", "result": "kitchen counters and galley are directly visible"}],
          "reasoning_action": "continue through the kitchen",
          "expected_landmark_visibility": "not_observed",
          "clarification_landmark_visibility": "unknown",
          "action": "navigate to forward"
        }"""


class PanoramaDirectionBindingTest(unittest.TestCase):
    def test_completion_claim_without_structured_update_is_requeried(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = MissingTodoCommitModel()
        agent.todo_list = [
            {"content": "exit room", "status": "completed", "result": "hallway visible"},
            {"content": "reach kitchen", "status": "pending", "result": ""},
            {"content": "exit kitchen", "status": "pending", "result": ""},
        ]
        agent.decision_replay = None
        agent.latest_output = {}
        frames = [
            {"rgb": np.zeros((2, 2, 3), dtype=np.uint8)}
            for _ in range(4)
        ]

        result = agent.navigate_or_backtrack(
            "exit room, reach kitchen, exit kitchen",
            [{"step": 12, "panorama_frames": frames}],
        )

        self.assertEqual(agent.model.calls, 2)
        self.assertTrue(result["todo_commit_correction_requested"])
        self.assertEqual(agent.todo_list[1]["status"], "completed")
        correction = agent.model.messages[0]["content"][-1]["text"]
        self.assertIn("structured todo_updates", correction)

    def test_second_terminal_encounter_cannot_bypass_pending_route(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = TerminalProgressModel()
        agent.todo_list = [
            {"content": "take right", "status": "completed", "result": "done"},
            {"content": "take left", "status": "pending", "result": ""},
            {"content": "enter bathroom", "status": "pending", "result": ""},
            {"content": "wait at sink", "status": "pending", "result": ""},
        ]
        agent.decision_replay = None
        agent.latest_output = {}
        agent.route_order_corrections = 1
        frames = [
            {"rgb": np.zeros((2, 2, 3), dtype=np.uint8)}
            for _ in range(4)
        ]

        result = agent.navigate_or_backtrack(
            "enter bathroom and wait at sink",
            [{"step": 12, "panorama_frames": frames}],
            mismatch_recovery_context=(
                "confirmed replacement_landmark: sink\n"
                "ordered_route_rule: preserve order"
            ),
        )

        self.assertEqual(agent.model.calls, 2)
        self.assertNotEqual(agent.todo_list[2]["status"], "completed")
        self.assertTrue(result["route_order_correction"]["triggered"])
        self.assertTrue(
            result["route_order_correction"]["original_action_suppressed"]
        )
    def test_recovery_rejection_suppresses_action_and_requeries(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = RouteCorrectionModel()
        agent.todo_list = [
            {"content": "take left", "status": "completed", "result": "done"},
            {"content": "take right", "status": "pending", "result": ""},
            {"content": "enter bedroom", "status": "pending", "result": ""},
            {"content": "wait at sink", "status": "pending", "result": ""},
        ]
        agent.decision_replay = None
        agent.latest_output = {}
        frames = [
            {"rgb": np.zeros((2, 2, 3), dtype=np.uint8)}
            for _ in range(4)
        ]

        result = agent.navigate_or_backtrack(
            "take right, enter bedroom, wait at sink",
            [
                {"step": 1, "description": "prior", "panorama_frames": frames},
                {"step": 2, "panorama_frames": frames},
            ],
            mismatch_recovery_context=(
                "confirmed replacement_landmark: sink\n"
                "ordered_route_rule: preserve order"
            ),
        )

        self.assertEqual(agent.model.calls, 2)
        self.assertEqual(result["action"], "BACKTRACK")
        self.assertEqual(result["waypoint"], 0)
        self.assertTrue(
            result["route_order_correction"]["original_action_suppressed"]
        )
        self.assertEqual(
            result["route_order_correction"]["earliest_pending_index"], 1
        )
        self.assertEqual(agent.todo_list[1]["status"], "pending")
        self.assertEqual(agent.todo_list[2]["status"], "pending")
        correction = agent.model.messages[0]["content"][-1]["text"]
        self.assertIn("TODO [1] 'take right'", correction)

    def test_route_order_rejection_is_not_recovery_context_dependent(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = RouteCorrectionModel()
        agent.todo_list = [
            {"content": "take left", "status": "completed", "result": "done"},
            {"content": "take right", "status": "pending", "result": ""},
            {"content": "enter bedroom", "status": "pending", "result": ""},
        ]
        agent.decision_replay = None
        agent.latest_output = {}
        frames = [
            {"rgb": np.zeros((2, 2, 3), dtype=np.uint8)}
            for _ in range(4)
        ]

        result = agent.navigate_or_backtrack(
            "take right, enter bedroom",
            [{"step": 1, "description": "prior", "panorama_frames": frames}],
        )

        self.assertEqual(agent.model.calls, 2)
        self.assertTrue(result["route_order_correction"]["triggered"])
        self.assertEqual(agent.todo_list[2]["status"], "pending")

    def test_explicit_ordered_prefix_can_complete_in_one_transaction(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.todo_list = [
            {"content": "enter bedroom", "status": "completed", "result": "inside"},
            {"content": "take left", "status": "pending", "result": ""},
            {"content": "enter bathroom", "status": "pending", "result": ""},
            {"content": "wait at sink", "status": "pending", "result": ""},
        ]

        rejected = agent._apply_todo_updates(
            [
                {"index": 1, "status": "completed", "result": "turned"},
                {"index": 2, "status": "completed", "result": "in bathroom"},
                {"index": 3, "status": "completed", "result": "at sink"},
            ],
        )

        self.assertEqual(rejected, [])
        self.assertEqual(agent.todo_list[1]["status"], "completed")
        self.assertEqual(agent.todo_list[2]["status"], "completed")
        self.assertEqual(agent.todo_list[3]["status"], "completed")

    def test_recovery_accepts_terminal_suffix_across_decisions(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.todo_list = [
            {"content": "enter bedroom", "status": "completed", "result": "inside"},
            {"content": "take left", "status": "completed", "result": "turned"},
            {"content": "enter bathroom", "status": "pending", "result": ""},
            {"content": "wait at sink", "status": "pending", "result": ""},
        ]

        self.assertEqual(
            agent._apply_todo_updates(
                [{"index": 2, "status": "completed", "result": "inside"}],
            ),
            [],
        )
        self.assertEqual(
            agent._apply_todo_updates(
                [{"index": 3, "status": "completed", "result": "at sink"}],
            ),
            [],
        )
        self.assertEqual(agent.todo_list[3]["status"], "completed")

    def test_each_direction_label_immediately_precedes_its_image(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = CapturingModel()
        agent.todo_list = [{"content": "find goal", "status": "pending", "result": ""}]
        agent.decision_replay = None
        agent.latest_output = {}
        frames = [{"rgb": np.full((2, 2, 3), value, dtype=np.uint8)} for value in range(4)]
        visited = [{"step": 12, "panorama_frames": frames}]

        agent.navigate_or_backtrack("find goal", visited)

        content = agent.model.messages[0]["content"]
        labels = [
            "Current FORWARD view",
            "View after turning LEFT",
            "View after turning BEHIND",
            "View after turning RIGHT",
        ]
        for label in labels:
            index = next(i for i, part in enumerate(content) if part.get("text") == label)
            self.assertEqual(content[index + 1]["type"], "image_url")
        self.assertEqual(agent.model.temperature, 0.7)

    def test_recovery_language_decoding_is_deterministic(self):
        agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
        agent.model = CapturingModel()
        agent.todo_list = [
            {"content": "enter bathroom", "status": "pending", "result": ""},
            {"content": "wait at sink", "status": "pending", "result": ""},
        ]
        agent.decision_replay = None
        agent.latest_output = {}
        frames = [
            {"rgb": np.zeros((2, 2, 3), dtype=np.uint8)}
            for _ in range(4)
        ]

        agent.navigate_or_backtrack(
            "enter bathroom and wait at sink",
            [{"step": 12, "panorama_frames": frames}],
            mismatch_recovery_context="confirmed replacement_landmark: sink",
        )

        self.assertEqual(agent.model.temperature, 0)


if __name__ == "__main__":
    unittest.main()
