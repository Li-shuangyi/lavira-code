import unittest

from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
)
from vlnce_baselines.workflows import RecoveryInteractionWorkflow


class RecoveryInteractionWorkflowTest(unittest.TestCase):
    def test_failed_validation_prepares_next_question(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=3,
        )
        dialogue.ask_for_help()
        workflow = RecoveryInteractionWorkflow(dialogue)

        directive = workflow.evaluate_stop_proposal("not_observed")

        self.assertEqual(directive.validation.next_action, "requery")
        self.assertFalse(directive.should_accept_terminal_action)
        self.assertIn("relative to the route", directive.prepared_question)

    def test_third_failed_validation_terminates_as_failure(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=3,
        )
        workflow = RecoveryInteractionWorkflow(dialogue)
        for _ in range(2):
            dialogue.ask_for_help()
            directive = workflow.evaluate_stop_proposal("not_observed")
            workflow.request_prepared_clarification(
                directive.prepared_question
            )

        directive = workflow.evaluate_stop_proposal("not_observed")

        self.assertTrue(directive.should_accept_terminal_action)
        self.assertIsNone(directive.prepared_question)
        self.assertEqual(
            directive.validation.next_action,
            "safe_terminate",
        )
        self.assertEqual(
            directive.validation.terminal_reason,
            "clarification_budget_exhausted",
        )
        metrics = workflow.apply_terminal_result(
            {
                "success": 1.0,
                "spl": 0.5,
                "sdtw": 0.4,
                "oracle_success": 1.0,
            },
            terminal_reason=directive.validation.terminal_reason,
        )
        self.assertEqual(metrics["success"], 0.0)
        self.assertEqual(metrics["spl"], 0.0)
        self.assertEqual(metrics["sdtw"], 0.0)
        self.assertEqual(metrics["oracle_success"], 1.0)
        self.assertEqual(metrics["failed_clarification_count"], 3)


if __name__ == "__main__":
    unittest.main()
