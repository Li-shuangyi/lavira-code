import unittest

from vlnce_baselines.injection.landmark_not_observed_detector import (
    LandmarkNotObservedDetector,
)
from vlnce_baselines.workflows.landmark_mismatch_verification_workflow import (
    LandmarkMismatchVerificationWorkflow,
)


class LandmarkMismatchVerificationWorkflowTest(unittest.TestCase):
    def test_partial_negative_quorum_requests_distinct_evidence(self):
        detector = LandmarkNotObservedDetector("red sofa")
        detector.observe("not_observed", "vision_frame", "waypoint-1")
        workflow = LandmarkMismatchVerificationWorkflow(detector)

        directive = workflow.pending_directive()

        self.assertEqual(
            directive.reason_code,
            "landmark_negative_quorum_incomplete",
        )
        self.assertIn("different viewpoint", directive.prompt_context)
        self.assertIn("independent source", directive.prompt_context)

    def test_conflicting_quorums_request_disambiguation(self):
        detector = LandmarkNotObservedDetector("red sofa")
        detector.observe("not_observed", "language_panorama", "waypoint-1")
        detector.observe("not_observed", "vision_frame", "waypoint-1")
        detector.observe("not_observed", "language_panorama", "waypoint-2")
        for location in ("waypoint-3", "waypoint-4", "waypoint-5"):
            detector.observe(
                "observed",
                "vision_frame",
                location,
                positive_grounded=True,
                positive_grounding={
                    "landmark_label": "red sofa",
                    "landmark_bbox_2d": [100, 100, 300, 300],
                    "source_image_sha256": "a" * 64,
                    "positive_semantically_verified": True,
                },
            )
        workflow = LandmarkMismatchVerificationWorkflow(detector)

        directive = workflow.pending_directive()

        self.assertEqual(
            directive.reason_code,
            "landmark_evidence_conflicting",
        )
        self.assertTrue(directive.immediate_ask)
        self.assertEqual(
            directive.conflict_id,
            "landmark-conflict:red sofa",
        )
        self.assertIn("conflict", directive.prompt_context.lower())

    def test_no_negative_evidence_has_no_pending_directive(self):
        detector = LandmarkNotObservedDetector("red sofa")
        workflow = LandmarkMismatchVerificationWorkflow(detector)

        self.assertIsNone(workflow.pending_directive())


if __name__ == "__main__":
    unittest.main()
