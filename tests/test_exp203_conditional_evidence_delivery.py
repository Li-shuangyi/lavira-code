import unittest

from eval_scripts.aggregate_exp203 import conditional_evidence_delivery


def mechanism_audit(**overrides):
    audit = {
        "atomic_observations": 0,
        "belief_snapshots": 0,
        "ready_snapshots": 0,
        "questions": 0,
        "lifecycle": {"activation": False},
    }
    audit.update(overrides)
    return audit


def no_frontier_check(**overrides):
    check = {
        "enabled": True,
        "visual_search_active": False,
        "coverage_disposition": "inactive",
    }
    check.update(overrides)
    return check


class Exp203ConditionalEvidenceDeliveryTest(unittest.TestCase):
    def test_complete_evidence_and_belief_delivery_passes(self):
        result = conditional_evidence_delivery(
            mechanism_audit(atomic_observations=8, belief_snapshots=1), []
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["branch"], "evidence_delivered")

    def test_audited_no_frontier_zero_ask_branch_passes(self):
        result = conditional_evidence_delivery(
            mechanism_audit(), [no_frontier_check(), no_frontier_check()]
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["branch"], "canonical_frontier_not_reached")

    def test_missing_frontier_audit_fails_closed(self):
        self.assertFalse(
            conditional_evidence_delivery(mechanism_audit(), [])["valid"]
        )

    def test_active_frontier_without_atomic_evidence_fails(self):
        self.assertFalse(
            conditional_evidence_delivery(
                mechanism_audit(),
                [no_frontier_check(visual_search_active=True)],
            )["valid"]
        )

    def test_partial_atomic_or_belief_delivery_fails(self):
        for audit in (
            mechanism_audit(atomic_observations=1),
            mechanism_audit(belief_snapshots=1),
        ):
            with self.subTest(audit=audit):
                self.assertFalse(
                    conditional_evidence_delivery(
                        audit, [no_frontier_check()]
                    )["valid"]
                )

    def test_no_frontier_branch_rejects_question_or_activation(self):
        for audit in (
            mechanism_audit(questions=1),
            mechanism_audit(lifecycle={"activation": True}),
        ):
            with self.subTest(audit=audit):
                self.assertFalse(
                    conditional_evidence_delivery(
                        audit, [no_frontier_check()]
                    )["valid"]
                )


if __name__ == "__main__":
    unittest.main()
