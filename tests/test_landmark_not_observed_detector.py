import unittest

from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
    LandmarkVisibility,
    create_landmark_not_observed_detector,
    landmark_observation_has_treatment_authority,
    landmark_observation_is_relevant,
)


def grounded_positive():
    return {
        "landmark_label": "red sofa",
        "landmark_bbox_2d": [100, 100, 300, 300],
        "source_image_sha256": "a" * 64,
        "positive_semantically_verified": True,
    }
from vlnce_baselines.utils.prompts import (
    LA_PROMPT_BACKTRACK,
    LA_PROMPT_NO_BACKTRACK,
    VA_PROMPT,
)


class LandmarkNotObservedDetectorTest(unittest.TestCase):
    def test_replayed_decision_has_no_injected_landmark_evidence_authority(self):
        self.assertFalse(landmark_observation_has_treatment_authority(
            True, {"_decision_replay": {"index": 1}}
        ))
        self.assertTrue(landmark_observation_has_treatment_authority(
            True, {"expected_landmark_visibility": "not_observed"}
        ))

    def test_observation_prompts_forbid_inferred_visual_matches(self):
        for prompt in (
            LA_PROMPT_BACKTRACK,
            LA_PROMPT_NO_BACKTRACK,
            VA_PROMPT,
        ):
            self.assertIn("lighting", prompt)
            self.assertIn("visual", prompt)
            self.assertIn("attributes", prompt)

    def test_negative_quorum_requires_count_source_and_location_diversity(self):
        detector = LandmarkNotObservedDetector("red sofa")

        first = detector.observe(
            "not_observed", "language_panorama", "waypoint-1"
        )
        duplicate = detector.observe(
            "not_observed", "language_panorama", "waypoint-1"
        )
        second_source = detector.observe(
            "not_observed", "vision_frame", "waypoint-1"
        )
        second_location = detector.observe(
            "not_observed", "language_panorama", "waypoint-2"
        )

        self.assertEqual(duplicate.negative_evidence_count, 1)
        self.assertFalse(first.detected)
        self.assertFalse(second_source.detected)
        self.assertTrue(second_location.detected)
        self.assertTrue(second_location.newly_detected)
        self.assertEqual(
            set(second_location.negative_sources),
            {"language_panorama", "vision_frame"},
        )
        self.assertEqual(
            set(second_location.negative_locations),
            {"waypoint-1", "waypoint-2"},
        )

    def test_single_source_cannot_trigger_even_above_count_threshold(self):
        detector = LandmarkNotObservedDetector("red sofa")

        detector.observe("not_observed", "vision_frame", "waypoint-1")
        detector.observe("not_observed", "vision_frame", "waypoint-2")
        result = detector.observe(
            "not_observed", "vision_frame", "waypoint-3"
        )

        self.assertEqual(result.negative_evidence_count, 3)
        self.assertFalse(result.detected)

    def test_single_false_positive_does_not_clear_detection(self):
        detector = LandmarkNotObservedDetector("red sofa")
        detector.observe("not_observed", "language_panorama", "waypoint-1")
        detector.observe("not_observed", "vision_frame", "waypoint-1")
        detector.observe("not_observed", "language_panorama", "waypoint-2")

        result = detector.observe(
            "observed",
            "vision_frame",
            "waypoint-3",
            positive_grounded=True,
            positive_grounding=grounded_positive(),
        )

        self.assertTrue(result.detected)
        self.assertFalse(result.newly_cleared)
        self.assertEqual(result.positive_evidence_count, 1)

    def test_ungrounded_positive_does_not_count_as_confirmation(self):
        detector = LandmarkNotObservedDetector("red sofa")

        result = detector.observe(
            "observed",
            "language_panorama",
            "waypoint-1",
        )

        self.assertEqual(result.positive_evidence_count, 0)
        self.assertFalse(result.positive_grounded)

    def test_declared_grounding_without_valid_bbox_provenance_has_no_authority(self):
        detector = LandmarkNotObservedDetector("red sofa")

        result = detector.observe(
            "observed",
            "vision_frame",
            "waypoint-1",
            positive_grounded=True,
            positive_grounding={"landmark_label": "red sofa"},
        )

        self.assertEqual(result.positive_evidence_count, 0)
        self.assertFalse(result.positive_grounded)

    def test_conflicting_quorums_preserve_both_evidence_sets(self):
        detector = LandmarkNotObservedDetector("red sofa")
        detector.observe("not_observed", "language_panorama", "waypoint-1")
        detector.observe("not_observed", "vision_frame", "waypoint-1")
        detector.observe("not_observed", "language_panorama", "waypoint-2")

        detector.observe(
            "observed",
            "vision_frame",
            "waypoint-3",
            positive_grounded=True,
            positive_grounding=grounded_positive(),
        )
        detector.observe(
            "observed",
            "vision_frame",
            "waypoint-4",
            positive_grounded=True,
            positive_grounding=grounded_positive(),
        )
        result = detector.observe(
            "observed",
            "vision_frame",
            "waypoint-5",
            positive_grounded=True,
            positive_grounding=grounded_positive(),
        )

        self.assertFalse(result.detected)
        self.assertTrue(result.newly_cleared)
        self.assertTrue(result.episode_detected)
        self.assertTrue(result.conflicting)
        self.assertTrue(result.newly_conflicting)
        self.assertEqual(result.negative_evidence_count, 3)
        self.assertEqual(result.positive_evidence_count, 3)

        repeated = detector.observe(
            "observed",
            "vision_frame",
            "waypoint-6",
            positive_grounded=True,
            positive_grounding=grounded_positive(),
        )
        self.assertTrue(repeated.conflicting)
        self.assertFalse(repeated.newly_conflicting)

    def test_partial_negative_evidence_exposes_verification_gap(self):
        detector = LandmarkNotObservedDetector("red sofa")

        result = detector.observe(
            "not_observed",
            "vision_frame",
            "waypoint-1",
        )

        self.assertTrue(result.verification_needed)
        self.assertEqual(result.missing_negative_observations, 2)
        self.assertEqual(result.missing_negative_sources, 1)
        self.assertEqual(result.missing_negative_locations, 1)

    def test_unknown_does_not_change_evidence(self):
        detector = LandmarkNotObservedDetector("red sofa")
        detector.observe("not_observed", "language_panorama", "waypoint-1")

        result = detector.observe("malformed", "vision_frame", "waypoint-1")

        self.assertEqual(result.visibility, LandmarkVisibility.UNKNOWN)
        self.assertEqual(result.negative_evidence_count, 1)
        self.assertEqual(result.positive_evidence_count, 0)

    def test_factory_requires_enabled_detector_and_landmark(self):
        self.assertIsNone(
            create_landmark_not_observed_detector(False, "red sofa", 3)
        )
        self.assertIsNone(
            create_landmark_not_observed_detector(True, None, 3)
        )
        self.assertIsInstance(
            create_landmark_not_observed_detector(True, "red sofa", 3),
            LandmarkNotObservedDetector,
        )

    def test_invalid_configuration_fails_loudly(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            LandmarkNotObservedDetector("", threshold=3)
        with self.assertRaisesRegex(ValueError, "threshold must be at least 1"):
            LandmarkNotObservedDetector("red sofa", threshold=0)
        with self.assertRaisesRegex(
            ValueError, "required_sources must be at least 1"
        ):
            LandmarkNotObservedDetector("red sofa", required_sources=0)

    def test_landmark_evidence_opens_after_route_progress(self):
        todos = [
            {"content": "Exit the sauna", "status": "pending"},
            {"content": "Enter the pool room", "status": "pending"},
            {"content": "Stand near the red sofa", "status": "pending"},
        ]

        self.assertFalse(landmark_observation_is_relevant(todos, "red sofa"))

        todos[0]["status"] = "completed"

        self.assertTrue(landmark_observation_is_relevant(todos, "red sofa"))
        self.assertFalse(
            landmark_observation_is_relevant(
                todos,
                "red sofa",
                require_immediate_predecessor=True,
            )
        )

    def test_landmark_evidence_ignores_stale_earlier_route_step(self):
        todos = [
            {"content": "Turn at the hutch", "status": "pending"},
            {"content": "Enter the bedroom", "status": "completed"},
            {"content": "Enter the bathroom", "status": "completed"},
            {"content": "Stand near the red sofa", "status": "pending"},
        ]

        self.assertTrue(landmark_observation_is_relevant(todos, "red sofa"))

    def test_completed_landmark_todo_is_not_relevant(self):
        todos = [
            {"content": "Enter the bathroom", "status": "completed"},
            {"content": "Stand near the red sofa", "status": "completed"},
        ]

        self.assertFalse(landmark_observation_is_relevant(todos, "red sofa"))

    def test_ambiguous_or_missing_landmark_todo_is_not_relevant(self):
        ambiguous = [
            {"content": "Find red sofa", "status": "pending"},
            {"content": "Stand near red sofa", "status": "pending"},
        ]

        self.assertFalse(landmark_observation_is_relevant(None, "red sofa"))
        self.assertFalse(
            landmark_observation_is_relevant(ambiguous, "red sofa")
        )


if __name__ == "__main__":
    unittest.main()
