import unittest
from dataclasses import replace

from vlnce_baselines.evidence.contracts import (
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)
from vlnce_baselines.evidence.envelope_builder import (
    ObserveOnlyEnvelopeBuilder,
)
from vlnce_baselines.evidence.evidence_selection import (
    DecisionTimeEvidenceSelectionPolicy,
)
from vlnce_baselines.evidence.legacy_adapter import LegacyDecisionAdapter


def evidence(evidence_id, *, episode_id="312", step=10):
    return EvidenceItem(
        evidence_id=evidence_id,
        episode_id=episode_id,
        step=step,
        node_id=f"node:{episode_id}:test",
        source_modality=EvidenceModality.VISION,
        evidence_level=EvidenceLevel.ATOMIC,
        producer="test",
        claim={
            "subject": "landmark",
            "predicate": "visible_at",
            "object": f"node:{episode_id}:test",
        },
        relation=EvidenceRelation.SUPPORTS,
        status=EvidenceStatus.PROVISIONAL,
        observation={"visibility": "observed"},
        provenance={"source": "test"},
    )


class EvidenceSelectionPolicyTest(unittest.TestCase):
    def setUp(self):
        self.policy = DecisionTimeEvidenceSelectionPolicy()

    def test_requires_all_same_episode_nonfuture_evidence_in_store_order(self):
        items = (
            evidence("prior", step=9),
            evidence("same-step", step=10),
            evidence("other-episode", episode_id="701", step=9),
            evidence("future", step=11),
        )

        required = self.policy.required_ids(
            evidence_items=items,
            episode_id="312",
            step=10,
        )

        self.assertEqual(required, ("prior", "same-step"))

    def test_oracle_reports_missing_and_unexpected_references(self):
        items = (evidence("prior", step=9), evidence("current", step=10))

        audit = self.policy.audit(
            selected_evidence_ids=("prior", "unknown"),
            evidence_items=items,
            episode_id="312",
            step=10,
        )

        self.assertFalse(audit.complete)
        self.assertFalse(audit.exact)
        self.assertEqual(audit.missing_evidence_ids, ("current",))
        self.assertEqual(audit.unexpected_evidence_ids, ("unknown",))

    def test_builder_records_exact_policy_coverage_for_every_proposal(self):
        builder = ObserveOnlyEnvelopeBuilder(
            run_id="selection-test",
            experiment_id="ISC-14.2",
        )
        builder.evidence_store.append(evidence("prior", step=9))
        builder.evidence_store.append(evidence("current", step=10))
        builder.evidence_store.append(evidence("future", step=11))

        _, envelope = builder.observe(
            decision={"action": "NAVIGATE", "direction": "left"},
            decision_kind=DecisionKind.LANGUAGE_ACTION,
            episode_id="312",
            step=10,
            belief_id="belief:312:10",
        )
        audit = builder.evidence_selection_audit_for(
            envelope.proposal.proposal_id
        )

        self.assertEqual(
            envelope.proposal.evidence_ids,
            ("prior", "current"),
        )
        self.assertTrue(audit.complete)
        self.assertTrue(audit.exact)
        self.assertEqual(audit.policy_id, self.policy.policy_id)
        self.assertEqual(audit.policy_version, "1.0.0")

    def test_all_high_level_decision_kinds_use_the_same_policy(self):
        builder = ObserveOnlyEnvelopeBuilder(
            run_id="selection-kinds",
            experiment_id="ISC-14.2",
        )
        builder.evidence_store.append(evidence("available", step=1))
        cases = (
            (
                DecisionKind.LANGUAGE_ACTION,
                {"action": "NAVIGATE", "direction": "left"},
            ),
            (
                DecisionKind.VISION_ACTION,
                {"action": "NAVIGATE", "target": "door"},
            ),
            (
                DecisionKind.RECOVERY_ACTION,
                {"action": "ACTIVATE_RECOVERY", "landmark": "sofa"},
            ),
            (
                DecisionKind.INTERACTION_ACTION,
                {
                    "action": "SKIP_INTERACTION",
                    "question_index": 1,
                },
            ),
        )

        for step, (decision_kind, decision) in enumerate(cases, start=2):
            _, envelope = builder.observe(
                decision=decision,
                decision_kind=decision_kind,
                episode_id="312",
                step=step,
                belief_id=f"belief:312:{step}",
            )
            audit = builder.evidence_selection_audit_for(
                envelope.proposal.proposal_id
            )
            self.assertEqual(
                envelope.proposal.evidence_ids,
                ("available",),
            )
            self.assertTrue(audit.exact)

    def test_builder_rejects_adapter_that_drops_required_evidence(self):
        class DroppingAdapter(LegacyDecisionAdapter):
            def to_action_proposal(self, **kwargs):
                proposal = super().to_action_proposal(**kwargs)
                return replace(proposal, evidence_ids=())

        builder = ObserveOnlyEnvelopeBuilder(
            run_id="selection-negative",
            experiment_id="ISC-14.2",
            adapter=DroppingAdapter(),
        )
        builder.evidence_store.append(evidence("required", step=1))

        with self.assertRaisesRegex(
            ValueError,
            "violates evidence-selection policy",
        ):
            builder.observe(
                decision={"action": "NAVIGATE", "direction": "left"},
                decision_kind=DecisionKind.LANGUAGE_ACTION,
                episode_id="312",
                step=2,
                belief_id="belief:312:2",
            )


if __name__ == "__main__":
    unittest.main()
