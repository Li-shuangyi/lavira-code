import unittest
from types import SimpleNamespace

from vlnce_baselines.evidence.contracts import (
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from vlnce_baselines.evidence.selective_enforcement import (
    InstructionMismatchSelectiveDecisionGate,
)
from vlnce_baselines.injection.dialogue_recovery import DialogueRecovery
from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.workflows import RecoveryInteractionWorkflow


class CountingProvider:
    replacement_landmark = "lounge chairs"

    def __init__(self):
        self.questions = []

    def answer(self, question):
        self.questions.append(question)
        return "Use 'lounge chairs' as the reliable landmark instead."


class R3NegativeBranchesTest(unittest.TestCase):
    def test_replayed_original_todo_opens_injected_landmark_observation(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.landmark_not_observed_detector = (
            LandmarkNotObservedDetector("grand piano")
        )
        trainer.landmark_relevance_landmark = "billiards table"
        trainer.agent = SimpleNamespace(todo_list=[
            {"content": "Turn sharply left", "status": "completed"},
            {"content": "Wait next to the billiards table", "status": "pending"},
        ])

        self.assertTrue(trainer._landmark_observation_is_relevant())
        self.assertEqual(
            trainer.landmark_not_observed_detector.landmark,
            "grand piano",
        )

    @staticmethod
    def atomic(sequence, *, source, location, step):
        return EvidenceItem(
            evidence_id=f"evidence:312:{step}:negative:{sequence}",
            episode_id="312",
            step=step,
            node_id=f"node:312:{location}",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="r3_negative_fixture",
            claim={
                "subject": "red sofa",
                "predicate": "visible_at",
                "object": f"node:312:{location}",
            },
            relation=EvidenceRelation.CONFLICTS,
            status=EvidenceStatus.PROVISIONAL,
            observation={"visibility": "not_observed"},
            provenance={
                "source": source,
                "location_id": location,
            },
        )

    def builder_with_quorum(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r3-negative",
            experiment_id="RECONSTRUCTION-R3-NEGATIVE",
            gate_policy=InstructionMismatchSelectiveDecisionGate(),
        )
        atomic = (
            self.atomic(
                1,
                source="vision_frame",
                location="0",
                step=155,
            ),
            self.atomic(
                2,
                source="language_panorama",
                location="0",
                step=156,
            ),
            self.atomic(
                3,
                source="vision_frame",
                location="1",
                step=157,
            ),
        )
        aggregate = LandmarkConflictEvidenceAggregator().aggregate(
            trigger_item=atomic[-1],
            evidence_items=atomic,
            episode_id="312",
            step=157,
            sequence=4,
        )
        for item in atomic + (aggregate,):
            builder.evidence_store.append(item)
        builder.hypothesis_store.open_instruction_mismatch(
            episode_id="312",
            step=157,
            evidence_ids=(aggregate.evidence_id,),
        )
        return builder, aggregate

    @staticmethod
    def recovery_decision(aggregate_id):
        return {
            "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
            "landmark": "red sofa",
            "aggregate_evidence_id": aggregate_id,
        }

    @staticmethod
    def interaction_decision(
        aggregate_id,
        question,
        *,
        grounded=True,
    ):
        return {
            "action": "REQUEST_HUMAN_CLARIFICATION",
            "question_index": 1,
            "question": question,
            "landmark": "red sofa",
            "aggregate_evidence_id": aggregate_id,
            "necessary": True,
            "answerable": True,
            "grounded": grounded,
            "useful_for_execution": True,
            "information_source": "user",
            "distinguishes_hypotheses": ("wrong landmark",),
            "question_budget_remaining": 3,
        }

    def test_n1_subquorum_rejects_recovery_and_never_asks(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r3-negative",
            experiment_id="RECONSTRUCTION-R3-NEGATIVE",
            gate_policy=InstructionMismatchSelectiveDecisionGate(),
        )
        item = self.atomic(
            1,
            source="vision_frame",
            location="0",
            step=157,
        )
        builder.evidence_store.append(item)

        _, recovery = builder.observe(
            decision=self.recovery_decision(item.evidence_id),
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )

        self.assertEqual(
            recovery.execution.disposition,
            ExecutionDisposition.REJECTED,
        )
        self.assertFalse(LaViRA._candidate_executes(recovery))

    def test_n2_failed_query_gate_rejects_ask_without_provider_call(self):
        builder, aggregate = self.builder_with_quorum()
        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)

        _, recovery = builder.observe(
            decision=self.recovery_decision(aggregate.evidence_id),
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )
        question = dialogue.prepare_question()
        _, interaction = builder.observe(
            decision=self.interaction_decision(
                aggregate.evidence_id,
                question,
                grounded=False,
            ),
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )
        if LaViRA._candidate_executes(interaction):
            dialogue.answer_prepared_question(question)

        self.assertTrue(LaViRA._candidate_executes(recovery))
        self.assertEqual(
            interaction.execution.disposition,
            ExecutionDisposition.REJECTED,
        )
        self.assertEqual(provider.questions, [])
        self.assertEqual(dialogue.turns, [])

    def test_n3_successful_answer_confirms_and_continues(self):
        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)
        workflow = RecoveryInteractionWorkflow(dialogue)

        question = dialogue.prepare_question()
        workflow.request_prepared_clarification(question)
        validation = dialogue.validate_clarification_observation(
            "observed"
        )

        self.assertEqual(len(provider.questions), 1)
        self.assertEqual(validation.next_action, "continue")
        self.assertEqual(dialogue.active_fact_status, "confirmed")

    def test_n4_first_two_failures_rollback_and_refine_questions(self):
        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)
        workflow = RecoveryInteractionWorkflow(dialogue)
        questions = []

        for _ in range(2):
            question = dialogue.prepare_question()
            questions.append(question)
            workflow.request_prepared_clarification(question)
            directive = workflow.evaluate_stop_proposal(
                "not_observed"
            )
            self.assertEqual(
                directive.validation.next_action,
                "requery",
            )

        third_question = dialogue.prepare_question()

        self.assertEqual(
            [turn.fact_status for turn in dialogue.turns],
            ["rolled_back", "rolled_back"],
        )
        self.assertIn("relative to the route", questions[1])
        self.assertIn("turn direction", third_question)
        self.assertEqual(len(set(questions + [third_question])), 3)

    def test_n5_third_failure_is_ordinary_failure(self):
        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)
        workflow = RecoveryInteractionWorkflow(dialogue)
        directive = None

        for _ in range(3):
            question = dialogue.prepare_question()
            workflow.request_prepared_clarification(question)
            directive = workflow.evaluate_stop_proposal(
                "not_observed"
            )

        metrics = workflow.apply_terminal_result(
            {
                "success": 1.0,
                "spl": 0.5,
                "sdtw": 0.4,
            },
            terminal_reason=directive.validation.terminal_reason,
        )

        self.assertEqual(len(provider.questions), 3)
        self.assertEqual(
            directive.validation.next_action,
            "safe_terminate",
        )
        self.assertEqual(metrics["success"], 0.0)
        self.assertEqual(
            metrics["terminal_reason"],
            "clarification_budget_exhausted",
        )
        self.assertEqual(metrics["failed_clarification_count"], 3)

    def test_n6_policy_error_rejects_run_before_provider_or_patch(self):
        class BrokenSelectiveGate(
            InstructionMismatchSelectiveDecisionGate
        ):
            def evaluate(self, **_kwargs):
                raise RuntimeError("registered negative branch")

        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)
        builder = EvidenceEnvelopeBuilder(
            run_id="r3-negative",
            experiment_id="RECONSTRUCTION-R3-NEGATIVE",
            gate_policy=BrokenSelectiveGate(),
        )
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 157
        trainer.dialogue_recovery = dialogue
        trainer.evidence_envelope_builder = builder
        trainer.trace_events = []
        trainer._trace = lambda event, **payload: (
            trainer.trace_events.append((event, payload))
        )
        question = dialogue.prepare_question()

        _, envelope = trainer._observe_high_level_decision(
            self.interaction_decision(None, question),
            DecisionKind.INTERACTION_ACTION,
            belief_suffix="policy_error",
            return_envelope=True,
        )
        if trainer._candidate_executes(envelope):
            dialogue.answer_prepared_question(question)

        self.assertEqual(
            envelope.execution.disposition,
            ExecutionDisposition.NOT_EVALUATED,
        )
        self.assertTrue(trainer.selective_enforcement_run_rejected)
        self.assertEqual(provider.questions, [])
        self.assertEqual(dialogue.turns, [])
        self.assertIn(
            "selective_enforcement_run_rejected",
            [event for event, _ in trainer.trace_events],
        )

    def test_n6_requery_policy_error_blocks_second_provider_call(self):
        class BrokenSelectiveGate(
            InstructionMismatchSelectiveDecisionGate
        ):
            def evaluate(self, **_kwargs):
                raise RuntimeError("registered requery error")

        provider = CountingProvider()
        dialogue = DialogueRecovery("red sofa", provider)
        dialogue.ask_for_help()
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 212
        trainer.dialogue_recovery = dialogue
        trainer.evidence_envelope_builder = EvidenceEnvelopeBuilder(
            run_id="r3-negative",
            experiment_id="RECONSTRUCTION-R3-NEGATIVE",
            gate_policy=BrokenSelectiveGate(),
        )
        trainer.trace_events = []
        trainer._trace = lambda event, **payload: (
            trainer.trace_events.append((event, payload))
        )
        trainer._trace_dialogue_validation = (
            lambda *_args, **_kwargs: None
        )

        allow_terminal = trainer._validate_dialogue_stop_proposal(
            {
                "action": "STOP",
                "clarification_landmark_visibility": "not_observed",
            }
        )

        self.assertTrue(allow_terminal)
        self.assertEqual(len(provider.questions), 1)
        self.assertEqual(len(dialogue.turns), 1)
        self.assertEqual(
            trainer.recovery_terminal_reason,
            "selective_enforcement_policy_error",
        )
        events = [event for event, _ in trainer.trace_events]
        self.assertIn("selective_enforcement_run_rejected", events)
        self.assertNotIn("dialogue_help_requested", events)
        self.assertNotIn("dialogue_requery_executed", events)


if __name__ == "__main__":
    unittest.main()
