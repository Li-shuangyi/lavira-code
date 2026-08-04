import unittest

from vlnce_baselines.evidence.contracts import (
    EvidenceRelation,
    NormalizedBoundingBox,
    VisualGoalRegionObservation,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.visual_goal_region import (
    VisualGoalRegionProducer,
)


class NormalizedBoundingBoxTest(unittest.TestCase):
    def test_valid_bbox_preserves_normalized_coordinates(self):
        bbox = NormalizedBoundingBox(0, 610, 1000, 1000)

        self.assertEqual(bbox.to_tuple(), (0, 610, 1000, 1000))

    def test_invalid_bbox_fails_closed(self):
        invalid = (
            (-1, 0, 100, 100),
            (0, 0, 1001, 100),
            (100, 0, 100, 100),
            (200, 0, 100, 100),
        )

        for coordinates in invalid:
            with self.subTest(coordinates=coordinates):
                with self.assertRaises(ValueError):
                    NormalizedBoundingBox(*coordinates)


class VisualGoalRegionProducerTest(unittest.TestCase):
    def setUp(self):
        self.producer = VisualGoalRegionProducer()

    @staticmethod
    def observation(*, occupancy_claim=False):
        return VisualGoalRegionObservation(
            landmark_label="lounge chairs",
            landmark_visible=True,
            landmark_bbox=NormalizedBoundingBox(375, 548, 691, 658),
            goal_region_label="poolside standing surface",
            goal_region_visible=True,
            goal_region_bbox=NormalizedBoundingBox(0, 610, 1000, 1000),
            image_alone_proves_agent_in_goal_region=occupancy_claim,
            source_image_sha256="image-sha256",
        )

    def test_landmark_region_and_occupancy_are_separate_evidence(self):
        items = self.producer.produce(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(),
        )

        self.assertEqual(len(items), 3)
        by_predicate = {
            item.claim["predicate"]: item for item in items
        }
        self.assertEqual(
            by_predicate["visible_in_image"].claim["subject"],
            "lounge chairs",
        )
        self.assertEqual(
            by_predicate["identified_in_image"].claim["subject"],
            "poolside standing surface",
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"].relation,
            EvidenceRelation.UNKNOWN,
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"].observation["reason"],
            "visual_producer_does_not_assess_agent_occupancy",
        )

    def test_image_only_positive_occupancy_claim_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "cannot establish agent occupancy",
        ):
            self.producer.produce(
                episode_id="312",
                step=252,
                sequence_start=0,
                observation=self.observation(occupancy_claim=True),
            )

    def test_visible_entity_requires_bbox(self):
        observation = VisualGoalRegionObservation(
            landmark_label="lounge chairs",
            landmark_visible=True,
            landmark_bbox=None,
            goal_region_label="poolside standing surface",
            goal_region_visible=False,
            goal_region_bbox=None,
            image_alone_proves_agent_in_goal_region=False,
            source_image_sha256="image-sha256",
        )

        with self.assertRaisesRegex(ValueError, "visible landmark"):
            self.producer.produce(
                episode_id="312",
                step=252,
                sequence_start=0,
                observation=observation,
            )

    def test_hidden_entity_cannot_carry_bbox(self):
        observation = VisualGoalRegionObservation(
            landmark_label="lounge chairs",
            landmark_visible=False,
            landmark_bbox=NormalizedBoundingBox(375, 548, 691, 658),
            goal_region_label="poolside standing surface",
            goal_region_visible=False,
            goal_region_bbox=None,
            image_alone_proves_agent_in_goal_region=False,
            source_image_sha256="image-sha256",
        )

        with self.assertRaisesRegex(ValueError, "hidden landmark"):
            self.producer.produce(
                episode_id="312",
                step=252,
                sequence_start=0,
                observation=observation,
            )


class VisualGoalRegionBuilderTest(unittest.TestCase):
    def test_builder_appends_three_typed_items(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-visual-region",
            experiment_id="R4-VISUAL-REGION",
        )
        observation = VisualGoalRegionProducerTest.observation()

        items = builder.record_visual_goal_region(
            observation=observation,
            episode_id="312",
            step=252,
        )

        self.assertEqual(len(items), 3)
        self.assertEqual(
            builder.evidence_store.ids_for_episode("312"),
            tuple(item.evidence_id for item in items),
        )
