import unittest
from types import SimpleNamespace

from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
    create_scripted_dialogue_recovery,
)
from vlnce_baselines.lavira_main import LaViRA


class DialogueRecoveryTest(unittest.TestCase):
    def test_confirmed_answer_becomes_active_instruction_and_todo(self):
        dialogue = DialogueRecovery(
            "treadmill",
            ScriptedHumanHelpProvider("second sink"),
            trust_answer=True,
        )
        turn = dialogue.ask_for_help()
        trainer = LaViRA.__new__(LaViRA)
        trainer.instruction = "Walk past the treadmill and wait there."
        trainer.agent = SimpleNamespace(
            todo_list=[
                {"content": "Wait by treadmill", "status": "pending", "result": ""}
            ]
        )
        traces = []
        trainer._trace = lambda event, **payload: traces.append((event, payload))

        self.assertTrue(trainer._apply_confirmed_instruction_patch(turn))
        self.assertEqual(
            trainer.instruction,
            "Walk past the second sink and wait there.",
        )
        self.assertEqual(trainer.agent.todo_list[0]["content"], "Wait by second sink")
        self.assertTrue(turn.execution_target_applied)
        self.assertFalse(trainer._apply_confirmed_instruction_patch(turn))
        self.assertEqual(
            [event for event, _ in traces],
            [
                "confirmed_instruction_patch_applied",
                "canonical_task_state_committed",
            ],
        )
        self.assertEqual(
            traces[1][1]["objective_id"],
            traces[0][1]["objective_id"],
        )

    def test_question_preparation_has_no_provider_side_effect(self):
        class RecordingProvider:
            replacement_landmark = "lounge chairs"

            def __init__(self):
                self.questions = []

            def answer(self, question):
                self.questions.append(question)
                return "Use lounge chairs instead."

        provider = RecordingProvider()
        dialogue = DialogueRecovery("red sofa", provider)

        question = dialogue.prepare_question()

        self.assertEqual(provider.questions, [])
        self.assertEqual(dialogue.turns, [])
        turn = dialogue.answer_prepared_question(question)
        self.assertEqual(provider.questions, [question])
        self.assertEqual(turn.question, question)

    def test_stale_prepared_question_is_rejected_before_provider_call(self):
        class RecordingProvider:
            replacement_landmark = "lounge chairs"

            def __init__(self):
                self.questions = []

            def answer(self, question):
                self.questions.append(question)
                return "Use lounge chairs instead."

        provider = RecordingProvider()
        dialogue = DialogueRecovery("red sofa", provider)

        with self.assertRaisesRegex(ValueError, "no longer current"):
            dialogue.answer_prepared_question("a different question")

        self.assertEqual(provider.questions, [])
        self.assertEqual(dialogue.turns, [])

    def test_ask_updates_trusted_facts(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )

        turn = dialogue.ask_for_help()

        self.assertIn("red sofa", turn.question)
        self.assertIn("lounge chairs", turn.answer)
        self.assertTrue(dialogue.resolved)
        self.assertIn("provisional evidence", dialogue.prompt_context())
        self.assertIn("lounge chairs", dialogue.prompt_context())
        self.assertIn("Structured recovery objective", dialogue.prompt_context())
        self.assertIn(
            "replacement_landmark: lounge chairs",
            dialogue.prompt_context(),
        )
        self.assertIn("next_information_goal", dialogue.prompt_context())
        self.assertIn("ordered_route_rule", dialogue.prompt_context())
        self.assertIn(
            "replacement landmark alone is not evidence",
            dialogue.prompt_context(),
        )
        self.assertIn("stop_proposal_condition", dialogue.prompt_context())
        self.assertIn("stop_authorization_condition", dialogue.prompt_context())
        self.assertIn("a model STOP is only a proposal", dialogue.prompt_context())
        self.assertEqual(turn.fact_status, "provisional")
        self.assertEqual(
            turn.instruction_patch.unreliable_landmark, "red sofa"
        )
        self.assertEqual(
            turn.instruction_patch.replacement_landmark, "lounge chairs"
        )
        self.assertEqual(turn.instruction_patch.source, "user")
        self.assertEqual(
            turn.instruction_patch.provenance, "dialogue_clarification"
        )

    def test_resolved_dialogue_does_not_ask_twice(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()

        self.assertIsNone(dialogue.ask_for_help())
        self.assertEqual(len(dialogue.turns), 1)

    def test_factory_keeps_oracle_out_when_disabled(self):
        self.assertIsNone(
            create_scripted_dialogue_recovery(
                False, "red sofa", "lounge chairs"
            )
        )
        self.assertIsInstance(
            create_scripted_dialogue_recovery(
                True, "red sofa", "lounge chairs"
            ),
            DialogueRecovery,
        )

    def test_question_budget_must_be_positive(self):
        with self.assertRaisesRegex(ValueError, "at least 1"):
            DialogueRecovery(
                "red sofa",
                ScriptedHumanHelpProvider("lounge chairs"),
                max_questions=0,
            )

    def test_execution_validation_confirms_or_rolls_back_fact(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()
        outcome = dialogue.validate_execution(False)

        self.assertEqual(dialogue.turns[-1].fact_status, "rolled_back")
        self.assertNotIn("lounge chairs", dialogue.prompt_context())
        self.assertEqual(outcome.next_action, "safe_terminate")
        self.assertFalse(dialogue.resolved)

    def test_execution_timeout_rolls_back_only_at_bounded_deadline(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()
        dialogue.start_execution(100)

        self.assertIsNone(dialogue.validate_execution_timeout(249, 150))
        outcome = dialogue.validate_execution_timeout(250, 150)

        self.assertEqual(outcome.next_action, "safe_terminate")
        self.assertEqual(dialogue.active_fact_status, "rolled_back")
        self.assertIsNone(dialogue.execution_started_step)

    def test_trusted_answer_is_immediately_confirmed_and_never_times_out(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            trust_answer=True,
        )

        turn = dialogue.ask_for_help()
        dialogue.start_execution(100)

        self.assertEqual(turn.fact_status, "confirmed")
        self.assertIn("confirmed evidence", dialogue.prompt_context())
        self.assertIn("authoritative", dialogue.prompt_context())
        self.assertIn("changes only the terminal landmark", dialogue.prompt_context())
        self.assertIn("follow the route turn first", dialogue.prompt_context())
        self.assertNotIn("ordered_route_rule", dialogue.prompt_context())
        self.assertNotIn("Structured recovery objective", dialogue.prompt_context())
        self.assertIsNone(dialogue.execution_started_step)
        self.assertIsNone(dialogue.validate_execution_timeout(500, 0))

    def test_confirmed_answer_cannot_time_out(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()
        dialogue.start_execution(100)
        dialogue.validate_clarification_observation("observed")

        self.assertIsNone(dialogue.validate_execution_timeout(300, 150))

    def test_failed_validation_can_requery_with_remaining_budget(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=2,
        )
        dialogue.ask_for_help()

        outcome = dialogue.validate_execution(False, can_requery=True)
        second_turn = dialogue.ask_for_help()

        self.assertEqual(outcome.next_action, "requery")
        self.assertEqual(second_turn.question_index, 2)
        self.assertEqual(dialogue.question_budget_remaining, 0)

    def test_failed_validation_fails_when_budget_is_exhausted(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=1,
        )
        dialogue.ask_for_help()

        outcome = dialogue.validate_execution(False, can_requery=True)

        self.assertEqual(outcome.next_action, "safe_terminate")
        self.assertEqual(
            outcome.terminal_reason,
            "clarification_budget_exhausted",
        )
        self.assertIsNone(dialogue.ask_for_help())

    def test_questions_become_more_specific_before_third_failure(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=3,
        )

        first = dialogue.ask_for_help()
        dialogue.validate_execution(False, can_requery=True)
        second = dialogue.ask_for_help()
        dialogue.validate_execution(False, can_requery=True)
        third = dialogue.ask_for_help()
        outcome = dialogue.validate_execution(False, can_requery=True)

        self.assertIn("What landmark or location", first.question)
        self.assertIn("relative to the route", second.question)
        self.assertIn("turn direction", third.question)
        self.assertEqual(outcome.next_action, "safe_terminate")
        self.assertEqual(
            outcome.terminal_reason,
            "clarification_budget_exhausted",
        )

    def test_successful_validation_confirms_and_continues(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()

        outcome = dialogue.validate_execution(True)

        self.assertEqual(dialogue.turns[-1].fact_status, "confirmed")
        self.assertEqual(outcome.next_action, "continue")

    def test_direct_replacement_observation_confirms_provisional_patch(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        turn = dialogue.ask_for_help()

        unknown = dialogue.validate_clarification_observation("unknown")
        observed = dialogue.validate_clarification_observation("observed")

        self.assertIsNone(unknown)
        self.assertEqual(turn.fact_status, "confirmed")
        self.assertEqual(observed.next_action, "continue")
        self.assertFalse(dialogue.has_provisional_patch)
        self.assertIn("confirmed evidence", dialogue.prompt_context())

    def test_label_observation_stays_provisional_without_goal_region_support(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        turn = dialogue.ask_for_help()

        observed = dialogue.validate_clarification_observation(
            "observed",
            goal_region_supported=False,
        )

        self.assertEqual(turn.fact_status, "provisional")
        self.assertTrue(turn.replacement_observed)
        self.assertFalse(observed.success)
        self.assertEqual(observed.next_action, "gather_evidence")
        self.assertIn("instance/goal-region", dialogue.prompt_context())

        confirmed = dialogue.validate_clarification_observation(
            "observed",
            goal_region_supported=True,
        )
        self.assertTrue(confirmed.success)
        self.assertEqual(turn.fact_status, "confirmed")

    def test_repeated_ungrounded_observation_is_not_revalidated(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()

        first = dialogue.validate_clarification_observation(
            "observed",
            goal_region_supported=False,
        )
        repeated = dialogue.validate_clarification_observation(
            "observed",
            goal_region_supported=False,
        )

        self.assertIsNotNone(first)
        self.assertIsNone(repeated)
        self.assertTrue(dialogue.has_provisional_patch)

    def test_confirmed_patch_is_not_rolled_back_by_episode_failure(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        dialogue.ask_for_help()
        dialogue.validate_clarification_observation("observed")

        outcome = dialogue.validate_execution(False)

        self.assertEqual(dialogue.turns[-1].fact_status, "confirmed")
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.next_action, "continue")

    def test_unobserved_clarification_at_stop_requeries_before_terminal(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=2,
        )
        first_turn = dialogue.ask_for_help()

        outcome = dialogue.validate_stop_proposal("not_observed")
        second_turn = dialogue.ask_for_help()

        self.assertEqual(first_turn.fact_status, "rolled_back")
        self.assertEqual(outcome.next_action, "requery")
        self.assertEqual(second_turn.question_index, 2)
        self.assertIn("previous clarification", second_turn.question)

    def test_observed_clarification_at_stop_confirms_before_terminal(self):
        dialogue = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
        )
        turn = dialogue.ask_for_help()

        outcome = dialogue.validate_stop_proposal("observed")

        self.assertEqual(turn.fact_status, "confirmed")
        self.assertEqual(outcome.next_action, "continue")


if __name__ == "__main__":
    unittest.main()
