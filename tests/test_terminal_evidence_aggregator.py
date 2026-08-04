import unittest

from vlnce_baselines.evidence.contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.terminal_evidence_aggregator import (
    TerminalEvidenceAggregator,
)


class TerminalEvidenceAggregatorTest(unittest.TestCase):
    region = "poolside standing surface"

    @staticmethod
    def item(
        sequence,
        *,
        producer,
        predicate,
        relation=EvidenceRelation.SUPPORTS,
        step=252,
        subject=None,
        object_=None,
        provenance=None,
    ):
        return EvidenceItem(
            evidence_id=f"evidence:312:{step}:test:{sequence}",
            episode_id="312",
            step=step,
            node_id="node:312:terminal",
            source_modality=(
                EvidenceModality.VISION
                if producer == "visual_goal_region_producer"
                else EvidenceModality.GEOMETRY
                if producer == "goal_region_geometry_binder"
                else EvidenceModality.EXECUTION
            ),
            evidence_level=EvidenceLevel.DERIVED,
            producer=producer,
            claim={
                "subject": subject or "poolside standing surface",
                "predicate": predicate,
                "object": object_ or "episode:312:step:252",
            },
            relation=relation,
            status=EvidenceStatus.PROVISIONAL,
            observation={},
            provenance=provenance or {},
        )

    def supported_chain(self):
        visual = self.item(
            0,
            producer="visual_goal_region_producer",
            predicate="identified_in_image",
        )
        geometry_provenance = {
            "source_visual_evidence_id": visual.evidence_id,
        }
        return (
            visual,
            self.item(
                1,
                producer="goal_region_geometry_binder",
                predicate="goal_region_reachable",
                provenance=geometry_provenance,
            ),
            self.item(
                2,
                producer="goal_region_geometry_binder",
                predicate="agent_in_goal_region",
                subject="agent",
                object_=self.region,
                provenance=geometry_provenance,
            ),
            self.item(
                3,
                producer="terminal_continuity_producer",
                predicate="supports_terminal_transition",
            ),
        )

    def setUp(self):
        self.aggregator = TerminalEvidenceAggregator()

    def test_complete_linked_chain_supports_terminal_completion(self):
        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=252,
            sequence=4,
            goal_region_label=self.region,
            evidence_items=self.supported_chain(),
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.SUPPORTS)
        self.assertEqual(
            aggregate.claim["predicate"],
            "terminal_completion_supported",
        )
        self.assertEqual(
            aggregate.observation["contributing_evidence_ids"],
            tuple(item.evidence_id for item in self.supported_chain()),
        )

    def test_unknown_continuity_preserves_unknown(self):
        items = list(self.supported_chain())
        items[-1] = self.item(
            3,
            producer="terminal_continuity_producer",
            predicate="supports_terminal_transition",
            relation=EvidenceRelation.UNKNOWN,
        )

        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=252,
            sequence=4,
            goal_region_label=self.region,
            evidence_items=tuple(items),
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.UNKNOWN)
        self.assertEqual(
            aggregate.observation["unresolved_predicates"],
            ("supports_terminal_transition",),
        )

    def test_any_current_conflict_dominates(self):
        items = list(self.supported_chain())
        items[1] = self.item(
            1,
            producer="goal_region_geometry_binder",
            predicate="goal_region_reachable",
            relation=EvidenceRelation.CONFLICTS,
            provenance=items[1].provenance,
        )

        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=252,
            sequence=4,
            goal_region_label=self.region,
            evidence_items=tuple(items),
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.CONFLICTS)
        self.assertEqual(
            aggregate.observation["conflicting_predicates"],
            ("goal_region_reachable",),
        )

    def test_unlinked_geometry_cannot_support_terminal_completion(self):
        items = tuple(
            EvidenceItem(
                **{
                    **item.__dict__,
                    "provenance": {},
                }
            )
            if item.producer == "goal_region_geometry_binder"
            else item
            for item in self.supported_chain()
        )

        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=252,
            sequence=4,
            goal_region_label=self.region,
            evidence_items=items,
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.UNKNOWN)
        self.assertIn(
            "goal_region_reachable",
            aggregate.observation["unresolved_predicates"],
        )

    def test_latest_predicate_evidence_replaces_older_support(self):
        items = self.supported_chain() + (
            self.item(
                4,
                producer="terminal_continuity_producer",
                predicate="supports_terminal_transition",
                relation=EvidenceRelation.CONFLICTS,
                step=253,
            ),
        )

        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=253,
            sequence=5,
            goal_region_label=self.region,
            evidence_items=items,
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.CONFLICTS)
        self.assertIn(
            items[-1].evidence_id,
            aggregate.observation["contributing_evidence_ids"],
        )
        self.assertNotIn(
            items[-2].evidence_id,
            aggregate.observation["contributing_evidence_ids"],
        )

    def test_mismatched_region_is_not_combined(self):
        items = list(self.supported_chain())
        items[2] = self.item(
            2,
            producer="goal_region_geometry_binder",
            predicate="agent_in_goal_region",
            subject="agent",
            object_="kitchen floor",
            provenance=items[2].provenance,
        )

        aggregate = self.aggregator.aggregate(
            episode_id="312",
            step=252,
            sequence=4,
            goal_region_label=self.region,
            evidence_items=tuple(items),
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.UNKNOWN)

    def test_builder_appends_terminal_aggregate(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-terminal-aggregate",
            experiment_id="R4-TERMINAL-AGGREGATE",
        )
        for item in self.supported_chain():
            builder.evidence_store.append(item)

        aggregate = builder.record_terminal_evidence_aggregate(
            episode_id="312",
            step=252,
            goal_region_label=self.region,
        )

        self.assertEqual(aggregate.relation, EvidenceRelation.SUPPORTS)
        self.assertEqual(
            builder.evidence_store.ids_for_episode("312")[-1],
            aggregate.evidence_id,
        )


if __name__ == "__main__":
    unittest.main()
