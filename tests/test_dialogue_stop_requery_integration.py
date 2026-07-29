import unittest

from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
)
from vlnce_baselines.lavira_main import LaViRA


class DialogueStopRequeryIntegrationTest(unittest.TestCase):
    def _trainer(self, max_questions=2):
        trainer = LaViRA.__new__(LaViRA)
        trainer.dialogue_recovery = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=max_questions,
        )
        trainer.dialogue_recovery.ask_for_help()
        trainer.trace_events = []

        def record(event, **payload):
            trainer.trace_events.append((event, payload))

        trainer._trace = record
        return trainer

    def test_failed_stop_validation_requeries_and_cancels_stop(self):
        trainer = self._trainer(max_questions=2)

        allow_stop = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "not_observed",
            }
        )

        events = [event for event, _ in trainer.trace_events]
        validation = trainer.trace_events[0][1]
        requery = trainer.trace_events[-1][1]
        self.assertFalse(allow_stop)
        self.assertEqual(len(trainer.dialogue_recovery.turns), 2)
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "rolled_back",
        )
        self.assertEqual(
            trainer.dialogue_recovery.turns[1].fact_status,
            "provisional",
        )
        self.assertEqual(validation["boundary"], "stop_proposal")
        self.assertEqual(validation["next_action"], "requery")
        self.assertIn("dialogue_requery_executed", events)
        self.assertEqual(requery["question_index"], 2)

    def test_observed_stop_validation_confirms_and_allows_stop(self):
        trainer = self._trainer()

        allow_stop = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "observed",
            }
        )

        self.assertTrue(allow_stop)
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "confirmed",
        )
        self.assertEqual(
            trainer.trace_events[0][1]["next_action"],
            "continue",
        )

    def test_exhausted_budget_safe_terminates(self):
        trainer = self._trainer(max_questions=1)

        allow_stop = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "unknown",
            }
        )

        self.assertTrue(allow_stop)
        self.assertEqual(
            trainer.trace_events[0][1]["next_action"],
            "safe_terminate",
        )
        self.assertNotIn(
            "dialogue_requery_executed",
            [event for event, _ in trainer.trace_events],
        )

    def test_observed_replacement_confirms_before_stop_boundary(self):
        trainer = self._trainer()

        outcome = trainer._validate_dialogue_observation(
            {
                "clarification_landmark_visibility": "observed",
            },
            source="vision_frame",
        )

        self.assertEqual(outcome.next_action, "continue")
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "confirmed",
        )
        event, payload = trainer.trace_events[0]
        self.assertEqual(event, "dialogue_execution_validated")
        self.assertEqual(payload["boundary"], "replacement_observation")
        self.assertEqual(payload["evidence_source"], "vision_frame")


if __name__ == "__main__":
    unittest.main()
