import unittest
from types import SimpleNamespace

from vlnce_baselines.evidence.contracts import (
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    GateDecision,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from vlnce_baselines.evidence.landmark_conflict_assessor import (
    LandmarkConflictAssessor,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.injection.dialogue_recovery import (
    DialogueTurn,
    InstructionPatch,
)


class LandmarkConflictAggregatorTest(unittest.TestCase):
    def test_early_ask_threshold_opens_supported_hypothesis(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="early-ask",
            experiment_id="EXP-045",
            conflict_aggregator=LandmarkConflictEvidenceAggregator(
                LandmarkConflictAssessor(1, 1, 1)
            ),
        )
        builder.record_landmark_observation(
            observation=SimpleNamespace(
                landmark="treadmill",
                source="vision_frame",
                location_id="3",
                visibility=SimpleNamespace(value="not_observed"),
            ),
            episode_id="670",
            step=211,
            relevant=True,
        )

        aggregate = builder.drain_aggregated_evidence()[0]
        hypothesis, _ = builder.drain_aggregate_hypothesis_transitions()[0]
        self.assertEqual(
            builder.landmark_conflict_aggregate_id(
                episode_id="670", landmark="treadmill"
            ),
            aggregate.evidence_id,
        )
        self.assertIn(aggregate.evidence_id, hypothesis.supporting_evidence_ids)

    @staticmethod
    def atomic(
        sequence,
        *,
        subject="red sofa",
        source="vision_frame",
        location="0",
        step=80,
    ):
        return EvidenceItem(
            evidence_id=f"evidence:312:{step}:atomic:{sequence}",
            episode_id="312",
            step=step,
            node_id=f"node:312:{location}",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="test",
            claim={
                "subject": subject,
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

    def test_different_landmarks_never_combine_into_quorum(self):
        assessor = LandmarkConflictAssessor()
        items = (
            self.atomic(1, subject="red sofa", source="vision_frame"),
            self.atomic(
                2,
                subject="blue chair",
                source="language_panorama",
            ),
            self.atomic(
                3,
                subject="red sofa",
                source="language_panorama",
                location="1",
            ),
        )

        assessments = {
            item.subject: item for item in assessor.assess_each(items)
        }

        self.assertFalse(assessments["red sofa"].quorum_reached)
        self.assertEqual(
            assessments["red sofa"].observation_count,
            2,
        )
        self.assertFalse(assessments["blue chair"].quorum_reached)

    def test_first_diverse_quorum_produces_canonical_aggregate(self):
        items = (
            self.atomic(1, source="vision_frame", location="0"),
            self.atomic(
                2,
                source="language_panorama",
                location="0",
            ),
            self.atomic(3, source="vision_frame", location="1"),
        )
        aggregator = LandmarkConflictEvidenceAggregator()

        aggregate = aggregator.aggregate(
            trigger_item=items[-1],
            evidence_items=items,
            episode_id="312",
            step=157,
            sequence=3,
        )

        self.assertIsNotNone(aggregate)
        self.assertEqual(aggregate.evidence_level.value, "aggregated")
        self.assertEqual(aggregate.status.value, "confirmed")
        self.assertEqual(
            aggregate.claim["predicate"],
            "not_visible_across_diverse_observations",
        )
        self.assertEqual(
            aggregate.provenance["atomic_evidence_ids"],
            tuple(item.evidence_id for item in items),
        )
        self.assertEqual(aggregate.observation["source_count"], 2)
        self.assertEqual(aggregate.observation["location_count"], 2)

    def test_builder_appends_aggregate_once_and_next_proposal_refs_it(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="run-r2",
            experiment_id="R2",
            gate_policy=InstructionMismatchShadowDecisionGate(),
        )
        observations = (
            ("vision_frame", "0", 80),
            ("language_panorama", "0", 81),
            ("vision_frame", "1", 157),
        )
        for source, location, step in observations:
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
        aggregates = builder.drain_aggregated_evidence()
        aggregate = aggregates[0]
        hypothesis_events = (
            builder.drain_aggregate_hypothesis_transitions()
        )
        hypothesis, transition = hypothesis_events[0]
        builder.record_landmark_observation(
            observation=SimpleNamespace(
                landmark="red sofa",
                source="language_panorama",
                location_id="2",
                visibility=SimpleNamespace(value="not_observed"),
            ),
            episode_id="312",
            step=159,
            relevant=True,
        )

        _, envelope = builder.observe(
            decision={"action": "NAVIGATE", "direction": "left"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=160,
            belief_id="belief:312:160",
        )

        self.assertEqual(len(aggregates), 1)
        self.assertEqual(len(hypothesis_events), 1)
        self.assertEqual(transition.transition_type.value, "opened")
        self.assertEqual(
            transition.evidence_ids,
            (aggregate.evidence_id,),
        )
        self.assertEqual(
            hypothesis.supporting_evidence_ids,
            (aggregate.evidence_id,),
        )
        self.assertEqual(builder.drain_aggregated_evidence(), ())
        self.assertEqual(
            builder.drain_aggregate_hypothesis_transitions(),
            (),
        )
        self.assertIn(aggregate.evidence_id, envelope.evidence_refs)
        self.assertEqual(
            envelope.proposal.uncertainty_state_id,
            hypothesis.hypothesis_id,
        )
        self.assertEqual(
            envelope.gate_result.decision,
            GateDecision.GATHER_EVIDENCE,
        )
        self.assertEqual(
            envelope.gate_result.conflicting_evidence_ids,
            (aggregate.evidence_id,),
        )

    def test_human_answer_updates_hypothesis_opened_by_quorum(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="run-r2",
            experiment_id="R2",
        )
        observations = (
            ("vision_frame", "0", 80),
            ("language_panorama", "0", 81),
            ("vision_frame", "1", 157),
        )
        for source, location, step in observations:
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
        _, opened_transition = (
            builder.drain_aggregate_hypothesis_transitions()[0]
        )
        turn = DialogueTurn(
            question_index=1,
            question="What landmark should I use instead?",
            answer="Use lounge chairs instead.",
            trusted_fact="Use lounge chairs instead.",
            instruction_patch=InstructionPatch(
                unreliable_landmark="red sofa",
                replacement_landmark="lounge chairs",
            ),
        )

        human_item, hypothesis, answer_transition = (
            builder.record_dialogue_turn(
                turn=turn,
                episode_id="312",
                step=157,
            )
        )

        self.assertEqual(
            opened_transition.transition_type.value,
            "opened",
        )
        self.assertEqual(
            answer_transition.transition_type.value,
            "assessment_updated",
        )
        self.assertEqual(
            answer_transition.evidence_ids,
            (human_item.evidence_id,),
        )
        self.assertEqual(
            hypothesis.supporting_evidence_ids,
            (aggregate.evidence_id, human_item.evidence_id),
        )


if __name__ == "__main__":
    unittest.main()
