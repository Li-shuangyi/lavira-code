import unittest

from vlnce_baselines.injection.interactive_recovery import (
    LandmarkInteractionPolicy,
)


class LandmarkInteractionPolicyTest(unittest.TestCase):
    def test_conflict_assessment_does_not_claim_landmark_absence(self):
        assessment, gate = LandmarkInteractionPolicy().assess(
            "red sofa", 3, 2, 2, conflicting=True
        )

        self.assertTrue(gate.approved)
        self.assertIn("supports and contradicts", assessment.unresolved_evidence_gap)
        self.assertNotIn("remains absent", assessment.unresolved_evidence_gap)

    def test_first_negative_observation_immediately_requests_clarification(self):
        assessment, gate = LandmarkInteractionPolicy().assess(
            landmark="red sofa",
            negative_evidence_count=1,
            source_count=1,
            location_count=1,
        )

        self.assertEqual(assessment.completed_actions, ())
        self.assertTrue(gate.approved)

    def test_query_records_that_autonomous_recovery_was_skipped(self):
        policy = LandmarkInteractionPolicy()

        assessment, gate = policy.assess("red sofa", 3, 2, 2)

        self.assertEqual(
            assessment.completed_actions, ()
        )
        self.assertIn("re_observe", assessment.skipped_actions)
        self.assertIn("local_explore", assessment.skipped_actions)
        self.assertIn("backtrack", assessment.skipped_actions)
        self.assertEqual(gate.information_source, "user")
        self.assertTrue(gate.approved)
        self.assertEqual(len(gate.distinguishes_hypotheses), 2)

    def test_query_is_rejected_without_negative_evidence(self):
        _, gate = LandmarkInteractionPolicy().assess(
            "red sofa", 0, 0, 0
        )

        self.assertFalse(gate.approved)


if __name__ == "__main__":
    unittest.main()
