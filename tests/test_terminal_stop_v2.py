import unittest

from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
    GateDecision,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)


class TerminalStopV2Test(unittest.TestCase):
    @staticmethod
    def item(sequence, predicate, relation=EvidenceRelation.SUPPORTS, **observation):
        return EvidenceItem(
            evidence_id=f"evidence:1:{sequence}", episode_id="1", step=sequence,
            node_id="terminal", source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.DERIVED, producer="test",
            claim={"subject": "target", "predicate": predicate, "object": "goal"},
            relation=relation, status=EvidenceStatus.CONFIRMED,
            observation=observation, provenance={"fresh": True},
        )

    @staticmethod
    def proposal(sequence, evidence, **parameters):
        return ActionProposal(
            proposal_id=f"proposal:1:{sequence}", episode_id="1", step=sequence,
            decision_kind=DecisionKind.VISION_ACTION, action="STOP",
            parameters={"target": "goal", **parameters},
            evidence_ids=tuple(item.evidence_id for item in evidence),
            belief_id=f"belief:1:{sequence}", expected_outcome={}, producer="test",
        )

    def setUp(self):
        self.gate = TerminalSelectiveDecisionGate()

    def test_two_supports_with_fresh_visual_allow(self):
        evidence = (
            self.item(1, "target_visible"),
            self.item(2, "terminal_relation_matches"),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(2, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)
        self.assertIn("evidence_supported", result.reason_codes)

    def test_visual_and_progress_without_spatial_support_must_defer(self):
        evidence = (
            self.item(1, "proximity", EvidenceRelation.UNKNOWN, proximity="unknown"),
            self.item(2, "target_visible"),
            self.item(3, "terminal_action_complete"),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn("spatial_terminal_support", result.missing_evidence)

    def test_visible_replacement_and_continuity_without_occupancy_must_defer(self):
        evidence = (
            self.item(1, "identified_in_image"),
            self.item(
                2,
                "supports_terminal_transition",
                terminal_occupancy_supported=False,
                reason="pending_terminal_todo_reobserved_without_translation",
            ),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(2, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn("spatial_terminal_support", result.missing_evidence)

    def test_fresh_near_geometry_is_a_valid_fresh_anchor(self):
        evidence = (
            self.item(0, "target_visible"),
            self.item(1, "terminal_action_complete"),
            self.item(2, "proximity", proximity="near"),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(2, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)
        self.assertEqual(
            result.supporting_evidence_ids,
            ("evidence:1:0", "evidence:1:1", "evidence:1:2"),
        )

    def test_valid_far_is_a_strong_contradiction(self):
        evidence = (
            self.item(1, "target_visible"),
            self.item(2, "terminal_relation_matches"),
            self.item(3, "proximity", proximity="far", reliable=True),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn("clearly_far", result.reason_codes)

    def test_pending_todo_alone_is_not_a_contradiction(self):
        evidence = (
            self.item(1, "target_visible"),
            self.item(2, "terminal_relation_matches"),
            self.item(3, "final_todo_pending"),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)

    def test_legacy_pending_todo_continuity_conflict_is_neutral(self):
        evidence = (
            self.item(1, "identified_in_image"),
            self.item(2, "terminal_action_complete"),
            self.item(3, "agent_in_goal_region"),
            self.item(
                4,
                "supports_terminal_transition",
                EvidenceRelation.CONFLICTS,
                reason="pending_terminal_todo_without_intervening_movement",
            ),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(4, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)
        self.assertNotIn("required_route_action_missing", result.reason_codes)

    def test_incomplete_prior_route_todo_is_strong_contradiction(self):
        evidence = (
            self.item(1, "identified_in_image"),
            self.item(2, "terminal_action_complete"),
            self.item(
                3,
                "supports_terminal_transition",
                EvidenceRelation.CONFLICTS,
                reason="required_route_action_missing",
            ),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )

        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn("required_route_action_missing", result.reason_codes)

    def test_latest_continuity_replaces_stale_conflict(self):
        evidence = (
            self.item(1, "identified_in_image"),
            self.item(2, "supports_terminal_transition", EvidenceRelation.CONFLICTS),
            self.item(3, "agent_in_goal_region"),
            self.item(4, "supports_terminal_transition"),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(4, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)

    def test_object_footprint_conflict_is_not_clearly_far(self):
        evidence = (
            self.item(1, "identified_in_image"),
            self.item(2, "terminal_action_complete"),
            self.item(3, "terminal_relation_matches"),
            self.item(4, "agent_in_goal_region", EvidenceRelation.CONFLICTS),
        )
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(4, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.ALLOW)

    def test_reproducible_aggregate_conflict_overrides_v2_supports(self):
        visual = EvidenceItem(
            **{
                **self.item(1, "identified_in_image").__dict__,
                "producer": "visual_goal_region_producer",
                "claim": {
                    "subject": "goal",
                    "predicate": "identified_in_image",
                    "object": "image",
                },
            }
        )
        facts = (
            visual,
            EvidenceItem(
                **{
                    **self.item(2, "supports_terminal_transition").__dict__,
                    "producer": "terminal_continuity_producer",
                }
            ),
            EvidenceItem(
                **{
                    **self.item(2, "goal_region_reachable").__dict__,
                    "producer": "goal_region_geometry_binder",
                    "claim": {
                        "subject": "goal",
                        "predicate": "goal_region_reachable",
                        "object": "map",
                    },
                    "relation": EvidenceRelation.CONFLICTS,
                    "observation": {
                        "source_visual_evidence_ids": (visual.evidence_id,),
                    },
                }
            ),
        )
        aggregate = self.gate.aggregator.aggregate(
            episode_id="1",
            step=2,
            sequence=3,
            goal_region_label="goal",
            evidence_items=facts,
        )
        evidence = (*facts, aggregate)
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(2, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)
        self.assertIn("terminal_evidence_conflicting", result.reason_codes)
        self.assertEqual(result.conflicting_evidence_ids, (aggregate.evidence_id,))

    def test_stale_visual_is_not_a_fresh_anchor(self):
        stale = EvidenceItem(
            **{
                **self.item(1, "target_visible").__dict__,
                "provenance": {},
            }
        )
        evidence = (stale, self.item(3, "terminal_action_complete"))
        result = self.gate.evaluate_terminal_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )
        self.assertEqual(result.decision, GateDecision.GATHER_EVIDENCE)

    def test_repeated_evidence_does_not_consume_attempt(self):
        workflow = TerminalStopEnforcementWorkflow(
            gate=self.gate, dispatcher=TerminalStopEnforcementDispatcher(),
        )
        evidence = (self.item(1, "target_visible"),)
        first = workflow.evaluate_stop(
            proposal=self.proposal(1, evidence), evidence_items=evidence,
        )
        repeated = workflow.evaluate_stop(
            proposal=self.proposal(2, evidence), evidence_items=evidence,
        )
        self.assertEqual(first.attempt_count, 1)
        self.assertEqual(repeated.attempt_count, 1)
        self.assertEqual(repeated.execution.disposition, ExecutionDisposition.DEFERRED)
        self.assertEqual(first.corrective_action, "directed_correction")

    def test_same_fact_with_new_id_does_not_consume_attempt(self):
        workflow = TerminalStopEnforcementWorkflow(
            gate=self.gate, dispatcher=TerminalStopEnforcementDispatcher(),
        )
        first_evidence = (self.item(1, "target_visible"),)
        repeated_evidence = (self.item(2, "target_visible"),)
        first = workflow.evaluate_stop(
            proposal=self.proposal(1, first_evidence),
            evidence_items=first_evidence,
        )
        repeated = workflow.evaluate_stop(
            proposal=self.proposal(2, repeated_evidence),
            evidence_items=repeated_evidence,
        )
        self.assertEqual(first.attempt_count, 1)
        self.assertEqual(repeated.attempt_count, 1)

    def test_benchmark_mode_cannot_bypass_missing_terminal_invariant(self):
        def run(benchmark):
            workflow = TerminalStopEnforcementWorkflow(
                gate=self.gate, dispatcher=TerminalStopEnforcementDispatcher(),
                benchmark_best_effort=benchmark,
            )
            directive = None
            for sequence in (1, 2, 3):
                evidence = (
                    self.item(
                        sequence,
                        "target_visible",
                        observation_index=sequence,
                    ),
                )
                directive = workflow.evaluate_stop(
                    proposal=self.proposal(sequence, evidence), evidence_items=evidence,
                )
            return directive

        benchmark = run(True)
        robot = run(False)
        self.assertEqual(benchmark.execution.disposition, ExecutionDisposition.REJECTED)
        self.assertEqual(benchmark.final_disposition, "terminal_verification_safe_failure")
        self.assertEqual(robot.execution.disposition, ExecutionDisposition.REJECTED)
        self.assertEqual(robot.final_disposition, "terminal_verification_safe_failure")

    def test_third_attempt_contradiction_forces_failure(self):
        workflow = TerminalStopEnforcementWorkflow(
            gate=self.gate, dispatcher=TerminalStopEnforcementDispatcher(),
            benchmark_best_effort=True,
        )
        directive = None
        for sequence in (1, 2):
            evidence = (
                self.item(
                    sequence,
                    "target_visible",
                    observation_index=sequence,
                ),
            )
            directive = workflow.evaluate_stop(
                proposal=self.proposal(sequence, evidence), evidence_items=evidence,
            )
        evidence = (self.item(3, "wrong_target"),)
        directive = workflow.evaluate_stop(
            proposal=self.proposal(3, evidence), evidence_items=evidence,
        )
        self.assertEqual(directive.final_disposition, "terminal_verification_contradicted")
        metrics = workflow.apply_terminal_result({"success": 1.0}, directive=directive)
        self.assertEqual(metrics["success"], 0.0)

        fourth = (self.item(4, "target_visible", observation_index=4),)
        with self.assertRaisesRegex(RuntimeError, "already finalized"):
            workflow.evaluate_stop(
                proposal=self.proposal(4, fourth),
                evidence_items=fourth,
            )


if __name__ == "__main__":
    unittest.main()
