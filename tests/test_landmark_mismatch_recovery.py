import unittest

from vlnce_baselines.injection.landmark_mismatch_recovery import (
    LandmarkMismatchRecovery,
    create_landmark_mismatch_recovery,
)


class LandmarkMismatchRecoveryTest(unittest.TestCase):
    def test_inactive_context_does_not_change_navigation_policy(self):
        recovery = LandmarkMismatchRecovery("red sofa")

        self.assertFalse(recovery.active)
        self.assertEqual(
            recovery.prompt_context(),
            "No landmark mismatch has been confirmed.",
        )

    def test_activation_builds_ground_truth_free_policy_context(self):
        recovery = LandmarkMismatchRecovery("red sofa")

        activated = recovery.activate(
            source="vision_frame",
            location_id="2",
            negative_evidence_count=3,
        )
        context = recovery.prompt_context()

        self.assertTrue(activated)
        self.assertTrue(recovery.active)
        self.assertIn("red sofa", context)
        self.assertIn("unreliable", context)
        self.assertIn("remaining verified instruction constraints", context)
        self.assertNotIn("lounge chairs", context)

    def test_activation_is_idempotent(self):
        recovery = LandmarkMismatchRecovery("red sofa")
        recovery.activate("vision_frame", "2", 3)

        activated_again = recovery.activate("language_panorama", "3", 4)

        self.assertFalse(activated_again)
        self.assertEqual(recovery.activation.source, "vision_frame")
        self.assertEqual(recovery.activation.location_id, "2")

    def test_conflict_activation_does_not_claim_landmark_absence(self):
        recovery = LandmarkMismatchRecovery("red sofa")

        recovery.activate(
            "vision_frame",
            "2",
            3,
            conflicting=True,
        )

        self.assertTrue(recovery.activation.conflicting)
        self.assertIn("evidence conflict", recovery.prompt_context())
        self.assertNotIn("Confirmed mismatch", recovery.prompt_context())

    def test_factory_requires_enabled_recovery_and_landmark(self):
        self.assertIsNone(
            create_landmark_mismatch_recovery(False, "red sofa")
        )
        self.assertIsNone(create_landmark_mismatch_recovery(True, None))
        self.assertIsInstance(
            create_landmark_mismatch_recovery(True, "red sofa"),
            LandmarkMismatchRecovery,
        )

    def test_empty_landmark_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            LandmarkMismatchRecovery("")


if __name__ == "__main__":
    unittest.main()
