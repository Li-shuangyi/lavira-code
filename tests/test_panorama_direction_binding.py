import unittest

import numpy as np

from vlnce_baselines.lavira_main import VLMReasoningAgent


class CapturingModel:
    def __init__(self):
        self.messages = None

    def generate(self, messages, **_kwargs):
        self.messages = messages
        return """{
          "progress_analysis": "inspect views",
          "reasoning_todo": "no update",
          "todo_updates": [],
          "reasoning_action": "continue",
          "expected_landmark_visibility": "unknown",
          "clarification_landmark_visibility": "unknown",
          "action": "navigate to forward"
        }"""


class PanoramaDirectionBindingTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
