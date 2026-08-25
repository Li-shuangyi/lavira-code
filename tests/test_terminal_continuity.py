import unittest

from vlnce_baselines.evidence.contracts import (
    DecisionKind,
    EvidenceRelation,
    TerminalContinuityContext,
    TerminalTodoStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.evidence.terminal_continuity import (
    TerminalContinuityProducer,
)


class TerminalContinuityProducerTest(unittest.TestCase):
    def setUp(self):
        self.producer = TerminalContinuityProducer()

    @staticmethod
    def context(
        *,
        todo_status=TerminalTodoStatus.PENDING,
        language_pose=(13.44, 9.11, -30.0),
        current_pose=(13.44, 9.11, -30.0),
        language_action_count=12,
        current_action_count=12,
        language_translation_count=None,
        current_translation_count=None,
        terminal_occupancy_supported=False,
    ):
        return TerminalContinuityContext(
            preceding_language_step=251,
            preceding_language_action="NAVIGATE",
            final_todo_status=todo_status,
            language_pose=language_pose,
            current_pose=current_pose,
            language_action_count=language_action_count,
            current_action_count=current_action_count,
            language_translation_count=language_translation_count,
            current_translation_count=current_translation_count,
            terminal_occupancy_supported=terminal_occupancy_supported,
        )

    def test_pending_todo_without_pose_change_conflicts_with_stop(self):
        item = self.producer.produce(
            episode_id="312",
            step=252,
            sequence=0,
            context=self.context(),
        )

        self.assertEqual(item.relation, EvidenceRelation.CONFLICTS)
        self.assertEqual(
            item.claim["predicate"],
            "supports_terminal_transition",
        )
        self.assertEqual(
            item.observation["reason"],
            "pending_terminal_todo_without_intervening_movement",
        )
        self.assertFalse(item.observation["pose_changed"])

    def test_incomplete_prior_todo_is_required_route_contradiction(self):
        context = self.context()
        context = TerminalContinuityContext(
            **{
                **context.__dict__,
                "incomplete_prior_todo_indexes": (1,),
            }
        )
        item = self.producer.produce(
            episode_id="312",
            step=252,
            sequence=0,
            context=context,
        )

        self.assertEqual(item.relation, EvidenceRelation.CONFLICTS)
        self.assertEqual(
            item.observation["reason"],
            "required_route_action_missing",
        )

    def test_completed_todo_with_stable_pose_supports_continuity_only(self):
        item = self.producer.produce(
            episode_id="312",
            step=252,
            sequence=0,
            context=self.context(
                todo_status=TerminalTodoStatus.COMPLETED,
            ),
        )

        self.assertEqual(item.relation, EvidenceRelation.SUPPORTS)
        self.assertEqual(
            item.claim["subject"],
            "la_va_terminal_continuity",
        )

    def test_pending_todo_after_pose_change_is_unknown(self):
        item = self.producer.produce(
            episode_id="312",
            step=252,
            sequence=0,
            context=self.context(
                current_pose=(13.64, 9.11, -30.0),
                current_action_count=13,
            ),
        )

        self.assertEqual(item.relation, EvidenceRelation.UNKNOWN)
        self.assertTrue(item.observation["pose_changed"])

    def test_returning_to_same_pose_still_records_intervening_movement(self):
        item = self.producer.produce(
            episode_id="312",
            step=260,
            sequence=0,
            context=self.context(current_action_count=14),
        )

        self.assertEqual(item.relation, EvidenceRelation.UNKNOWN)
        self.assertFalse(item.observation["pose_changed"])
        self.assertTrue(item.observation["intervening_movement"])

    def test_heading_only_reobservation_preserves_continuity(self):
        item = self.producer.produce(
            episode_id="312",
            step=252,
            sequence=0,
            context=self.context(
                todo_status=TerminalTodoStatus.COMPLETED,
                current_pose=(13.44, 9.11, 60.0),
                current_action_count=15,
                language_translation_count=7,
                current_translation_count=7,
            ),
        )

        self.assertEqual(item.relation, EvidenceRelation.SUPPORTS)
        self.assertFalse(item.observation["intervening_movement"])
        self.assertTrue(item.observation["pose_changed"])

    def test_pending_todo_heading_only_reobservation_supports_gate_grounding(self):
        item = self.producer.produce(
            episode_id="643",
            step=146,
            sequence=0,
            context=self.context(
                todo_status=TerminalTodoStatus.PENDING,
                language_pose=(9.12, 2.28, -180.0),
                current_pose=(9.12, 2.28, -90.0),
                language_action_count=127,
                current_action_count=130,
                language_translation_count=81,
                current_translation_count=81,
            ),
        )

        self.assertEqual(item.relation, EvidenceRelation.SUPPORTS)
        self.assertEqual(
            item.observation["reason"],
            "pending_terminal_todo_reobserved_without_translation",
        )
        self.assertTrue(item.observation["heading_only_reobservation"])
        self.assertFalse(item.observation["intervening_movement"])

    def test_pending_todo_at_supported_occupancy_needs_no_extra_action(self):
        item = self.producer.produce(
            episode_id="1148",
            step=207,
            sequence=0,
            context=self.context(terminal_occupancy_supported=True),
        )

        self.assertEqual(item.relation, EvidenceRelation.SUPPORTS)
        self.assertEqual(
            item.observation["reason"],
            "pending_terminal_todo_already_occupies_goal_region",
        )
        self.assertTrue(item.observation["terminal_occupancy_supported"])
        self.assertFalse(item.observation["intervening_movement"])

    def test_move_and_return_remains_unknown_with_translation_count(self):
        item = self.producer.produce(
            episode_id="312",
            step=260,
            sequence=0,
            context=self.context(
                todo_status=TerminalTodoStatus.COMPLETED,
                current_action_count=16,
                language_translation_count=7,
                current_translation_count=9,
            ),
        )

        self.assertEqual(item.relation, EvidenceRelation.UNKNOWN)
        self.assertTrue(item.observation["intervening_movement"])


class TerminalContinuityEnvelopeWiringTest(unittest.TestCase):
    def setUp(self):
        self.builder = EvidenceEnvelopeBuilder(
            run_id="r4-continuity",
            experiment_id="R4-CONTINUITY",
            gate_policy=InstructionMismatchShadowDecisionGate(
                policy_id="terminal_continuity_shadow_gate",
                policy_version="3.0.0-alpha.1",
            ),
            terminal_continuity_enabled=True,
        )

    def test_step_252_stop_references_conflicting_continuity_evidence(self):
        self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "forward"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=251,
            belief_id="belief:312:251",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "todo_list": (
                    {"content": "Leave the sauna", "status": "completed"},
                    {
                        "content": "Stand on the platform",
                        "status": "pending",
                    },
                ),
                "navigation_action_count": 12,
            },
        )

        _, envelope = self.builder.observe(
            decision={"action": "STOP", "target": "pool platform"},
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "navigation_action_count": 12,
            },
        )

        continuity_items = tuple(
            self.builder.evidence_store.get(evidence_id)
            for evidence_id in envelope.evidence_refs
            if ":terminal_continuity:" in evidence_id
        )
        self.assertEqual(len(continuity_items), 1)
        self.assertEqual(
            continuity_items[0].relation,
            EvidenceRelation.CONFLICTS,
        )
        self.assertIn(
            continuity_items[0].evidence_id,
            envelope.gate_result.conflicting_evidence_ids,
        )
        self.assertEqual(
            envelope.gate_result.reason_codes,
            ("terminal_continuity_conflict",),
        )
        self.assertFalse(envelope.gate_result.recommendation_applied)
        self.assertEqual(
            envelope.gate_result.policy_version,
            "3.0.0-alpha.1",
        )

    def test_non_stop_vision_action_does_not_emit_continuity_evidence(self):
        self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "forward"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=251,
            belief_id="belief:312:251",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "todo_list": ({"content": "Continue", "status": "pending"},),
                "navigation_action_count": 12,
            },
        )
        _, envelope = self.builder.observe(
            decision={"action": "NAVIGATE", "target": "pool platform"},
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "navigation_action_count": 12,
            },
        )

        self.assertFalse(
            any(
                ":terminal_continuity:" in evidence_id
                for evidence_id in envelope.evidence_refs
            )
        )

    def test_default_builder_preserves_r3_stop_evidence_surface(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r3-compatibility",
            experiment_id="R3-FROZEN",
            gate_policy=InstructionMismatchShadowDecisionGate(),
        )
        builder.observe(
            decision={"action": "NAVIGATE", "direction": "forward"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=251,
            belief_id="belief:312:251",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "todo_list": ({"content": "Continue", "status": "pending"},),
                "navigation_action_count": 12,
            },
        )
        _, envelope = builder.observe(
            decision={"action": "STOP", "target": "pool platform"},
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252",
            decision_context={
                "pose": (13.44, 9.11, -30.0),
                "navigation_action_count": 12,
            },
        )

        self.assertFalse(
            any(
                ":terminal_continuity:" in evidence_id
                for evidence_id in envelope.evidence_refs
            )
        )
        self.assertEqual(
            envelope.gate_result.reason_codes,
            ("terminal_condition_not_grounded",),
        )
        self.assertEqual(
            envelope.gate_result.policy_version,
            "1.1.0",
        )
