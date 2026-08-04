import unittest
from types import SimpleNamespace

from vlnce_baselines.evidence.contracts import (
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    GateDecision,
    GateMode,
    OutcomeStatus,
    SupportStatus,
    HypothesisType,
)
from vlnce_baselines.evidence.evidence_store import EvidenceStore
from vlnce_baselines.evidence.hypothesis_store import HypothesisStore
from vlnce_baselines.injection.dialogue_recovery import (
    DialogueTurn,
    ExecutionValidation,
    InstructionPatch,
)
from vlnce_baselines.evidence.envelope_builder import (
    ObserveOnlyEnvelopeBuilder,
    load_run_identity,
)
from vlnce_baselines.lavira_main import LaViRA
from pathlib import Path
import json
import tempfile


class EvidenceEnvelopeTest(unittest.TestCase):
    def setUp(self):
        self.builder = ObserveOnlyEnvelopeBuilder(
            run_id="run-001",
            experiment_id="EXP-TEST",
        )

    def test_language_decision_is_preserved_by_identity(self):
        decision = {
            "action": "NAVIGATE",
            "direction": "left",
            "reasoning": "pool is visible",
        }

        observed, envelope = self.builder.observe(
            decision=decision,
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157",
        )

        self.assertIs(observed, decision)
        self.assertEqual(envelope.proposal.action, "NAVIGATE")
        self.assertEqual(envelope.proposal.parameters, {"direction": "left"})
        self.assertEqual(envelope.gate_result.mode, GateMode.OBSERVE_ONLY)
        self.assertEqual(envelope.gate_result.decision, GateDecision.ALLOW)
        self.assertEqual(envelope.schema_version, "1.0.0")

    def test_belief_addresses_exact_hypothesis_revision(self):
        state, transition = (
            self.builder.hypothesis_store.open_instruction_mismatch(
                episode_id="312",
                step=157,
                evidence_ids=(),
            )
        )

        _, envelope = self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "left"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=160,
            belief_id="belief:312:160",
        )
        belief = self.builder.belief_store.get(envelope.belief_ref)

        self.assertEqual(len(belief.hypothesis_revision_refs), 1)
        revision_ref = belief.hypothesis_revision_refs[0]
        self.assertEqual(revision_ref.hypothesis_id, state.hypothesis_id)
        self.assertEqual(
            revision_ref.through_transition_id,
            transition.transition_id,
        )
        self.assertEqual(
            self.builder.hypothesis_store.get_through(
                revision_ref.hypothesis_id,
                revision_ref.through_transition_id,
            ),
            state,
        )

    def test_active_hypothesis_requires_exact_revision_reference(self):
        with self.assertRaisesRegex(
            ValueError,
            "must exactly address",
        ):
            BeliefSnapshot(
                belief_id="belief:312:160",
                episode_id="312",
                step=160,
                original_instruction="Walk past the red sofa.",
                active_instruction_patches=(),
                active_hypotheses=(
                    "hypothesis:312:instruction_mismatch",
                ),
                evidence_ids=(),
            )

    def test_same_step_transitions_have_distinct_historical_states(self):
        store = HypothesisStore()
        opened, opened_transition = store.open_instruction_mismatch(
            episode_id="312",
            step=157,
            evidence_ids=("evidence:open",),
        )
        resolved, resolved_transition = (
            store.resolve_instruction_mismatch(
                episode_id="312",
                step=157,
                evidence_ids=("evidence:failed",),
                validation_succeeded=False,
            )
        )
        reopened, reopened_transition = store.open_instruction_mismatch(
            episode_id="312",
            step=157,
            evidence_ids=("evidence:answer-2",),
        )

        self.assertEqual(opened.hypothesis_id, resolved.hypothesis_id)
        self.assertEqual(resolved.hypothesis_id, reopened.hypothesis_id)
        self.assertEqual(
            store.get_through(
                opened.hypothesis_id,
                opened_transition.transition_id,
            ),
            opened,
        )
        self.assertEqual(
            store.get_through(
                resolved.hypothesis_id,
                resolved_transition.transition_id,
            ),
            resolved,
        )
        self.assertEqual(
            store.get_through(
                reopened.hypothesis_id,
                reopened_transition.transition_id,
            ),
            reopened,
        )

    def test_vision_decision_uses_typed_target_parameters(self):
        decision = {
            "action": "STOP",
            "target": "platform near lounge chairs",
            "x": 100,
            "y": 200,
        }

        observed, envelope = self.builder.observe(
            decision=decision,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=212,
            belief_id="belief:312:212",
        )

        self.assertIs(observed, decision)
        self.assertEqual(envelope.proposal.action, "STOP")
        self.assertEqual(
            envelope.proposal.parameters["target"],
            "platform near lounge chairs",
        )

    def test_observe_only_preserves_new_decision_kinds_with_schema_1_2(self):
        decisions = (
            (
                DecisionKind.RECOVERY_ACTION,
                {
                    "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                    "landmark": "red sofa",
                },
            ),
            (
                DecisionKind.INTERACTION_ACTION,
                {
                    "action": "SKIP_HUMAN_CLARIFICATION",
                    "question_index": 1,
                },
            ),
        )

        for sequence, (decision_kind, decision) in enumerate(decisions):
            with self.subTest(decision_kind=decision_kind):
                observed, envelope = self.builder.observe(
                    decision=decision,
                    decision_kind=decision_kind,
                    episode_id="312",
                    step=157,
                    belief_id=f"belief:312:157:{sequence}",
                )
                self.assertIs(observed, decision)
                self.assertEqual(envelope.schema_version, "1.2.0")
                self.assertEqual(
                    envelope.gate_result.decision,
                    GateDecision.ALLOW,
                )
                self.assertFalse(
                    envelope.gate_result.recommendation_applied
                )

    def test_observe_only_gate_cannot_select_another_action(self):
        with self.assertRaisesRegex(ValueError, "preserve the action"):
            DecisionGateResult(
                proposal_id="proposal-1",
                mode=GateMode.OBSERVE_ONLY,
                decision=GateDecision.SUSPICIOUS,
                support_status=SupportStatus.CONFLICTING,
                reason_codes=(),
                missing_evidence=(),
                conflicting_evidence_ids=(),
            )

    def test_run_identity_comes_from_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            run_dir = Path(temp_dir) / "runs" / "run-001"
            trace_dir = run_dir / "traces"
            trace_dir.mkdir(parents=True)
            (run_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": "run-001",
                        "experiment_id": "EXP-009",
                    }
                ),
                encoding="utf-8",
            )

            identity = load_run_identity(
                str(trace_dir / "episode_trace.jsonl")
            )

        self.assertEqual(identity, ("run-001", "EXP-009"))

    def test_lavira_boundary_emits_envelope_without_mutating_decision(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 157
        trainer.evidence_envelope_builder = self.builder
        trace_events = []
        trainer._trace = lambda event, **payload: trace_events.append(
            (event, payload)
        )
        decision = {"action": "NAVIGATE", "direction": "left"}

        observed = trainer._observe_high_level_decision(
            decision,
            DecisionKind.LANGUAGE_ACTION,
        )

        self.assertIs(observed, decision)
        self.assertEqual(trace_events[0][0], "belief_snapshot_recorded")
        self.assertEqual(trace_events[1][0], "evidence_envelope_observed")
        self.assertEqual(trace_events[2][0], "evidence_selection_audit")
        envelope = trace_events[1][1]["envelope"]
        self.assertEqual(
            trace_events[0][1]["belief_snapshot"]["belief_id"],
            envelope["belief_ref"],
        )
        self.assertEqual(envelope["gate_result"]["mode"], "observe_only")
        self.assertEqual(envelope["gate_result"]["decision"], "allow")
        self.assertTrue(trace_events[2][1]["audit"]["exact"])
        self.assertEqual(
            trace_events[2][1]["proposal_id"],
            envelope["proposal"]["proposal_id"],
        )

    @staticmethod
    def landmark_observation(visibility="not_observed"):
        return SimpleNamespace(
            landmark="red sofa",
            source="language_panorama",
            location_id="waypoint-1",
            visibility=SimpleNamespace(value=visibility),
        )

    def test_relevant_landmark_observation_becomes_evidence(self):
        item = self.builder.record_landmark_observation(
            observation=self.landmark_observation(),
            episode_id="312",
            step=157,
            relevant=True,
        )

        self.assertIsNotNone(item)
        self.assertEqual(item.claim["subject"], "red sofa")
        self.assertEqual(item.relation.value, "conflicts")
        self.assertEqual(item.status.value, "provisional")

    def test_unknown_or_irrelevant_observation_is_not_evidence(self):
        unknown = self.builder.record_landmark_observation(
            observation=self.landmark_observation("unknown"),
            episode_id="312",
            step=157,
            relevant=True,
        )
        irrelevant = self.builder.record_landmark_observation(
            observation=self.landmark_observation(),
            episode_id="312",
            step=158,
            relevant=False,
        )

        self.assertIsNone(unknown)
        self.assertIsNone(irrelevant)
        self.assertEqual(
            self.builder.evidence_store.ids_for_episode("312"),
            (),
        )

    def test_next_decision_references_only_preexisting_evidence(self):
        first_decision = {"action": "NAVIGATE", "direction": "left"}
        _, before = self.builder.observe(
            decision=first_decision,
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157",
        )
        item = self.builder.record_landmark_observation(
            observation=self.landmark_observation(),
            episode_id="312",
            step=157,
            relevant=True,
        )
        second_decision = {"action": "NAVIGATE", "target": "pool end"}
        _, after = self.builder.observe(
            decision=second_decision,
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=160,
            belief_id="belief:312:160",
        )

        self.assertEqual(before.evidence_refs, ())
        self.assertEqual(after.evidence_refs, (item.evidence_id,))

    def test_evidence_store_rejects_duplicate_ids(self):
        item = self.builder.record_landmark_observation(
            observation=self.landmark_observation(),
            episode_id="312",
            step=157,
            relevant=True,
        )
        store = EvidenceStore()
        store.append(item)

        with self.assertRaisesRegex(ValueError, "duplicate evidence_id"):
            store.append(item)

    @staticmethod
    def dialogue_turn():
        return DialogueTurn(
            question_index=1,
            question="What landmark should I use instead?",
            answer="Use lounge chairs instead.",
            trusted_fact="Use lounge chairs instead.",
            instruction_patch=InstructionPatch(
                unreliable_landmark="red sofa",
                replacement_landmark="lounge chairs",
                source="user",
                provenance="dialogue_clarification",
            ),
        )

    def test_dialogue_turn_becomes_human_feedback_evidence(self):
        item, hypothesis, transition = self.builder.record_dialogue_turn(
            turn=self.dialogue_turn(),
            episode_id="312",
            step=157,
        )

        self.assertEqual(item.source_modality.value, "human_feedback")
        self.assertEqual(item.claim["subject"], "lounge chairs")
        self.assertEqual(
            item.claim["predicate"],
            "replaces_unreliable_landmark",
        )
        self.assertEqual(
            hypothesis.hypothesis_type,
            HypothesisType.INSTRUCTION_MISMATCH,
        )
        self.assertEqual(hypothesis.assessment.value, "supported")
        self.assertEqual(transition.transition_type.value, "opened")
        self.assertEqual(
            hypothesis.supporting_evidence_ids,
            (item.evidence_id,),
        )

    def test_active_hypothesis_is_referenced_by_next_proposal(self):
        _, hypothesis, _ = self.builder.record_dialogue_turn(
            turn=self.dialogue_turn(),
            episode_id="312",
            step=157,
        )

        _, envelope = self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "forward"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=160,
            belief_id="belief:312:160",
        )

        self.assertEqual(
            envelope.proposal.uncertainty_state_id,
            hypothesis.hypothesis_id,
        )
        self.assertEqual(
            envelope.evidence_refs,
            hypothesis.supporting_evidence_ids,
        )

    def test_reserved_hypothesis_types_are_stable(self):
        self.assertEqual(
            {item.value for item in HypothesisType},
            {
                "insufficient_observation",
                "intent_ambiguity",
                "instruction_mismatch",
                "wrong_route_branch",
                "path_obstruction",
                "navigation_stagnation",
                "capability_insufficiency",
            },
        )

    def test_lavira_dialogue_boundary_records_answer_before_evidence(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "312"
        trainer.current_step = 157
        trainer.evidence_envelope_builder = self.builder
        turn = self.dialogue_turn()
        trainer.dialogue_recovery = SimpleNamespace(turns=[turn])
        events = []
        trainer._trace = lambda event, **payload: events.append(event)
        _, interaction = self.builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": 1,
                "question": turn.question,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )

        trainer._trace_dialogue_turn(
            turn,
            trigger="mismatch_quorum",
            proposal_id=interaction.proposal.proposal_id,
        )

        self.assertEqual(
            events,
            [
                "dialogue_help_requested",
                "dialogue_help_answered",
                "evidence_item_recorded",
                "hypothesis_transition_recorded",
                "recovery_attempt_recorded",
                "dialogue_facts_updated",
                "outcome_observation_recorded",
                "evidence_envelope_finalized",
            ],
        )

    def test_belief_snapshot_resolves_envelope_reference(self):
        _, envelope = self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "left"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157",
            original_instruction="Walk past the red sofa.",
            active_instruction_patches=(),
        )

        belief = self.builder.belief_store.get(envelope.belief_ref)

        self.assertEqual(
            belief.original_instruction,
            "Walk past the red sofa.",
        )
        self.assertEqual(belief.evidence_ids, envelope.evidence_refs)
        self.assertEqual(belief.active_hypotheses, ())

    def test_successful_validation_resolves_supported_hypothesis(self):
        turn = self.dialogue_turn()
        _, opened, _ = self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )
        outcome = ExecutionValidation(
            question_index=1,
            fact_status="confirmed",
            success=True,
            next_action="continue",
            reason="replacement observed",
        )

        item, resolved, transition = (
            self.builder.record_dialogue_validation(
                outcome=outcome,
                turn=turn,
                episode_id="312",
                step=160,
                boundary="replacement_observation",
                observation={
                    "clarification_landmark_visibility": "observed",
                },
            )
        )

        self.assertEqual(opened.lifecycle.value, "active")
        self.assertEqual(item.relation.value, "supports")
        self.assertEqual(item.status.value, "confirmed")
        self.assertEqual(resolved.lifecycle.value, "resolved")
        self.assertEqual(resolved.assessment.value, "supported")
        self.assertEqual(transition.transition_type.value, "resolved")

    def test_failed_validation_resolves_then_new_answer_reopens(self):
        first_turn = self.dialogue_turn()
        self.builder.record_dialogue_turn(
            turn=first_turn,
            episode_id="312",
            step=157,
        )
        outcome = ExecutionValidation(
            question_index=1,
            fact_status="rolled_back",
            success=False,
            next_action="requery",
            reason="replacement not observed",
        )
        item, contradicted, _ = self.builder.record_dialogue_validation(
            outcome=outcome,
            turn=first_turn,
            episode_id="312",
            step=212,
            boundary="stop_proposal",
            observation={
                "clarification_landmark_visibility": "not_observed",
            },
        )
        second_turn = self.dialogue_turn()
        second_turn.question_index = 2

        _, reopened, transition = self.builder.record_dialogue_turn(
            turn=second_turn,
            episode_id="312",
            step=212,
        )

        self.assertEqual(item.relation.value, "conflicts")
        self.assertEqual(contradicted.assessment.value, "contradicted")
        self.assertEqual(contradicted.lifecycle.value, "resolved")
        self.assertEqual(transition.transition_type.value, "reopened")
        self.assertEqual(reopened.lifecycle.value, "active")

    def test_repeated_provisional_validation_keeps_hypothesis_active(self):
        turn = self.dialogue_turn()
        self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )
        outcome = ExecutionValidation(
            question_index=1,
            fact_status="provisional",
            success=False,
            next_action="gather_evidence",
            reason="goal region remains unverified",
        )

        first_item, first_state, first_transition = (
            self.builder.record_dialogue_validation(
                outcome=outcome,
                turn=turn,
                episode_id="312",
                step=183,
                boundary="replacement_observation",
                observation={"goal_region_supported": False},
            )
        )
        second_item, second_state, second_transition = (
            self.builder.record_dialogue_validation(
                outcome=outcome,
                turn=turn,
                episode_id="312",
                step=214,
                boundary="replacement_observation",
                observation={"goal_region_supported": False},
            )
        )

        self.assertEqual(first_item.relation.value, "unknown")
        self.assertEqual(first_item.status.value, "provisional")
        self.assertEqual(second_item.relation.value, "unknown")
        self.assertEqual(second_item.status.value, "provisional")
        self.assertEqual(first_state.lifecycle.value, "active")
        self.assertEqual(second_state.lifecycle.value, "active")
        self.assertEqual(
            first_transition.transition_type.value,
            "assessment_updated",
        )
        self.assertEqual(
            second_transition.transition_type.value,
            "assessment_updated",
        )

    def test_repeated_success_updates_already_resolved_hypothesis(self):
        turn = self.dialogue_turn()
        self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )
        outcome = ExecutionValidation(
            question_index=1,
            fact_status="confirmed",
            success=True,
            next_action="continue",
            reason="replacement observed",
        )
        self.builder.record_dialogue_validation(
            outcome=outcome,
            turn=turn,
            episode_id="312",
            step=160,
            boundary="replacement_observation",
            observation={"visibility": "observed"},
        )

        _, state, transition = self.builder.record_dialogue_validation(
            outcome=outcome,
            turn=turn,
            episode_id="312",
            step=212,
            boundary="stop_proposal",
            observation={"visibility": "observed"},
        )

        self.assertEqual(state.lifecycle.value, "resolved")
        self.assertEqual(state.assessment.value, "supported")
        self.assertEqual(
            transition.transition_type.value,
            "assessment_updated",
        )
        self.assertEqual(transition.from_lifecycle.value, "resolved")
        self.assertEqual(transition.to_lifecycle.value, "resolved")

    def test_next_proposal_finalizes_previous_outcome_by_id(self):
        _, first = self.builder.observe(
            decision={"action": "NAVIGATE", "direction": "left"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157",
        )
        self.builder.observe(
            decision={"action": "NAVIGATE", "target": "lounge chairs"},
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=160,
            belief_id="belief:312:160",
        )

        outcomes = self.builder.drain_finalized_outcomes()
        finalized = self.builder.drain_finalized_envelopes()

        self.assertEqual(len(outcomes), 1)
        self.assertEqual(
            outcomes[0].proposal_id,
            first.proposal.proposal_id,
        )
        self.assertEqual(outcomes[0].start_step, 157)
        self.assertEqual(outcomes[0].end_step, 160)
        self.assertEqual(outcomes[0].outcome_status.value, "inconclusive")
        self.assertEqual(
            finalized[0].outcome_ref,
            outcomes[0].outcome_id,
        )
        self.assertIsNone(first.outcome_ref)

    def test_successful_stop_finalizes_as_matched(self):
        _, envelope = self.builder.observe(
            decision={"action": "STOP", "target": "platform"},
            decision_kind=DecisionKind.VISION_ACTION,
            episode_id="312",
            step=212,
            belief_id="belief:312:212",
        )

        self.builder.finalize_episode(
            episode_id="312",
            end_step=213,
            metrics={"success": 1.0, "distance_to_goal": 2.6},
        )
        outcome = self.builder.drain_finalized_outcomes()[0]

        self.assertEqual(outcome.proposal_id, envelope.proposal.proposal_id)
        self.assertEqual(outcome.outcome_status.value, "matched")
        self.assertEqual(
            outcome.observations["boundary"],
            "episode_end",
        )

    def test_human_clarification_records_completed_recovery_attempt(self):
        turn = self.dialogue_turn()
        _, interaction = self.builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": turn.question_index,
                "question": turn.question,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )
        item, hypothesis, _ = self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )

        attempt = self.builder.record_recovery_attempt(
            episode_id="312",
            step=157,
            question_index=1,
            produced_evidence_ids=(item.evidence_id,),
            hypothesis_ids=(hypothesis.hypothesis_id,),
            proposal_id=interaction.proposal.proposal_id,
        )

        self.assertEqual(attempt.status.value, "completed")
        self.assertEqual(
            attempt.action,
            "request_human_clarification",
        )
        self.assertEqual(
            attempt.produced_evidence_ids,
            (item.evidence_id,),
        )
        self.assertEqual(
            attempt.proposal_id,
            interaction.proposal.proposal_id,
        )
        self.assertEqual(
            attempt.schema_name,
            "mis_vln.recovery_attempt",
        )
        self.assertEqual(attempt.schema_version, "1.2.0")
        self.assertIs(
            self.builder.recovery_attempt_store.get(
                attempt.recovery_attempt_id
            ),
            attempt,
        )

    def test_recovery_attempt_rejects_unresolvable_proposal(self):
        item, hypothesis, _ = self.builder.record_dialogue_turn(
            turn=self.dialogue_turn(),
            episode_id="312",
            step=157,
        )

        with self.assertRaisesRegex(ValueError, "does not resolve"):
            self.builder.record_recovery_attempt(
                episode_id="312",
                step=157,
                question_index=1,
                produced_evidence_ids=(item.evidence_id,),
                hypothesis_ids=(hypothesis.hypothesis_id,),
                proposal_id="proposal:missing",
            )

    def test_recovery_attempt_rejects_answer_for_different_question(self):
        turn = self.dialogue_turn()
        _, interaction = self.builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": turn.question_index,
                "question": "A different prepared question",
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )
        item, hypothesis, _ = self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )

        with self.assertRaisesRegex(
            ValueError,
            "matching post-proposal human answer",
        ):
            self.builder.record_recovery_attempt(
                episode_id="312",
                step=157,
                question_index=turn.question_index,
                produced_evidence_ids=(item.evidence_id,),
                hypothesis_ids=(hypothesis.hypothesis_id,),
                proposal_id=interaction.proposal.proposal_id,
            )

    def test_typed_interaction_outcome_links_new_human_evidence(self):
        turn = self.dialogue_turn()
        _, interaction = self.builder.observe(
            decision={
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": turn.question_index,
                "question": turn.question,
            },
            decision_kind=DecisionKind.INTERACTION_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:interaction",
        )
        item, _, _ = self.builder.record_dialogue_turn(
            turn=turn,
            episode_id="312",
            step=157,
        )

        self.builder.finalize_action_outcome(
            episode_id="312",
            proposal_id=interaction.proposal.proposal_id,
            end_step=157,
            observations={
                "boundary": "human_clarification_answer",
                "answer_received": True,
            },
            outcome_status=OutcomeStatus.MATCHED,
        )
        outcome = self.builder.drain_finalized_outcomes()[0]

        self.assertEqual(outcome.outcome_status.value, "matched")
        self.assertEqual(outcome.evidence_ids, (item.evidence_id,))

    def test_typed_recovery_outcome_records_activation_result(self):
        _, recovery = self.builder.observe(
            decision={
                "action": "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                "landmark": "red sofa",
            },
            decision_kind=DecisionKind.RECOVERY_ACTION,
            episode_id="312",
            step=157,
            belief_id="belief:312:157:recovery",
        )

        self.builder.finalize_action_outcome(
            episode_id="312",
            proposal_id=recovery.proposal.proposal_id,
            end_step=157,
            observations={
                "boundary": "recovery_activation",
                "activated": True,
            },
            outcome_status=OutcomeStatus.MATCHED,
        )
        outcome = self.builder.drain_finalized_outcomes()[0]

        self.assertEqual(outcome.outcome_status, OutcomeStatus.MATCHED)
        self.assertTrue(outcome.observations["activated"])

    def test_shadow_recommendation_actual_action_mapping(self):
        adapter = self.builder.adapter
        cases = (
            (
                DecisionKind.RECOVERY_ACTION,
                "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY",
                GateDecision.SUSPICIOUS,
            ),
            (
                DecisionKind.INTERACTION_ACTION,
                "REQUEST_HUMAN_CLARIFICATION",
                GateDecision.ASK,
            ),
            (
                DecisionKind.INTERACTION_ACTION,
                "SKIP_HUMAN_CLARIFICATION",
                GateDecision.ALLOW,
            ),
        )

        for sequence, (kind, action, recommendation) in enumerate(cases):
            with self.subTest(kind=kind, action=action):
                proposal = adapter.to_action_proposal(
                    decision={"action": action},
                    decision_kind=kind,
                    episode_id="312",
                    step=157,
                    sequence=sequence,
                    belief_id=f"belief:312:157:{sequence}",
                )
                self.assertTrue(
                    LaViRA._shadow_recommendation_matches_actual(
                        proposal,
                        recommendation,
                    )
                )
                self.assertFalse(
                    LaViRA._shadow_recommendation_matches_actual(
                        proposal,
                        GateDecision.GATHER_EVIDENCE,
                    )
                )


if __name__ == "__main__":
    unittest.main()
