import unittest

from vlnce_baselines.evidence.contracts import DecisionKind
from vlnce_baselines.evidence.legacy_adapter import LegacyDecisionAdapter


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


if __name__ == "__main__":
    unittest.main()
