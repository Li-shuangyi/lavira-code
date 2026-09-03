import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from vlnce_baselines.control.contracts import freeze_value
from vlnce_baselines.control.state_model import CanonicalTaskState
from vlnce_baselines.control import CanonicalTaskStateStore
from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    HypothesisAssessment,
    LandmarkBeliefType,
    HypothesisLifecycle,
    HypothesisRevisionRef,
    HypothesisState,
    HypothesisType,
    GateDecision,
)
from vlnce_baselines.evidence.landmark_belief_assessor import (
    LandmarkBeliefAssessor,
)
from vlnce_baselines.evidence.landmark_context_evidence import (
    LandmarkContextEvidenceProducer,
)
from vlnce_baselines.evidence.envelope_builder import EvidenceEnvelopeBuilder
from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.workflows import RecoveryExecutionWorkflow
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)


class LandmarkBeliefAssessorTest(unittest.TestCase):
    def setUp(self):
        self.assessor = LandmarkBeliefAssessor()
        self.context_producer = LandmarkContextEvidenceProducer()

    def assess(self, evidence, *, state=None, route=True, frontier=True):
        state = state or self.state()
        context = self.context_producer.produce(
            state=state,
            step=3,
            sequence_start=len(evidence),
            route_landmark_expected=route,
            observation_frontier_grounded=frontier,
        )
        return self.assessor.assess(
            state=state,
            evidence_items=(*evidence, *context),
        )

    @staticmethod
    def evidence(
        index, visibility, location, *, positive_grounded=False,
        spatial_revision=0, coverage_id="coverage:7:objective:7:0:0:1",
    ):
        return EvidenceItem(
            evidence_id=f"evidence:7:{index}:landmark:{index}",
            episode_id="7",
            step=index,
            node_id=f"node:7:{location}",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="legacy_landmark_observation_adapter",
            claim={
                "subject": "piano",
                "predicate": "visible_at",
                "object": f"node:7:{location}",
            },
            relation=(
                EvidenceRelation.SUPPORTS
                if visibility == "observed"
                else EvidenceRelation.CONFLICTS
            ),
            status=EvidenceStatus.PROVISIONAL,
            observation={
                "visibility": visibility,
                "positive_grounded": positive_grounded,
                "positive_quorum_met": False,
            },
            provenance={
                "source": "vision_atomic",
                "location_id": location,
                "visual_coverage_id": coverage_id,
                "objective_id": "objective:7:0",
                "route_version": 0,
                "spatial_revision": spatial_revision,
            },
        )

    @staticmethod
    def state(*, disposition="exhausted", include_positive=False):
        observations = [
            freeze_value({
                "position_bucket": (1, 1),
                "visibility": "not_observed",
            }),
            freeze_value({
                "position_bucket": (2, 1),
                "visibility": "not_observed",
            }),
        ]
        if include_positive:
            observations.append(freeze_value({
                "position_bucket": (2, 1),
                "visibility": "observed",
            }))
        return CanonicalTaskState(
            episode_id="7",
            objective_id="objective:7:0",
            instruction="Pass the piano",
            todos=tuple(freeze_value(item) for item in (
                {
                    "content": "Enter the living room",
                    "status": "completed",
                    "result": "proposal-bound arrival",
                },
                {
                    "content": "Wait by the piano",
                    "status": "pending",
                    "result": "",
                },
            )),
            route_version=0,
            spatial_revision=0,
            visual_coverage_id="coverage:7:objective:7:0:0:1",
            visual_coverage_objective_id="objective:7:0",
            visual_coverage_landmark="piano",
            visual_coverage_search_region="living room",
            visual_coverage_observations=tuple(observations),
            visual_coverage_determinate_count=len(observations),
            visual_coverage_extra_position_used=True,
            visual_coverage_pending_request=(
                freeze_value({"kind": "local_next_best_view"})
                if disposition == "gathering"
                else freeze_value({"kind": "exhausted"})
            ),
            visual_coverage_disposition=disposition,
        )

    def test_two_locations_from_one_source_support_belief_not_source_vote(self):
        evidence = (
            self.evidence(1, "not_observed", "4"),
            self.evidence(2, "not_observed", "9"),
        )
        result = self.assess(evidence)

        self.assertTrue(self.assessor.ask_ready(result))
        self.assertEqual(
            result.assessment(LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH),
            HypothesisAssessment.SUPPORTED,
        )
        for belief_type in (
            LandmarkBeliefType.ROUTE_LANDMARK_EXPECTED,
            LandmarkBeliefType.OBSERVATION_FRONTIER_GROUNDED,
            LandmarkBeliefType.BOUNDED_VISUAL_VERIFICATION_COMPLETE,
            LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH,
            LandmarkBeliefType.ACTION_RELEVANT_AMBIGUITY,
        ):
            belief = next(
                item for item in result.beliefs
                if item.belief_type is belief_type
            )
            self.assertTrue(belief.supporting_evidence_ids, belief_type)
        autonomous = next(
            item for item in result.beliefs
            if item.belief_type
            is LandmarkBeliefType.AUTONOMOUS_DISCRIMINATOR_AVAILABLE
        )
        self.assertTrue(autonomous.conflicting_evidence_ids)
        aggregate = self.assessor.aggregate_evidence(
            result,
            evidence_items=(
                *evidence,
                *self.context_producer.produce(
                    state=self.state(),
                    step=3,
                    sequence_start=len(evidence),
                    route_landmark_expected=True,
                    observation_frontier_grounded=True,
                ),
            ),
            step=3,
            sequence=2,
        )
        self.assertEqual(
            aggregate.provenance["negative_visual_evidence_ids"],
            (evidence[0].evidence_id, evidence[1].evidence_id),
        )
        self.assertGreater(
            len(aggregate.provenance["atomic_evidence_ids"]), 2
        )
        self.assertNotIn("source_count", aggregate.observation)

    def test_one_coverage_transaction_keeps_prior_position_across_revision(self):
        state = CanonicalTaskState(
            **{**self.state().__dict__, "spatial_revision": 2}
        )
        evidence = (
            self.evidence(1, "not_observed", "4", spatial_revision=1),
            self.evidence(2, "not_observed", "9", spatial_revision=2),
        )

        self.assertTrue(self.assessor.ask_ready(self.assess(evidence, state=state)))

    def test_prior_coverage_transaction_cannot_support_current_belief(self):
        evidence = (
            self.evidence(
                1, "not_observed", "4", coverage_id="coverage:old"
            ),
            self.evidence(2, "not_observed", "9"),
        )

        self.assertFalse(self.assessor.ask_ready(self.assess(evidence)))

    def test_positive_observation_contradicts_mismatch(self):
        evidence = (
            self.evidence(1, "not_observed", "4"),
            self.evidence(2, "not_observed", "9"),
            self.evidence(3, "observed", "9", positive_grounded=True),
        )
        result = self.assess(
            evidence, state=self.state(include_positive=True)
        )

        self.assertFalse(self.assessor.ask_ready(result))
        self.assertEqual(
            result.assessment(LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH),
            HypothesisAssessment.CONTRADICTED,
        )

    def test_token_only_positive_cannot_contradict_mismatch(self):
        evidence = (
            self.evidence(1, "not_observed", "4"),
            self.evidence(2, "not_observed", "9"),
            self.evidence(3, "observed", "9"),
        )

        result = self.assess(
            evidence, state=self.state(include_positive=True)
        )

        self.assertTrue(self.assessor.ask_ready(result))
        self.assertEqual(
            result.assessment(LandmarkBeliefType.EXPECTED_LANDMARK_MISMATCH),
            HypothesisAssessment.SUPPORTED,
        )

    def test_todo_progress_evidence_records_only_new_completion(self):
        state = self.state()
        builder = EvidenceEnvelopeBuilder("run", "experiment")
        previous = [
            {"content": "Enter room", "status": "pending", "result": ""},
            {"content": "Wait by piano", "status": "pending", "result": ""},
        ]
        proposed = [
            {
                "content": "Enter room",
                "status": "completed",
                "result": "Inside the room",
            },
            {"content": "Wait by piano", "status": "pending", "result": ""},
        ]

        item = builder.record_todo_progress_evidence(
            state=state,
            proposed_todos=proposed,
            previous_planning_todos=previous,
            proposal_id="proposal:7:language",
            step=3,
        )

        self.assertEqual(item.source_modality, EvidenceModality.LANGUAGE)
        self.assertEqual(
            item.observation["completed_todos"][0]["index"], 0
        )
        self.assertEqual(
            builder.evidence_store.get(item.evidence_id), item
        )

    def test_language_decision_evidence_grounds_canonical_todo(self):
        store = CanonicalTaskStateStore()
        store.start_episode("7", "Enter room then wait by piano")
        store.install_todos([
            {"content": "Enter room", "status": "pending", "result": ""},
            {"content": "Wait by piano", "status": "pending", "result": ""},
        ])
        proposed, _, version = store.preview_todo_updates([
            {"index": 0, "status": "completed", "result": "Room visible"},
        ])
        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "7"
        trainer.current_step = 4
        trainer.original_instruction = "Enter room then wait by piano"
        trainer.instruction = trainer.original_instruction
        trainer.task_state_store = RecoveryExecutionWorkflow(store)
        trainer.agent = SimpleNamespace(todo_list=store.state.todo_list())
        trainer.evidence_envelope_builder = EvidenceEnvelopeBuilder(
            "run", "experiment",
            gate_policy=InstructionMismatchShadowDecisionGate(),
        )
        trainer.evidence_decision_workflow = None
        trainer.terminal_stop_workflow = None
        trainer.dialogue_recovery = None
        trainer.landmark_not_observed_detector = LandmarkNotObservedDetector(
            "piano"
        )
        trainer.landmark_relevance_landmark = "piano"
        trainer._trace = Mock()
        decision = {
            "action": "NAVIGATE",
            "direction": "forward",
            "_task_state_transition": {
                "expected_state_version": version,
                "todos": proposed,
            },
        }

        observed = trainer._observe_high_level_decision(
            decision, DecisionKind.LANGUAGE_ACTION
        )
        trainer._commit_decision_task_state(observed)

        self.assertEqual(store.state.todos[0]["status"], "completed")
        evidence_id = store.state.todo_evidence_ids[-1]
        evidence = trainer.evidence_envelope_builder.evidence_store.get(
            evidence_id
        )
        self.assertEqual(
            evidence.claim["predicate"], "ordered_todo_progress_observed"
        )
        self.assertTrue(trainer._route_landmark_is_expected())

    def test_pending_bounded_view_keeps_ask_inconclusive(self):
        evidence = (self.evidence(1, "not_observed", "4"),)
        result = self.assess(
            evidence, state=self.state(disposition="gathering")
        )

        self.assertFalse(self.assessor.ask_ready(result))
        self.assertEqual(
            result.assessment(
                LandmarkBeliefType.AUTONOMOUS_DISCRIMINATOR_AVAILABLE
            ),
            HypothesisAssessment.SUPPORTED,
        )

    def test_frontier_uses_completed_prerequisites_not_global_todo_status(self):
        state = CanonicalTaskState(
            episode_id="7",
            objective_id="objective:7:0",
            instruction="Enter the room and wait by the piano",
            todos=tuple(freeze_value(item) for item in (
                {
                    "content": "Enter the room",
                    "status": "completed",
                    "result": "proposal-bound arrival evidence",
                },
                {"content": "Wait by the piano", "status": "pending"},
            )),
            todo_progress_status="proposed",
            todo_evidence_ids=(),
        )

        self.assertTrue(LaViRA._observation_frontier_is_grounded(state))

        stale = CanonicalTaskState(
            **{
                **state.__dict__,
                "todos": tuple(freeze_value(item) for item in (
                    {
                        "content": "Enter the room",
                        "status": "pending",
                        "result": "",
                    },
                    {"content": "Wait by the piano", "status": "pending"},
                )),
            }
        )
        self.assertFalse(LaViRA._observation_frontier_is_grounded(stale))

    def test_stale_coverage_fails_closed(self):
        state = self.state()
        stale = CanonicalTaskState(
            **{
                **state.__dict__,
                "objective_id": "objective:7:1",
            }
        )
        with self.assertRaisesRegex(RuntimeError, "stale visual coverage"):
            self.assessor.assess(state=stale, evidence_items=())

    def test_stale_atomic_evidence_cannot_support_current_belief(self):
        stale = self.evidence(1, "not_observed", "4")
        stale = EvidenceItem(
            **{
                **stale.__dict__,
                "provenance": {
                    **stale.provenance,
                    "route_version": 9,
                },
            }
        )
        result = self.assess(
            (stale, self.evidence(2, "not_observed", "9"))
        )

        self.assertFalse(self.assessor.ask_ready(result))

    def test_belief_aggregate_authorizes_typed_interaction_gate(self):
        evidence = (
            self.evidence(1, "not_observed", "4"),
            self.evidence(2, "not_observed", "9"),
        )
        beliefs = self.assess(evidence)
        context = self.context_producer.produce(
            state=self.state(),
            step=3,
            sequence_start=len(evidence),
            route_landmark_expected=True,
            observation_frontier_grounded=True,
        )
        aggregate = self.assessor.aggregate_evidence(
            beliefs,
            evidence_items=(*evidence, *context),
            step=3,
            sequence=2,
        )
        hypothesis = HypothesisState(
            hypothesis_id="hypothesis:belief",
            episode_id="7",
            hypothesis_type=HypothesisType.INSTRUCTION_MISMATCH,
            assessment=HypothesisAssessment.SUPPORTED,
            lifecycle=HypothesisLifecycle.ACTIVE,
            supporting_evidence_ids=(aggregate.evidence_id,),
            conflicting_evidence_ids=(),
            transition_ids=("transition:open",),
        )
        evidence_items = (*evidence, *context, aggregate)
        proposal = ActionProposal(
            proposal_id="proposal:7:3:interaction_action:0",
            episode_id="7",
            step=3,
            decision_kind=DecisionKind.INTERACTION_ACTION,
            action="REQUEST_HUMAN_CLARIFICATION",
            parameters={
                "question_index": 1,
                "question": "Which landmark should I use instead?",
                "landmark": "piano",
                "aggregate_evidence_id": aggregate.evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": ("different route answer",),
                "question_budget_remaining": 3,
            },
            evidence_ids=tuple(item.evidence_id for item in evidence_items),
            belief_id="belief:7:3",
            expected_outcome={},
            producer="test",
            uncertainty_state_id=hypothesis.hypothesis_id,
        )
        belief = BeliefSnapshot(
            belief_id=proposal.belief_id,
            episode_id="7",
            step=3,
            original_instruction="Pass the piano",
            active_instruction_patches=(),
            active_hypotheses=(hypothesis.hypothesis_id,),
            evidence_ids=proposal.evidence_ids,
            hypothesis_revision_refs=(
                HypothesisRevisionRef(
                    hypothesis_id=hypothesis.hypothesis_id,
                    through_transition_id="transition:open",
                ),
            ),
        )

        result = InstructionMismatchShadowDecisionGate().evaluate(
            proposal=proposal,
            belief=belief,
            evidence_items=evidence_items,
            hypotheses=(hypothesis,),
        )

        self.assertEqual(result.decision, GateDecision.ASK)

    def test_runtime_commits_belief_before_recovery_edge(self):
        store = CanonicalTaskStateStore()
        store.start_episode("7", "Pass the chandelier and wait by the piano")
        store.install_todos([
            {"content": "Enter living room", "status": "completed", "result": "inside"},
            {"content": "Pass chandelier", "status": "pending", "result": ""},
            {"content": "Wait by piano", "status": "pending", "result": ""},
        ])
        store.ground_immediate_route_prerequisite_from_arrival(
            expected_objective_id=store.state.objective_id,
            expected_route_version=store.state.route_version,
            final_landmark="piano",
            proposal_id="proposal:7:vision:1",
            target_description="central chandelier",
        )
        store.start_visual_coverage(
            landmark="piano", search_region="living room"
        )
        detector = LandmarkNotObservedDetector("piano")
        builder = EvidenceEnvelopeBuilder("run", "experiment")
        for index, (position, heading, location) in enumerate((
            ((1, 1), "forward", "4"),
            ((2, 1), "left", "9"),
        )):
            if index:
                store.record_spatial_revision("map:second-position")
            store.record_visual_coverage_observation(
                position_bucket=position,
                heading_sector=heading,
                spatial_revision=store.state.spatial_revision,
                visibility="not_observed",
                unknown_reason=None,
                frame_id=f"frame:{position}:{heading}",
            )
            observation = detector.observe(
                "not_observed",
                source="vision_atomic",
                location_id=location,
            )
            builder.record_landmark_observation(
                observation=observation,
                episode_id="7",
                step=index + 1,
                relevant=True,
                canonical_binding={
                    "visual_coverage_id": store.state.visual_coverage_id,
                    "objective_id": store.state.objective_id,
                    "route_version": store.state.route_version,
                    "spatial_revision": store.state.spatial_revision,
                },
            )
        store.mark_visual_extra_position_used()
        store.set_visual_observation_request({
            "kind": "exhausted",
            "landmark": "piano",
            "search_region": "living room",
        })

        trainer = LaViRA.__new__(LaViRA)
        trainer.current_episode_id = "7"
        trainer.current_step = 3
        trainer.task_state_store = RecoveryExecutionWorkflow(store)
        trainer.evidence_envelope_builder = builder
        trainer.landmark_not_observed_detector = detector
        trainer.landmark_relevance_landmark = "piano"
        trainer.agent = SimpleNamespace(todo_list=store.state.todo_list())
        trainer._record_landmark_observation = Mock()
        trainer._trace = Mock()

        self.assertTrue(trainer._route_landmark_is_expected())
        self.assertFalse(trainer._atomic_visual_is_relevant())
        trainer._assess_bounded_landmark_beliefs()

        belief_trace = next(
            call for call in trainer._trace.call_args_list
            if call.args[0] == "landmark_belief_snapshot_committed"
        )
        self.assertTrue(belief_trace.kwargs["ask_ready"])
        self.assertIsNotNone(store.state.landmark_belief_snapshot_id)
        aggregate_id = builder.landmark_conflict_aggregate_id(
            episode_id="7", landmark="piano"
        )
        self.assertIn("landmark_belief_mismatch", aggregate_id)
        authorized = trainer._record_landmark_observation.call_args.kwargs[
            "authorized_observation"
        ]
        self.assertTrue(authorized.newly_detected)
        self.assertFalse(authorized.negative_quorum_met)


if __name__ == "__main__":
    unittest.main()
