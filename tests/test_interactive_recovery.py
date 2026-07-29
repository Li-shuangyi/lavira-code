import unittest

from vlnce_baselines.injection.interactive_recovery import (
    LandmarkInteractionPolicy,
)


class LandmarkInteractionPolicyTest(unittest.TestCase):
    def test_query_requires_grounded_multisource_evidence(self):
        policy = LandmarkInteractionPolicy()

        assessment, gate = policy.assess("red sofa", 3, 2, 2)

        self.assertEqual(
            assessment.completed_actions, ("re_observe", "local_explore")
        )
        self.assertIn("backtrack", assessment.skipped_actions)
        self.assertEqual(gate.information_source, "user")
        self.assertTrue(gate.approved)
        self.assertEqual(len(gate.distinguishes_hypotheses), 2)

    def test_query_is_rejected_before_evidence_quorum(self):
        _, gate = LandmarkInteractionPolicy().assess(
            "red sofa", 2, 1, 1
        )

        self.assertFalse(gate.approved)


if __name__ == "__main__":
    unittest.main()
