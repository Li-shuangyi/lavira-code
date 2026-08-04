import unittest

from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DepthSample,
    EvidenceRelation,
    GoalRegionGeometryObservation,
    MapCell,
)
from vlnce_baselines.evidence.goal_region_geometry import (
    GoalRegionGeometryBinder,
)
from vlnce_baselines.evidence.goal_region_projection import (
    GoalRegionProjector,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)


class GoalRegionGeometryBinderTest(unittest.TestCase):
    def setUp(self):
        self.binder = GoalRegionGeometryBinder()

    @staticmethod
    def observation(
        *,
        observation_id="terminal-view-1",
        samples=None,
        current_pose=(12.0, 10.0, 0.0),
        traversable_cells=None,
    ):
        if samples is None:
            samples = (
                DepthSample(pixel_x=0, pixel_y=0, depth_m=2.0),
                DepthSample(pixel_x=1, pixel_y=0, depth_m=3.0),
                DepthSample(pixel_x=2, pixel_y=0, depth_m=2.0),
            )
        if traversable_cells is None:
            traversable_cells = (MapCell(row=10, column=12),)
        return GoalRegionGeometryObservation(
            observation_id=observation_id,
            goal_region_label="poolside standing surface",
            source_visual_evidence_id="evidence:312:252:visual:1",
            source_image_sha256="image-sha256",
            depth_samples=samples,
            camera_intrinsics=CameraIntrinsics(
                fx=1.0,
                fy=1.0,
                cx=1.0,
                cy=0.0,
            ),
            camera_pose=(10.0, 10.0, 0.0),
            current_agent_pose=current_pose,
            map_resolution_cm=100,
            map_shape=(30, 30),
            traversable_cells=traversable_cells,
        )

    def test_three_noncollinear_samples_bind_occupancy_and_reachability(self):
        items = self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(),
        )

        by_predicate = {item.claim["predicate"]: item for item in items}
        self.assertEqual(
            by_predicate["goal_region_reachable"].relation,
            EvidenceRelation.SUPPORTS,
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"].relation,
            EvidenceRelation.SUPPORTS,
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"].claim["subject"],
            "agent",
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"].claim["object"],
            "poolside standing surface",
        )
        self.assertGreaterEqual(
            len(
                by_predicate["agent_in_goal_region"]
                .observation["persistent_footprint_cells"]
            ),
            3,
        )
        self.assertEqual(
            by_predicate["agent_in_goal_region"]
            .observation["source_visual_evidence_ids"],
            ("evidence:312:252:visual:1",),
        )

    def test_projection_quantization_matches_runtime_truncation(self):
        observation = self.observation(
            samples=(DepthSample(1, 0, 0.55),),
        )
        observation = GoalRegionGeometryObservation(
            **{
                **observation.__dict__,
                "camera_pose": (10.6, 10.6, 0.0),
            }
        )

        self.assertEqual(
            GoalRegionProjector.project_sample(
                observation.depth_samples[0],
                observation,
            ),
            MapCell(row=10, column=11),
        )

    def test_fewer_than_three_projected_cells_remains_unknown(self):
        items = self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(
                samples=(
                    DepthSample(0, 0, 2.0),
                    DepthSample(1, 0, 2.0),
                ),
            ),
        )

        self.assertTrue(
            all(item.relation == EvidenceRelation.UNKNOWN for item in items)
        )
        self.assertEqual(
            items[0].observation["reason"],
            "insufficient_noncollinear_projection",
        )

    def test_builder_appends_two_geometry_items(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-geometry",
            experiment_id="R4-GEOMETRY",
        )

        items = builder.record_goal_region_geometry(
            observation=self.observation(),
            episode_id="312",
            step=252,
        )

        self.assertEqual(len(items), 2)
        self.assertEqual(
            builder.evidence_store.ids_for_episode("312"),
            tuple(item.evidence_id for item in items),
        )

    def test_builder_episode_reset_clears_retained_geometry(self):
        builder = EvidenceEnvelopeBuilder(
            run_id="r4-geometry-reset",
            experiment_id="R4-GEOMETRY-RESET",
        )
        builder.record_goal_region_geometry(
            observation=self.observation(),
            episode_id="312",
            step=252,
        )
        builder.reset_terminal_geometry_episode("312")

        items = builder.record_goal_region_geometry(
            observation=self.observation(
                observation_id="terminal-view-after-reset",
                samples=(),
            ),
            episode_id="312",
            step=253,
        )

        self.assertTrue(
            all(item.relation == EvidenceRelation.UNKNOWN for item in items)
        )
    def test_collinear_projection_remains_unknown(self):
        items = self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(
                samples=(
                    DepthSample(0, 0, 2.0),
                    DepthSample(1, 0, 2.0),
                    DepthSample(2, 0, 2.0),
                ),
            ),
        )

        self.assertTrue(
            all(item.relation == EvidenceRelation.UNKNOWN for item in items)
        )

    def test_persistent_footprint_supports_later_pose_without_dilation(self):
        self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(),
        )
        inside = self.binder.bind(
            episode_id="312",
            step=253,
            sequence_start=2,
            observation=self.observation(
                observation_id="terminal-view-2",
                samples=(),
                current_pose=(12.0, 10.0, 0.0),
            ),
        )
        outside = self.binder.bind(
            episode_id="312",
            step=254,
            sequence_start=4,
            observation=self.observation(
                observation_id="terminal-view-3",
                samples=(),
                current_pose=(12.0, 13.0, 0.0),
            ),
        )

        self.assertEqual(
            inside[1].relation,
            EvidenceRelation.SUPPORTS,
        )
        self.assertEqual(
            outside[1].relation,
            EvidenceRelation.UNKNOWN,
        )
        self.assertEqual(
            outside[1].observation["reason"],
            "agent_cell_outside_persistent_footprint",
        )

    def test_read_only_occupancy_status_tracks_retained_footprint(self):
        self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(),
        )

        inside = self.binder.occupancy_status(
            episode_id="312",
            goal_region_label="poolside standing surface",
            current_agent_pose=(12.0, 10.0, 0.0),
            map_resolution_cm=100,
            map_shape=(30, 30),
            traversable_cells=(MapCell(row=10, column=12),),
        )
        outside = self.binder.occupancy_status(
            episode_id="312",
            goal_region_label="poolside standing surface",
            current_agent_pose=(12.0, 13.0, 0.0),
            map_resolution_cm=100,
            map_shape=(30, 30),
            traversable_cells=(MapCell(row=10, column=12),),
        )

        self.assertEqual(inside["relation"], "supports")
        self.assertEqual(
            inside["reason"],
            "agent_cell_inside_persistent_footprint",
        )
        self.assertEqual(outside["relation"], "unknown")
        self.assertEqual(
            outside["reason"],
            "agent_cell_outside_persistent_footprint",
        )
        self.assertEqual(
            outside["nearest_traversable_footprint_cell"],
            (10, 12),
        )
        self.assertEqual(
            outside["nearest_traversable_footprint_distance_m"],
            3.0,
        )
        self.assertEqual(
            outside["persistent_footprint_bounds"],
            (8, 12, 12, 13),
        )
        self.assertEqual(outside["traversable_bounds"], (10, 10, 12, 12))
        self.assertEqual(outside["traversable_cell_count"], 1)
        self.assertEqual(
            outside["traversable_cells_in_footprint_bounds"],
            1,
        )

        unavailable = self.binder.occupancy_status(
            episode_id="312",
            goal_region_label="poolside standing surface",
            current_agent_pose=(12.0, 13.0, 0.0),
            map_resolution_cm=100,
            map_shape=(30, 30),
        )
        self.assertIsNone(
            unavailable["nearest_traversable_footprint_cell"]
        )

    def test_pose_quantization_matches_runtime_truncation(self):
        status = self.binder.occupancy_status(
            episode_id="312",
            goal_region_label="poolside standing surface",
            current_agent_pose=(13.341507, 5.176441, 0.0),
            map_resolution_cm=5,
            map_shape=(480, 480),
        )

        self.assertEqual(status["agent_cell"], (103, 266))

    def test_reachability_requires_footprint_traversable_intersection(self):
        items = self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(traversable_cells=()),
        )

        self.assertEqual(items[0].relation, EvidenceRelation.CONFLICTS)
        self.assertEqual(
            items[0].observation["reason"],
            "persistent_footprint_has_no_traversable_cell",
        )

    def test_invalid_depth_sample_fails_closed(self):
        with self.assertRaises(ValueError):
            DepthSample(pixel_x=0, pixel_y=0, depth_m=0.0)

    def test_episode_reset_removes_persistent_footprint(self):
        self.binder.bind(
            episode_id="312",
            step=252,
            sequence_start=0,
            observation=self.observation(),
        )
        self.binder.reset_episode("312")
        items = self.binder.bind(
            episode_id="312",
            step=253,
            sequence_start=0,
            observation=self.observation(samples=()),
        )

        self.assertTrue(
            all(item.relation == EvidenceRelation.UNKNOWN for item in items)
        )


if __name__ == "__main__":
    unittest.main()
