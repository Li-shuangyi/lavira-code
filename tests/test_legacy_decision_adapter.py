import unittest

from vlnce_baselines.evidence.contracts import DecisionKind
from vlnce_baselines.evidence.legacy_adapter import LegacyDecisionAdapter
from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)


class LegacyDecisionAdapterTest(unittest.TestCase):
    def proposal(self, decision, kind):
        return LegacyDecisionAdapter().to_action_proposal(
            decision=decision,
            decision_kind=kind,
            episode_id="7",
            step=3,
            sequence=0,
            belief_id="belief:7:3",
        )

    def test_language_navigation_declares_target_selection_outcome(self):
        proposal = self.proposal(
            {"action": "NAVIGATE", "direction": "left"},
            DecisionKind.LANGUAGE_ACTION,
        )
        self.assertEqual(
            proposal.expected_outcome,
            {"status": "navigation_direction_selected", "direction": "left"},
        )

    def test_vision_navigation_and_stop_declare_executable_outcomes(self):
        navigate = self.proposal(
            {"action": "NAVIGATE", "target": "second sink"},
            DecisionKind.VISION_ACTION,
        )
        stop = self.proposal(
            {"action": "STOP", "target": "sink standing region"},
            DecisionKind.VISION_ACTION,
        )
        self.assertEqual(
            navigate.expected_outcome,
            {"status": "grounded_navigation_target_selected",
             "target": "second sink"},
        )
        self.assertEqual(
            stop.expected_outcome,
            {"status": "episode_terminal", "target": "sink standing region"},
        )

    def test_token_only_positive_has_no_evidence_authority(self):
        observation = LandmarkNotObservedDetector("fireplace").observe(
            "observed", "vision_atomic", "3"
        )

        item = LegacyDecisionAdapter().landmark_observation_to_evidence(
            observation=observation,
            episode_id="1056",
            step=128,
            sequence=0,
            relevant=True,
        )

        self.assertIsNone(item)

    def test_grounded_positive_preserves_bbox_and_frame_provenance(self):
        grounding = {
            "landmark_label": "fireplace",
            "landmark_bbox_2d": (100, 200, 700, 800),
            "source_image_sha256": "c" * 64,
            "positive_semantically_verified": True,
        }
        observation = LandmarkNotObservedDetector("fireplace").observe(
            "observed",
            "vision_atomic",
            "3",
            positive_grounded=True,
            positive_grounding=grounding,
        )

        item = LegacyDecisionAdapter().landmark_observation_to_evidence(
            observation=observation,
            episode_id="1056",
            step=128,
            sequence=0,
            relevant=True,
        )

        self.assertTrue(item.observation["positive_grounded"])
        self.assertEqual(item.provenance["landmark_bbox_2d"], (100, 200, 700, 800))
        self.assertEqual(item.provenance["source_image_sha256"], "c" * 64)


if __name__ == "__main__":
    unittest.main()
