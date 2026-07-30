import unittest
from dataclasses import replace

from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    GateDecision,
    GateMode,
    HypothesisAssessment,
    HypothesisLifecycle,
    HypothesisRevisionRef,
    HypothesisState,
    HypothesisType,
    SupportStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.evidence.selective_enforcement import (
    InstructionMismatchSelectiveDecisionGate,
)


class ShadowDecisionGateTest(unittest.TestCase):
    def setUp(self):
        self.policy = InstructionMismatchShadowDecisionGate()

    @staticmethod
    def evidence(
        sequence,
        *,
        subject="red sofa",
        step=80,
        source="vision_frame",
        location="0",
        predicate="visible_at",
        relation=EvidenceRelation.CONFLICTS,
        status=EvidenceStatus.PROVISIONAL,
        level=EvidenceLevel.ATOMIC,
    ):
        return EvidenceItem(
            evidence_id=f"evidence:312:{step}:test:{sequence}",
            episode_id="312",
            step=step,
            node_id=f"node:312:{location}",
            source_modality=EvidenceModality.VISION,
            evidence_level=level,
            producer="test",
            claim={
                "subject": subject,
                "predicate": predicate,
                "object": f"node:312:{location}",
            },
            relation=relation,
            status=status,
            observation={"visibility": "not_observed"},
            provenance={
                "source": source,
                "location_id": location,
            },
        )

    def canonical_conflict(self, *, subject="red sofa"):
        atomic_items = (
            self.evidence(
                101,
                subject=subject,
                source="vision_frame",
                location="0",
                step=155,
            ),
            self.evidence(
                102,
                subject=subject,
                source="language_panorama",
                location="0",
                step=156,
            ),
            self.evidence(
                103,
                subject=subject,
                source="vision_frame",
                location="1",
                step=157,
            ),
        )
        aggregate = LandmarkConflictEvidenceAggregator().aggregate(
            trigger_item=atomic_items[-1],
            evidence_items=atomic_items,
            episode_id="312",
            step=157,
            sequence=104,
        )
        self.assertIsNotNone(aggregate)
        return atomic_items + (aggregate,), aggregate

    @staticmethod
    def context(
        evidence_items=(),
        hypotheses=(),
        *,
        action="NAVIGATE",
        step=100,
        decision_kind=DecisionKind.VISION_ACTION,
        parameters=None,
    ):
        evidence_ids = tuple(item.evidence_id for item in evidence_items)
        hypothesis_ids = tuple(
            item.hypothesis_id for item in hypotheses
        )
        proposal = ActionProposal(
            proposal_id=(
                f"proposal:312:{step}:{decision_kind.value}:0"
            ),
            episode_id="312",
            step=step,
            decision_kind=decision_kind,
            action=action,
            parameters=parameters or {},
            evidence_ids=evidence_ids,
            belief_id="belief:312:100",
            expected_outcome={
                "status": "not_declared_by_legacy_producer",
            },
            producer="existing_lavira",
            uncertainty_state_id=(
                hypothesis_ids[0] if hypothesis_ids else None
            ),
        )
        belief = BeliefSnapshot(
            belief_id=proposal.belief_id,
            episode_id="312",
            step=step,
            original_instruction="Walk past the red sofa.",
            active_instruction_patches=(),
            active_hypotheses=hypothesis_ids,
            evidence_ids=evidence_ids,
            hypothesis_revision_refs=tuple(
                HypothesisRevisionRef(
                    hypothesis_id=hypothesis.hypothesis_id,
                    through_transition_id=hypothesis.transition_ids[-1],
                )
                for hypothesis in hypotheses
            ),
        )
        return proposal, belief

    @staticmethod
    def active_hypothesis(supporting_evidence_ids=()):
        return HypothesisState(
            hypothesis_id="hypothesis:312:instruction_mismatch",
            episode_id="312",
            hypothesis_type=HypothesisType.INSTRUCTION_MISMATCH,
            assessment=HypothesisAssessment.SUPPORTED,
            lifecycle=HypothesisLifecycle.ACTIVE,
            supporting_evidence_ids=supporting_evidence_ids,
            conflicting_evidence_ids=(),
            transition_ids=("transition:open",),
        )

    def evaluate(self, evidence_items=(), hypotheses=(), **kwargs):
        proposal, belief = self.context(
            evidence_items,
            hypotheses,
            **kwargs,
        )
        return self.policy.evaluate(
            proposal=proposal,
            belief=belief,
            evidence_items=tuple(evidence_items),
            hypotheses=tuple(hypotheses),
        )

    def test_no_registered_signal_allows_with_unknown_support(self):
        result = self.evaluate()

        self.assertEqual(result.mode, GateMode.SHADOW)
        self.assertEqual(result.decision, GateDecision.ALLOW)
        self.assertEqual(result.support_status, SupportStatus.UNKNOWN)
        self.assertFalse(result.recommendation_applied)
        self.assertEqual(result.policy_version, "1.1.0")

    def test_stale_or_inconsistent_belief_is_rejected(self):
        evidence = self.evidence(1)
        proposal, belief = self.context([evidence], step=100)

        with self.assertRaisesRegex(ValueError, "steps differ"):
            self.policy.evaluate(
                proposal=proposal,
                belief=replace(belief, step=99),
                evidence_items=(evidence,),
                hypotheses=(),
            )
        with self.assertRaisesRegex(
            ValueError,
            "belief evidence does not match",
        ):
            self.policy.evaluate(
                proposal=proposal,
                belief=replace(belief, evidence_ids=()),
                evidence_items=(evidence,),
                hypotheses=(),
            )

    def test_hypothesis_cannot_reference_unavailable_evidence(self):
        hypothesis = self.active_hypothesis(("evidence:outside",))
        proposal, belief = self.context(
            hypotheses=(hypothesis,),
            step=100,
        )

        with self.assertRaisesRegex(
            ValueError,
            "outside proposal",
        ):
            self.policy.evaluate(
                proposal=proposal,
                belief=belief,
                evidence_items=(),
                hypotheses=(hypothesis,),
            )

    def test_subquorum_conflict_recommends_more_evidence(self):
        result = self.evaluate([self.evidence(1)])

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertEqual(result.support_status, SupportStatus.INSUFFICIENT)
        self.assertIn("minimum_distinct_locations:2", result.missing_evidence)

    def test_quorum_without_typed_recovery_context_does_not_guess_ask(self):
        evidence = [
            self.evidence(1, source="vision_frame", location="0"),
            self.evidence(2, source="language_panorama", location="0"),
            self.evidence(3, source="vision_frame", location="1"),
        ]

        result = self.evaluate(evidence)

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertEqual(result.support_status, SupportStatus.CONFLICTING)
        self.assertEqual(
            result.missing_evidence,
            ("typed_recovery_feasibility_context",),
        )

    def test_active_mismatch_requires_replacement_validation(self):
        result = self.evaluate(
            hypotheses=[self.active_hypothesis()],
        )

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn(
            "confirmed_replacement_landmark_observation",
            result.missing_evidence,
        )

    def test_confirmed_patch_allows_nonterminal_proposal(self):
        validation = self.evidence(
            1,
            predicate="validates_instruction_patch",
            relation=EvidenceRelation.SUPPORTS,
            status=EvidenceStatus.CONFIRMED,
        )

        result = self.evaluate([validation])

        self.assertEqual(result.decision, GateDecision.ALLOW)
        self.assertEqual(result.support_status, SupportStatus.SUFFICIENT)

    def test_stop_without_goal_region_evidence_gathers(self):
        result = self.evaluate(action="STOP")

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertEqual(
            result.missing_evidence,
            ("current_goal_region_observation",),
        )

    def test_recovery_boundary_recommends_suspicious_from_aggregate(self):
        evidence_items, aggregate = self.canonical_conflict()

        result = self.evaluate(
            evidence_items,
            hypotheses=[
                self.active_hypothesis((aggregate.evidence_id,))
            ],
            step=157,
            decision_kind=DecisionKind.RECOVERY_ACTION,
            action="ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
            parameters={
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
            },
        )

        self.assertEqual(result.decision, GateDecision.SUSPICIOUS)
        self.assertEqual(result.support_status, SupportStatus.CONFLICTING)
        self.assertEqual(
            result.conflicting_evidence_ids,
            (aggregate.evidence_id,),
        )
        self.assertFalse(result.recommendation_applied)

    def test_grounded_interaction_boundary_recommends_ask(self):
        evidence_items, aggregate = self.canonical_conflict()
        parameters = {
            "question_index": 1,
            "question": "What landmark should I use instead?",
            "landmark": "red sofa",
            "aggregate_evidence_id": aggregate.evidence_id,
            "necessary": True,
            "answerable": True,
            "grounded": True,
            "useful_for_execution": True,
            "information_source": "user",
            "distinguishes_hypotheses": (
                "wrong landmark",
                "different intended location",
            ),
            "question_budget_remaining": 4,
        }

        result = self.evaluate(
            evidence_items,
            hypotheses=[
                self.active_hypothesis((aggregate.evidence_id,))
            ],
            step=157,
            decision_kind=DecisionKind.INTERACTION_ACTION,
            action="REQUEST_HUMAN_CLARIFICATION",
            parameters=parameters,
        )

        self.assertEqual(result.decision, GateDecision.ASK)
        self.assertEqual(result.support_status, SupportStatus.CONFLICTING)
        self.assertFalse(result.recommendation_applied)

    def test_interaction_does_not_ask_with_missing_typed_context(self):
        evidence_items, aggregate = self.canonical_conflict()
        complete = {
            "question_index": 1,
            "question": "What landmark should I use instead?",
            "landmark": "red sofa",
            "aggregate_evidence_id": aggregate.evidence_id,
            "necessary": True,
            "answerable": True,
            "grounded": True,
            "useful_for_execution": True,
            "information_source": "user",
            "distinguishes_hypotheses": ("wrong landmark",),
            "question_budget_remaining": 4,
        }
        missing_cases = (
            ("necessary", False, "query_gate:necessary"),
            ("grounded", "true", "query_gate:grounded"),
            (
                "information_source",
                "",
                "query_gate:information_source",
            ),
            ("question", "", "query_gate:question"),
            (
                "distinguishes_hypotheses",
                (),
                "query_gate:distinguishes_hypotheses",
            ),
            (
                "distinguishes_hypotheses",
                "wrong landmark",
                "query_gate:distinguishes_hypotheses",
            ),
            ("question_index", 0, "query_gate:question_index"),
            (
                "question_budget_remaining",
                0,
                "query_gate:question_budget_remaining",
            ),
            (
                "question_budget_remaining",
                "4",
                "query_gate:question_budget_remaining",
            ),
        )

        for field, value, missing_code in missing_cases:
            with self.subTest(field=field):
                parameters = dict(complete)
                parameters[field] = value
                result = self.evaluate(
                    evidence_items,
                    hypotheses=[
                        self.active_hypothesis(
                            (aggregate.evidence_id,)
                        )
                    ],
                    step=157,
                    decision_kind=DecisionKind.INTERACTION_ACTION,
                    action="REQUEST_HUMAN_CLARIFICATION",
                    parameters=parameters,
                )
                self.assertEqual(
                    result.decision,
                    GateDecision.GATHER_EVIDENCE,
                )
                self.assertIn(missing_code, result.missing_evidence)

    def test_forged_aggregate_never_triggers_recovery_or_ask(self):
        atomic_items, aggregate = self.canonical_conflict()
        atomic_items = atomic_items[:-1]
        forged_items = (
            replace(aggregate, producer="forged"),
            replace(
                aggregate,
                provenance={
                    **aggregate.provenance,
                    "atomic_evidence_ids": (
                        aggregate.provenance[
                            "atomic_evidence_ids"
                        ][:-1]
                    ),
                },
            ),
            replace(
                aggregate,
                observation={
                    **aggregate.observation,
                    "source_count": 99,
                },
            ),
        )

        for forged in forged_items:
            for decision_kind, action in (
                (
                    DecisionKind.RECOVERY_ACTION,
                    "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                ),
                (
                    DecisionKind.INTERACTION_ACTION,
                    "REQUEST_HUMAN_CLARIFICATION",
                ),
            ):
                with self.subTest(
                    producer=forged.producer,
                    decision_kind=decision_kind.value,
                ):
                    parameters = {
                        "landmark": "red sofa",
                        "aggregate_evidence_id": forged.evidence_id,
                    }
                    if decision_kind == DecisionKind.INTERACTION_ACTION:
                        parameters.update(
                            {
                                "question_index": 1,
                                "question": (
                                    "What landmark should I use instead?"
                                ),
                                "necessary": True,
                                "answerable": True,
                                "grounded": True,
                                "useful_for_execution": True,
                                "information_source": "user",
                                "distinguishes_hypotheses": (
                                    "wrong landmark",
                                ),
                                "question_budget_remaining": 4,
                            }
                        )
                    result = self.evaluate(
                        atomic_items + (forged,),
                        hypotheses=[
                            self.active_hypothesis(
                                (forged.evidence_id,)
                            )
                        ],
                        step=157,
                        decision_kind=decision_kind,
                        action=action,
                        parameters=parameters,
                    )
                    self.assertEqual(
                        result.decision,
                        GateDecision.GATHER_EVIDENCE,
                    )
                    self.assertIn(
                        (
                            "proposal:"
                            "matching_landmark_conflict_aggregate"
                        ),
                        result.missing_evidence,
                    )

    def test_interaction_does_not_ask_without_aggregate_quorum(self):
        result = self.evaluate(
            hypotheses=[self.active_hypothesis()],
            step=157,
            decision_kind=DecisionKind.INTERACTION_ACTION,
            action="REQUEST_HUMAN_CLARIFICATION",
            parameters={
                "question_index": 1,
                "question": "What landmark should I use instead?",
                "landmark": "red sofa",
                "aggregate_evidence_id": (
                    "evidence:312:157:missing-aggregate"
                ),
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("wrong landmark",),
                "question_budget_remaining": 4,
            },
        )

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn(
            "proposal:matching_landmark_conflict_aggregate",
            result.missing_evidence,
        )

    def test_recovery_context_rejects_wrong_subject_and_atomic_impostor(self):
        wrong_subject = self.evidence(
            9,
            subject="blue door",
            step=157,
            predicate="not_visible_across_diverse_observations",
            status=EvidenceStatus.CONFIRMED,
            level=EvidenceLevel.AGGREGATED,
        )
        atomic_impostor = self.evidence(
            10,
            step=157,
            predicate="not_visible_across_diverse_observations",
            status=EvidenceStatus.CONFIRMED,
            level=EvidenceLevel.ATOMIC,
        )

        for item in (wrong_subject, atomic_impostor):
            with self.subTest(evidence_id=item.evidence_id):
                result = self.evaluate(
                    [item],
                    hypotheses=[
                        self.active_hypothesis((item.evidence_id,))
                    ],
                    step=157,
                    decision_kind=DecisionKind.RECOVERY_ACTION,
                    action="ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                    parameters={
                        "landmark": "red sofa",
                        "aggregate_evidence_id": item.evidence_id,
                    },
                )
                self.assertEqual(
                    result.decision,
                    GateDecision.GATHER_EVIDENCE,
                )
                self.assertIn(
                    "proposal:matching_landmark_conflict_aggregate",
                    result.missing_evidence,
                )

    def test_unknown_recovery_action_never_becomes_suspicious(self):
        aggregate = self.evidence(
            9,
            step=157,
            predicate="not_visible_across_diverse_observations",
            status=EvidenceStatus.CONFIRMED,
            level=EvidenceLevel.AGGREGATED,
        )

        result = self.evaluate(
            [aggregate],
            hypotheses=[
                self.active_hypothesis((aggregate.evidence_id,))
            ],
            step=157,
            decision_kind=DecisionKind.RECOVERY_ACTION,
            action="UNKNOWN_RECOVERY",
            parameters={
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
            },
        )

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertEqual(
            result.reason_codes,
            ("unsupported_recovery_action",),
        )

    def test_unknown_interaction_action_is_not_treated_as_skip(self):
        result = self.evaluate(
            [],
            decision_kind=DecisionKind.INTERACTION_ACTION,
            action="UNKNOWN_INTERACTION",
        )

        self.assertEqual(
            result.decision,
            GateDecision.GATHER_EVIDENCE,
        )
        self.assertEqual(
            result.reason_codes,
            ("unsupported_interaction_action",),
        )
        self.assertEqual(
            result.missing_evidence,
            ("supported_interaction_action",),
        )

    def test_interaction_ask_requires_active_hypothesis_support(self):
        evidence_items, aggregate = self.canonical_conflict()

        result = self.evaluate(
            evidence_items,
            hypotheses=[],
            step=157,
            decision_kind=DecisionKind.INTERACTION_ACTION,
            action="REQUEST_HUMAN_CLARIFICATION",
            parameters={
                "question_index": 1,
                "question": "What landmark should I use instead?",
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("wrong landmark",),
                "question_budget_remaining": 4,
            },
        )

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn(
            "active_instruction_mismatch_hypothesis",
            result.missing_evidence,
        )

    def test_recovery_and_interaction_envelopes_use_schema_1_2(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="run-shadow",
            experiment_id="R2",
            gate_policy=self.policy,
        )
        evidence_items, aggregate = self.canonical_conflict()
        for item in evidence_items:
            builder.evidence_store.append(item)
        builder.hypothesis_store.open_instruction_mismatch(
            episode_id="312",
            step=157,
            evidence_ids=(aggregate.evidence_id,),
        )

        _, recovery = builder.observe(
            decision={
                "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
            },
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )
        question = "What landmark should I use instead?"
        _, interaction = builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": 1,
                "question": question,
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("wrong landmark",),
                "question_budget_remaining": 4,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )

        self.assertNotEqual(
            recovery.proposal.proposal_id,
            interaction.proposal.proposal_id,
        )
        self.assertEqual(recovery.schema_version, "1.2.0")
        self.assertEqual(interaction.schema_version, "1.2.0")
        self.assertEqual(
            recovery.gate_result.decision,
            GateDecision.SUSPICIOUS,
        )
        self.assertEqual(
            interaction.gate_result.decision,
            GateDecision.ASK,
        )
        self.assertEqual(interaction.proposal.parameters["question"], question)
        self.assertEqual(
            interaction.proposal.uncertainty_state_id,
            "hypothesis:312:instruction_mismatch",
        )

    def test_selective_recovery_and_interaction_use_schema_2(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="run-selective",
            experiment_id="RECONSTRUCTION-R3-PARITY",
            gate_policy=InstructionMismatchSelectiveDecisionGate(),
        )
        evidence_items, aggregate = self.canonical_conflict()
        for item in evidence_items:
            builder.evidence_store.append(item)
        builder.hypothesis_store.open_instruction_mismatch(
            episode_id="312",
            step=157,
            evidence_ids=(aggregate.evidence_id,),
        )

        _, recovery = builder.observe(
            decision={
                "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
            },
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )
        _, interaction = builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": 1,
                "question": "What landmark should I use instead?",
                "landmark": "red sofa",
                "aggregate_evidence_id": aggregate.evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("wrong landmark",),
                "question_budget_remaining": 3,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )

        for envelope in (recovery, interaction):
            self.assertEqual(envelope.schema_version, "2.0.0")
            self.assertEqual(
                envelope.gate_result.mode,
                GateMode.ENFORCED,
            )
            self.assertTrue(
                envelope.gate_result.recommendation_applied
            )
            self.assertEqual(
                envelope.execution.disposition.value,
                "executed",
            )

    def test_future_evidence_is_rejected_by_pure_policy(self):
        future = self.evidence(1, step=101)
        proposal, belief = self.context([future], step=100)

        with self.assertRaisesRegex(ValueError, "future evidence"):
            self.policy.evaluate(
                proposal=proposal,
                belief=belief,
                evidence_items=(future,),
                hypotheses=(),
            )

    def test_shadow_recommendation_cannot_be_marked_applied(self):
        with self.assertRaisesRegex(ValueError, "cannot be applied"):
            DecisionGateResult(
                proposal_id="proposal-1",
                mode=GateMode.SHADOW,
                decision=GateDecision.GATHER_EVIDENCE,
                support_status=SupportStatus.INSUFFICIENT,
                reason_codes=(),
                missing_evidence=(),
                conflicting_evidence_ids=(),
                recommendation_applied=True,
            )

    def test_builder_returns_exact_decision_under_shadow_disagreement(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="run-shadow",
            experiment_id="R2",
            gate_policy=self.policy,
        )
        builder.evidence_store.append(self.evidence(1))
        decision = {"action": "NAVIGATE", "direction": "left"}

        observed, envelope = builder.observe(
            decision=decision,
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=100,
            belief_id="belief:312:100",
        )

        self.assertIs(observed, decision)
        self.assertEqual(
            envelope.gate_result.decision,
            GateDecision.GATHER_EVIDENCE,
        )
        self.assertFalse(envelope.gate_result.recommendation_applied)
        self.assertEqual(envelope.schema_version, "1.1.0")

    def test_builder_fails_open_when_policy_raises(self):
        class BrokenPolicy(InstructionMismatchShadowDecisionGate):
            def evaluate(self, **kwargs):
                raise RuntimeError("broken")

        builder = EvidenceEnvelopeBuilder(
            run_id="run-shadow",
            experiment_id="R2",
            gate_policy=BrokenPolicy(),
        )

        _, envelope = builder.observe(
            decision={"action": "NAVIGATE"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=100,
            belief_id="belief:312:100",
        )

        self.assertEqual(envelope.gate_result.decision, GateDecision.ALLOW)
        self.assertEqual(
            envelope.gate_result.reason_codes,
            ("shadow_policy_error:RuntimeError",),
        )


if __name__ == "__main__":
    unittest.main()
