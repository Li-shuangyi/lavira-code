import unittest
from dataclasses import replace

from vlnce_baselines.evidence.contracts import (
    ActionExecution,
    ActionProposal,
    DecisionGateResult,
    DecisionKind,
    EnforcedEvidenceEnvelope,
    EvidenceEnvelope,
    ExecutedAction,
    ExecutionDisposition,
    GateDecision,
    GateMode,
    SupportStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.selective_enforcement import (
    InstructionMismatchSelectiveDecisionGate,
    SelectiveEnforcementDispatcher,
    SelectiveEnforcementEvaluator,
)
from vlnce_baselines.lavira_main import LaViRA


class SelectiveEnforcementContractTest(unittest.TestCase):
    @staticmethod
    def proposal(
        decision_kind=DecisionKind.RECOVERY_ACTION,
    ):
        return ActionProposal(
            proposal_id="proposal:312:157:recovery_action:0",
            episode_id="312",
            step=157,
            decision_kind=decision_kind,
            action="ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
            parameters={"landmark": "red sofa"},
            evidence_ids=("evidence:312:157:aggregate:0",),
            belief_id="belief:312:157",
            expected_outcome={"status": "recovery_activated"},
            producer="recovery_interaction_workflow",
        )

    @staticmethod
    def gate_result(
        proposal,
        *,
        applied=True,
        decision=GateDecision.SUSPICIOUS,
    ):
        return DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.ENFORCED,
            decision=decision,
            support_status=SupportStatus.CONFLICTING,
            reason_codes=("confirmed_instruction_mismatch",),
            missing_evidence=(),
            conflicting_evidence_ids=proposal.evidence_ids,
            policy_id="instruction_mismatch_selective_gate",
            policy_version="2.0.0",
            recommendation_applied=applied,
        )

    @staticmethod
    def executed(proposal):
        return ActionExecution(
            proposal_id=proposal.proposal_id,
            disposition=ExecutionDisposition.EXECUTED,
            executed_action=ExecutedAction(
                proposal_id=proposal.proposal_id,
                action=proposal.action,
                parameters=proposal.parameters,
                executor="recovery_interaction_workflow",
            ),
        )

    def envelope(self, proposal=None, gate_result=None, execution=None):
        proposal = proposal or self.proposal()
        return EnforcedEvidenceEnvelope(
            run_id="run-r3-contract",
            experiment_id="EXP-R3-CONTRACT",
            episode_id=proposal.episode_id,
            step=proposal.step,
            proposal=proposal,
            belief_ref=proposal.belief_id,
            evidence_refs=proposal.evidence_ids,
            gate_result=gate_result or self.gate_result(proposal),
            execution=execution or self.executed(proposal),
        )

    def test_schema_2_records_candidate_and_exact_executed_action(self):
        envelope = self.envelope()

        self.assertEqual(envelope.schema_version, "2.0.0")
        self.assertEqual(
            envelope.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )
        self.assertEqual(
            envelope.execution.executed_action.action,
            envelope.proposal.action,
        )
        self.assertTrue(envelope.gate_result.recommendation_applied)

    def test_schema_2_rejects_language_and_vision_authority(self):
        for kind in (
            DecisionKind.LANGUAGE_ACTION,
            DecisionKind.VISION_ACTION,
        ):
            with self.subTest(kind=kind):
                proposal = self.proposal(kind)
                with self.assertRaisesRegex(
                    ValueError,
                    "restricted to recovery/interaction",
                ):
                    self.envelope(
                        proposal=proposal,
                        gate_result=self.gate_result(proposal),
                        execution=self.executed(proposal),
                    )

    def test_schema_1_cannot_hide_an_enforced_result(self):
        proposal = self.proposal(DecisionKind.LANGUAGE_ACTION)

        with self.assertRaisesRegex(
            ValueError,
            "schema 1.x envelope",
        ):
            EvidenceEnvelope(
                run_id="run-r3-contract",
                experiment_id="EXP-R3-CONTRACT",
                episode_id=proposal.episode_id,
                step=proposal.step,
                proposal=proposal,
                belief_ref=proposal.belief_id,
                evidence_refs=proposal.evidence_ids,
                gate_result=self.gate_result(proposal),
            )

    def test_nonexecuted_disposition_cannot_claim_executed_action(self):
        proposal = self.proposal()

        for disposition in (
            ExecutionDisposition.DEFERRED,
            ExecutionDisposition.REJECTED,
            ExecutionDisposition.NOT_EVALUATED,
        ):
            with self.subTest(disposition=disposition):
                with self.assertRaisesRegex(
                    ValueError,
                    "cannot report an executed action",
                ):
                    ActionExecution(
                        proposal_id=proposal.proposal_id,
                        disposition=disposition,
                        executed_action=self.executed(
                            proposal
                        ).executed_action,
                    )

    def test_executed_identity_must_match_candidate(self):
        proposal = self.proposal()
        execution = self.executed(proposal)

        with self.assertRaisesRegex(
            ValueError,
            "match candidate action identity",
        ):
            self.envelope(
                execution=replace(
                    execution,
                    executed_action=replace(
                        execution.executed_action,
                        action="NAVIGATE",
                    ),
                )
            )

    def test_applied_flag_records_authority_for_all_dispositions(self):
        proposal = self.proposal()

        for disposition in (
            ExecutionDisposition.EXECUTED,
            ExecutionDisposition.DEFERRED,
            ExecutionDisposition.REJECTED,
        ):
            execution = (
                self.executed(proposal)
                if disposition == ExecutionDisposition.EXECUTED
                else ActionExecution(
                    proposal_id=proposal.proposal_id,
                    disposition=disposition,
                )
            )
            with self.subTest(disposition=disposition):
                with self.assertRaisesRegex(
                    ValueError,
                    "requires applied Gate authority",
                ):
                    self.envelope(
                        gate_result=self.gate_result(
                            proposal,
                            applied=False,
                        ),
                        execution=execution,
                    )

    def test_not_evaluated_is_reserved_for_unapplied_policy_error(self):
        proposal = self.proposal()
        execution = ActionExecution(
            proposal_id=proposal.proposal_id,
            disposition=ExecutionDisposition.NOT_EVALUATED,
            reason_codes=("enforcement_policy_error",),
        )

        envelope = self.envelope(
            gate_result=self.gate_result(proposal, applied=False),
            execution=execution,
        )

        self.assertFalse(envelope.gate_result.recommendation_applied)

    def test_policy_error_is_contained_without_ask_or_execution(self):
        proposal = self.proposal(DecisionKind.INTERACTION_ACTION)
        evaluator = SelectiveEnforcementEvaluator()

        def broken_policy(_proposal):
            raise RuntimeError("test failure")

        evaluation = evaluator.evaluate(
            proposal=proposal,
            policy=broken_policy,
            bounded_observation_available=True,
        )

        self.assertTrue(evaluation.run_rejected)
        self.assertEqual(
            evaluation.gate_result.decision,
            GateDecision.GATHER_EVIDENCE,
        )
        self.assertFalse(
            evaluation.gate_result.recommendation_applied
        )
        self.assertEqual(
            evaluation.execution.disposition,
            ExecutionDisposition.NOT_EVALUATED,
        )
        self.assertIsNone(evaluation.execution.executed_action)
        self.assertNotEqual(
            evaluation.gate_result.decision,
            GateDecision.ASK,
        )

    def test_policy_error_without_bounded_gather_safe_terminates(self):
        proposal = self.proposal()
        evaluation = SelectiveEnforcementEvaluator().evaluate(
            proposal=proposal,
            policy=lambda _proposal: (_ for _ in ()).throw(
                ValueError("missing reference")
            ),
            bounded_observation_available=False,
        )

        self.assertEqual(
            evaluation.gate_result.decision,
            GateDecision.TERMINATE,
        )
        self.assertIn(
            "safe_terminate_after_policy_error",
            evaluation.gate_result.reason_codes,
        )
        self.assertTrue(evaluation.run_rejected)

    def test_evaluator_rejects_la_va_before_policy_invocation(self):
        evaluator = SelectiveEnforcementEvaluator()

        for kind in (
            DecisionKind.LANGUAGE_ACTION,
            DecisionKind.VISION_ACTION,
        ):
            invoked = []
            proposal = self.proposal(kind)

            def policy(_proposal):
                invoked.append(True)
                return self.gate_result(proposal)

            with self.subTest(kind=kind):
                evaluation = evaluator.evaluate(
                    proposal=proposal,
                    policy=policy,
                    bounded_observation_available=False,
                )
                self.assertEqual(invoked, [])
                self.assertTrue(evaluation.run_rejected)
                self.assertFalse(
                    evaluation.gate_result.recommendation_applied
                )
                self.assertEqual(
                    evaluation.execution.disposition,
                    ExecutionDisposition.NOT_EVALUATED,
                )

    def test_selective_gate_preserves_la_shadow_mode(self):
        proposal = self.proposal(DecisionKind.LANGUAGE_ACTION)

        class FixedShadowPolicy:
            def evaluate(self, **_kwargs):
                return DecisionGateResult(
                    proposal_id=proposal.proposal_id,
                    mode=GateMode.SHADOW,
                    decision=GateDecision.ALLOW,
                    support_status=SupportStatus.UNKNOWN,
                    reason_codes=("test_shadow",),
                    missing_evidence=(),
                    conflicting_evidence_ids=(),
                    policy_id="instruction_mismatch_shadow_gate",
                    policy_version="1.1.0",
                    recommendation_applied=False,
                )

        result = InstructionMismatchSelectiveDecisionGate(
            shadow_policy=FixedShadowPolicy()
        ).evaluate(
            proposal=proposal,
            belief=None,
            evidence_items=(),
            hypotheses=(),
        )

        self.assertEqual(result.mode, GateMode.SHADOW)
        self.assertFalse(result.recommendation_applied)
        self.assertEqual(
            result.policy_id,
            "instruction_mismatch_shadow_gate",
        )

    def test_selective_gate_applies_only_boundary_authority(self):
        proposal = self.proposal()

        class FixedShadowPolicy:
            def evaluate(self, **_kwargs):
                return DecisionGateResult(
                    proposal_id=proposal.proposal_id,
                    mode=GateMode.SHADOW,
                    decision=GateDecision.SUSPICIOUS,
                    support_status=SupportStatus.CONFLICTING,
                    reason_codes=("test_recovery",),
                    missing_evidence=(),
                    conflicting_evidence_ids=proposal.evidence_ids,
                )

        result = InstructionMismatchSelectiveDecisionGate(
            shadow_policy=FixedShadowPolicy()
        ).evaluate(
            proposal=proposal,
            belief=None,
            evidence_items=(),
            hypotheses=(),
        )

        self.assertEqual(result.mode, GateMode.ENFORCED)
        self.assertTrue(result.recommendation_applied)
        self.assertEqual(
            result.policy_id,
            "instruction_mismatch_selective_gate",
        )

    def test_dispatcher_executes_only_matching_gate_decision(self):
        proposal = self.proposal()
        dispatcher = SelectiveEnforcementDispatcher()

        executed = dispatcher.disposition(
            proposal=proposal,
            gate_result=self.gate_result(proposal),
        )
        rejected = dispatcher.disposition(
            proposal=proposal,
            gate_result=self.gate_result(
                proposal,
                decision=GateDecision.GATHER_EVIDENCE,
            ),
        )

        self.assertEqual(
            executed.disposition,
            ExecutionDisposition.EXECUTED,
        )
        self.assertEqual(
            rejected.disposition,
            ExecutionDisposition.REJECTED,
        )
        self.assertTrue(
            LaViRA._candidate_executes(
                self.envelope(execution=executed)
            )
        )
        self.assertFalse(
            LaViRA._candidate_executes(
                self.envelope(
                    gate_result=self.gate_result(
                        proposal,
                        decision=GateDecision.GATHER_EVIDENCE,
                    ),
                    execution=rejected,
                )
            )
        )

    def test_builder_emits_schema_2_for_enforced_candidate(self):
        proposal_result = None

        class FixedSelectivePolicy:
            def evaluate(self, *, proposal, **_kwargs):
                nonlocal proposal_result
                proposal_result = proposal
                return DecisionGateResult(
                    proposal_id=proposal.proposal_id,
                    mode=GateMode.ENFORCED,
                    decision=GateDecision.SUSPICIOUS,
                    support_status=SupportStatus.CONFLICTING,
                    reason_codes=("test_recovery",),
                    missing_evidence=(),
                    conflicting_evidence_ids=(),
                    policy_id="instruction_mismatch_selective_gate",
                    policy_version="2.0.0",
                    recommendation_applied=True,
                )

        builder = EvidenceEnvelopeBuilder(
            run_id="run-r3-parity",
            experiment_id="RECONSTRUCTION-R3-PARITY",
            gate_policy=FixedSelectivePolicy(),
        )
        _, envelope = builder.observe(
            decision={
                "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                "landmark": "red sofa",
            },
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )

        self.assertIs(envelope.proposal, proposal_result)
        self.assertEqual(envelope.schema_version, "2.0.0")
        self.assertEqual(
            envelope.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )


if __name__ == "__main__":
    unittest.main()
