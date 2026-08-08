import unittest

from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
    GateDecision,
    GateMode,
    TerminalEnforcedEvidenceEnvelope,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_evidence_aggregator import (
    TerminalEvidenceAggregator,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)
from vlnce_baselines.workflows.evidence_decision_workflow import (
    EvidenceDecisionWorkflow,
)


class TerminalStopEnforcementTest(unittest.TestCase):
    @staticmethod
    def proposal(sequence=0, *, action="STOP", evidence_items=()):
        return ActionProposal(
            proposal_id=f"proposal:312:252:vision_action:{sequence}",
            episode_id="312",
            step=252 + sequence,
            decision_kind=DecisionKind.VISION_ACTION,
            action=action,
            parameters={"target": "poolside standing surface"},
            evidence_ids=tuple(
                item.evidence_id for item in evidence_items
            ),
            belief_id=f"belief:312:252:{sequence}",
            expected_outcome={},
            producer="test",
        )

    @staticmethod
    def evidence_bundle(
        relation=EvidenceRelation.SUPPORTS,
        *,
        step=252,
        sequence=0,
    ):
        region = "poolside standing surface"
        visual = TerminalStopEnforcementTest.source_item(
            sequence,
            producer="visual_goal_region_producer",
            predicate="identified_in_image",
            subject=region,
            step=step,
        )
        provenance = {
            "source_visual_evidence_id": visual.evidence_id,
        }
        items = (
            visual,
            TerminalStopEnforcementTest.source_item(
                sequence + 1,
                producer="goal_region_geometry_binder",
                predicate="goal_region_reachable",
                subject=region,
                provenance=provenance,
                step=step,
            ),
            TerminalStopEnforcementTest.source_item(
                sequence + 2,
                producer="goal_region_geometry_binder",
                predicate="agent_in_goal_region",
                subject="agent",
                object_=region,
                provenance=provenance,
                step=step,
            ),
            TerminalStopEnforcementTest.source_item(
                sequence + 3,
                producer="terminal_continuity_producer",
                predicate="supports_terminal_transition",
                subject="la_va_terminal_continuity",
                relation=relation,
                step=step,
            ),
        )
        aggregate = TerminalEvidenceAggregator().aggregate(
            episode_id="312",
            step=step,
            sequence=sequence + 4,
            goal_region_label=region,
            evidence_items=items,
        )
        return items + (aggregate,)

    @staticmethod
    def source_item(
        sequence,
        *,
        producer,
        predicate,
        subject,
        relation=EvidenceRelation.SUPPORTS,
        object_="episode:312:terminal",
        provenance=None,
        step=252,
    ):
        return EvidenceItem(
            evidence_id=f"evidence:312:{step}:source:{sequence}",
            episode_id="312",
            step=step,
            node_id="node:312:terminal",
            source_modality=EvidenceModality.EXECUTION,
            evidence_level=EvidenceLevel.DERIVED,
            producer=producer,
            claim={
                "subject": subject,
                "predicate": predicate,
                "object": object_,
            },
            relation=relation,
            status=EvidenceStatus.PROVISIONAL,
            observation={},
            provenance=provenance or {},
        )

    def setUp(self):
        self.gate = TerminalSelectiveDecisionGate()
        self.dispatcher = TerminalStopEnforcementDispatcher()
        self.workflow = TerminalStopEnforcementWorkflow(
            gate=self.gate,
            dispatcher=self.dispatcher,
            max_verifications=1,
            max_deferrals=2,
        )

    def test_supported_stop_is_executed_without_budget_consumption(self):
        evidence = self.evidence_bundle()
        directive = self.workflow.evaluate_stop(
            proposal=self.proposal(evidence_items=evidence),
            evidence_items=evidence,
        )

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )
        self.assertEqual(directive.gate_result.decision, GateDecision.ALLOW)
        self.assertIsNone(directive.verification_request)
        self.assertEqual(directive.deferral_count, 0)

    def test_builder_emits_schema_three_and_retains_directive(self):
        evidence = self.evidence_bundle()
        for item in evidence:
            self.assertEqual(item.episode_id, "312")
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-stop",
            experiment_id="R4-STOP",
            gate_policy=self.gate,
        )
        decision_workflow = EvidenceDecisionWorkflow(
            builder=builder,
            terminal_stop_workflow=self.workflow,
        )
        for item in evidence:
            builder.evidence_store.append(item)

        _, envelope = decision_workflow.observe(
            decision={
                "action": "STOP",
                "target": "poolside standing surface",
            },
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=252,
            belief_id="belief:312:252:builder",
        )

        self.assertIsInstance(
            envelope,
            TerminalEnforcedEvidenceEnvelope,
        )
        self.assertEqual(
            envelope.execution.disposition,
            ExecutionDisposition.EXECUTED,
        )
        directive = decision_workflow.terminal_stop_directive_for(
            envelope.proposal.proposal_id
        )
        self.assertIsNotNone(directive)
        self.assertEqual(directive.gate_result, envelope.gate_result)

    def test_first_unsupported_stop_defers_and_requests_verification(self):
        directive = self.workflow.evaluate_stop(
            proposal=self.proposal(),
            evidence_items=(),
        )

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.DEFERRED,
        )
        self.assertIsNotNone(directive.verification_request)
        self.assertEqual(directive.verification_count, 1)
        self.assertEqual(directive.deferral_count, 1)
        self.assertTrue(directive.regenerate_candidate)

    def test_second_unsupported_stop_defers_without_second_verification(self):
        self.workflow.evaluate_stop(
            proposal=self.proposal(0),
            evidence_items=(),
        )
        evidence = self.evidence_bundle(EvidenceRelation.UNKNOWN)
        directive = self.workflow.evaluate_stop(
            proposal=self.proposal(1, evidence_items=evidence),
            evidence_items=evidence,
        )

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.DEFERRED,
        )
        self.assertIsNone(directive.verification_request)
        self.assertEqual(directive.verification_count, 1)
        self.assertEqual(directive.deferral_count, 2)

    def test_third_unsupported_stop_becomes_ordinary_failure(self):
        for sequence in (0, 1):
            self.workflow.evaluate_stop(
                proposal=self.proposal(sequence),
                evidence_items=(),
            )
        evidence = self.evidence_bundle(
            EvidenceRelation.CONFLICTS,
            step=254,
            sequence=10,
        )
        directive = self.workflow.evaluate_stop(
            proposal=self.proposal(2, evidence_items=evidence),
            evidence_items=evidence,
        )

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.REJECTED,
        )
        self.assertEqual(
            directive.gate_result.decision,
            GateDecision.TERMINATE,
        )
        self.assertEqual(
            directive.terminal_reason,
            "terminal_evidence_budget_exhausted",
        )
        self.assertFalse(directive.regenerate_candidate)
        metrics = self.workflow.apply_terminal_result(
            {"success": 1.0, "spl": 1.0, "sdtw": 1.0},
            directive=directive,
        )
        self.assertEqual(metrics["success"], 0.0)
        self.assertEqual(
            metrics["terminal_reason"],
            "terminal_evidence_budget_exhausted",
        )

    def test_replaying_same_proposal_is_idempotent(self):
        proposal = self.proposal()
        first = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=(),
        )
        replay = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=(),
        )

        self.assertIs(first, replay)
        self.assertEqual(replay.deferral_count, 1)
        self.assertEqual(replay.verification_count, 1)

    def test_navigate_remains_shadow(self):
        proposal = self.proposal(action="NAVIGATE")
        belief = BeliefSnapshot(
            belief_id=proposal.belief_id,
            episode_id=proposal.episode_id,
            step=proposal.step,
            original_instruction="walk to the lounge chairs",
            active_instruction_patches=(),
            active_hypotheses=(),
            evidence_ids=(),
        )

        result = self.gate.evaluate(
            proposal=proposal,
            belief=belief,
            evidence_items=(),
            hypotheses=(),
        )

        self.assertEqual(result.mode, GateMode.SHADOW)
        self.assertFalse(result.recommendation_applied)

    def test_schema_three_accepts_only_enforced_vision_stop(self):
        evidence = self.evidence_bundle()
        proposal = self.proposal(evidence_items=evidence)
        directive = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=evidence,
        )
        belief = BeliefSnapshot(
            belief_id=proposal.belief_id,
            episode_id=proposal.episode_id,
            step=proposal.step,
            original_instruction="walk to the lounge chairs",
            active_instruction_patches=(),
            active_hypotheses=(),
            evidence_ids=(),
        )
        envelope = TerminalEnforcedEvidenceEnvelope(
            run_id="r4-stop",
            experiment_id="R4-STOP",
            episode_id=proposal.episode_id,
            step=proposal.step,
            proposal=proposal,
            belief_ref=belief.belief_id,
            evidence_refs=proposal.evidence_ids,
            gate_result=directive.gate_result,
            execution=directive.execution,
        )

        self.assertEqual(envelope.schema_version, "3.0.0")
        with self.assertRaises(ValueError):
            TerminalEnforcedEvidenceEnvelope(
                **{
                    **envelope.__dict__,
                    "proposal": self.proposal(action="NAVIGATE"),
                }
            )

    def test_forged_unreproducible_aggregate_cannot_authorize_stop(self):
        evidence = self.evidence_bundle()
        forged = EvidenceItem(
            **{
                **evidence[-1].__dict__,
                "evidence_id": "evidence:312:252:terminal:forged",
                "observation": {
                    **evidence[-1].observation,
                    "contributing_evidence_ids": ("invented",),
                },
            }
        )
        proposal = self.proposal(evidence_items=(forged,))

        directive = self.workflow.evaluate_stop(
            proposal=proposal,
            evidence_items=(forged,),
        )

        self.assertEqual(
            directive.execution.disposition,
            ExecutionDisposition.DEFERRED,
        )

    def test_episode_reset_clears_budgets(self):
        self.workflow.evaluate_stop(
            proposal=self.proposal(),
            evidence_items=(),
        )
        self.workflow.reset_episode("312")
        directive = self.workflow.evaluate_stop(
            proposal=self.proposal(1),
            evidence_items=(),
        )

        self.assertEqual(directive.deferral_count, 1)
        self.assertEqual(directive.verification_count, 1)


if __name__ == "__main__":
    unittest.main()
