import unittest
from types import SimpleNamespace

from vlnce_baselines.evidence.contracts import DecisionKind
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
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

    def test_exhausted_budget_records_failure_reason(self):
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
        self.assertEqual(
            trainer.recovery_terminal_reason,
            "clarification_budget_exhausted",
        )
        terminal_events = [
            payload
            for event, payload in trainer.trace_events
            if event == "recovery_terminal_selected"
        ]
        self.assertEqual(len(terminal_events), 1)
        self.assertEqual(
            terminal_events[0]["terminal_reason"],
            "clarification_budget_exhausted",
        )
        self.assertFalse(terminal_events[0]["success"])
        self.assertEqual(
            terminal_events[0]["failed_clarification_count"],
            1,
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

    def test_terminal_mode_keeps_label_observation_provisional(self):
        trainer = self._trainer()
        trainer.terminal_stop_workflow = object()

        outcome = trainer._validate_dialogue_observation(
            {
                "clarification_landmark_visibility": "observed",
            },
            source="vision_frame",
        )

        self.assertEqual(outcome.next_action, "gather_evidence")
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "provisional",
        )

        allow_stop = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "observed",
            },
            goal_region_supported=True,
        )
        self.assertTrue(allow_stop)
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "confirmed",
        )

    def test_repeated_ungrounded_stop_reaches_terminal_geometry(self):
        trainer = self._trainer()
        trainer.terminal_stop_workflow = object()
        trainer._validate_dialogue_observation(
            {
                "clarification_landmark_visibility": "observed",
            },
            source="vision_frame",
        )
        trace_count = len(trainer.trace_events)

        allow_terminal_geometry = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "observed",
            },
            goal_region_supported=False,
        )

        self.assertTrue(allow_terminal_geometry)
        self.assertEqual(len(trainer.trace_events), trace_count)
        self.assertEqual(
            trainer.dialogue_recovery.turns[0].fact_status,
            "provisional",
        )

    def test_positive_landmark_requires_matching_grounded_vision_target(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.landmark_not_observed_detector = SimpleNamespace(
            landmark="red sofa"
        )

        self.assertTrue(
            trainer._vision_landmark_observation_is_grounded(
                {
                    "expected_landmark_visibility": "observed",
                    "target": "red sofa beside the doorway",
                    "width": 120,
                    "height": 80,
                }
            )
        )
        self.assertFalse(
            trainer._vision_landmark_observation_is_grounded(
                {
                    "expected_landmark_visibility": "observed",
                    "target": "doorway",
                    "width": 120,
                    "height": 80,
                }
            )
        )

    def test_requery_uses_interaction_proposal_before_second_answer(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 157
        trainer.dialogue_recovery = DialogueRecovery(
            "red sofa",
            ScriptedHumanHelpProvider("lounge chairs"),
            max_questions=2,
        )
        trainer.evidence_envelope_builder = EvidenceEnvelopeBuilder(
            run_id="run-requery",
            experiment_id="R2",
            gate_policy=InstructionMismatchShadowDecisionGate(),
        )
        trainer.trace_events = []
        trainer._trace = lambda event, **payload: (
            trainer.trace_events.append((event, payload))
        )
        builder = trainer.evidence_envelope_builder
        for source, location, step in (
            ("vision_frame", "0", 80),
            ("language_panorama", "0", 81),
            ("vision_frame", "1", 157),
        ):
            builder.record_landmark_observation(
                observation=SimpleNamespace(
                    landmark="red sofa",
                    source=source,
                    location_id=location,
                    visibility=SimpleNamespace(value="not_observed"),
                ),
                episode_id="312",
                step=step,
                relevant=True,
            )
        aggregate = builder.drain_aggregated_evidence()[0]
        builder.drain_aggregate_hypothesis_transitions()

        first_question = (
            trainer.dialogue_recovery.prepare_question()
        )
        _, first_interaction = builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": 1,
                "question": first_question,
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("wrong landmark",),
                "question_budget_remaining": 2,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction:1",
        )
        first_turn = (
            trainer.dialogue_recovery.answer_prepared_question(
                first_question
            )
        )
        trainer._trace_dialogue_turn(
            first_turn,
            trigger="mismatch_quorum",
            request_already_traced=True,
            proposal_id=first_interaction.proposal.proposal_id,
        )

        trainer.current_step = 212
        trainer._observe_high_level_decision(
            {
                "action": "STOP",
                "target": "platform near lounge chairs",
            },
            DecisionKind.VISION_ACTION,
            belief_suffix="stop_requery_test",
        )
        allow_stop = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "not_observed",
            }
        )

        self.assertFalse(allow_stop)
        requery_decisions = [
            payload
            for event, payload in trainer.trace_events
            if event == "interaction_action_decision"
            and payload.get("trigger") == "failed_stop_validation"
        ]
        self.assertEqual(len(requery_decisions), 1)
        proposal_id = requery_decisions[0]["proposal_id"]
        proposal = builder.get_proposal(proposal_id)
        self.assertEqual(
            proposal.decision_kind,
            DecisionKind.INTERACTION_ACTION,
        )
        self.assertEqual(proposal.parameters["question_index"], 2)
        self.assertEqual(
            proposal.parameters["aggregate_evidence_id"],
            aggregate.evidence_id,
        )
        attempt = builder.recovery_attempt_store.get(
            "recovery:312:212:human_clarification:2"
        )
        self.assertEqual(attempt.proposal_id, proposal_id)

        event_names = [
            event for event, _ in trainer.trace_events
        ]
        decision_index = max(
            index
            for index, event in enumerate(event_names)
            if event == "interaction_action_decision"
        )
        request_index = event_names.index(
            "dialogue_help_requested",
            decision_index,
        )
        answer_index = event_names.index(
            "dialogue_help_answered",
            request_index,
        )
        evidence_index = event_names.index(
            "evidence_item_recorded",
            answer_index,
        )
        self.assertLess(decision_index, request_index)
        self.assertLess(request_index, answer_index)
        self.assertLess(answer_index, evidence_index)


if __name__ == "__main__":
    unittest.main()
