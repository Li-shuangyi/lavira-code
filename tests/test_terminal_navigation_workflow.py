import unittest

from vlnce_baselines.control.contracts import (
    NavigationDirectiveKind,
    NavigationPhase,
    TerminalOccupancyRelation,
    TerminalOccupancyStatus,
)
from vlnce_baselines.workflows.terminal_navigation_workflow import (
    TerminalNavigationWorkflow,
)


class TerminalNavigationWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.workflow = TerminalNavigationWorkflow()
        self.state = self.workflow.start(3)

    def test_route_change_atomically_resets_navigation_state(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        directive = self.workflow.reset_route(active, 4)
        self.assertEqual(directive.kind, NavigationDirectiveKind.RESET_ROUTE)
        self.assertEqual(directive.state.route_version, 4)
        self.assertEqual(directive.state.phase, NavigationPhase.PANORAMA)
        self.assertIsNone(directive.state.target_set_step)

    def test_terminal_arrival_accepts_body_overlap_not_approachable(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        overlap = TerminalOccupancyStatus(
            TerminalOccupancyRelation.BODY_OVERLAP,
            "agent_body_overlaps_persistent_footprint",
        )
        approachable = TerminalOccupancyStatus(
            TerminalOccupancyRelation.APPROACHABLE,
            "agent_cell_outside_persistent_footprint",
        )
        self.assertEqual(
            self.workflow.arrival(
                active, target_reached=False, occupancy=overlap
            ).kind,
            NavigationDirectiveKind.REOBSERVE,
        )
        self.assertEqual(
            self.workflow.arrival(
                active, target_reached=False, occupancy=approachable
            ).kind,
            NavigationDirectiveKind.KEEP_NAVIGATING,
        )

    def test_cycle_and_collision_share_one_replan_boundary(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        for cell in ((1, 1), (1, 2), (1, 1), (1, 2)):
            active = self.workflow.record_translation(active, cell)
        self.assertEqual(
            self.workflow.replan_reason(
                active,
                consecutive_low_displacement=0,
                collision_threshold=3,
            ),
            "terminal_two_cell_cycle",
        )
        self.assertEqual(
            self.workflow.replan_reason(
                self.workflow.set_target(
                    self.state, (8, 9), step=10, terminal=True
                ).state,
                consecutive_low_displacement=3,
                collision_threshold=3,
            ),
            "collision_replan",
        )

    def test_timeout_and_replan_preserve_terminal_phase(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        self.assertTrue(
            self.workflow.should_timeout(active, step=40, max_steps=30)
        )
        directive = self.workflow.replan(
            active,
            blocked_target_xy=(8, 9),
            replacement_target_xy=(10, 11),
            step=40,
            reason="timeout_replan",
        )
        self.assertEqual(
            directive.kind, NavigationDirectiveKind.REPLAN_TARGET
        )
        self.assertEqual(
            directive.state.phase, NavigationPhase.TERMINAL_NAVIGATING
        )
        self.assertEqual(directive.target_xy, (10, 11))

    def test_near_boundary_requires_more_navigation_evidence(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        near = TerminalOccupancyStatus(
            TerminalOccupancyRelation.NEAR_BOUNDARY,
            "projection_boundary_uncertain",
        )
        directive = self.workflow.arrival(
            active, target_reached=False, occupancy=near
        )
        self.assertEqual(
            directive.kind, NavigationDirectiveKind.KEEP_NAVIGATING
        )
        self.assertEqual(
            directive.state.phase, NavigationPhase.TERMINAL_NAVIGATING
        )

    def test_clear_target_returns_to_reobservation(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=False
        ).state
        directive = self.workflow.clear_target(
            active, reason="planner_stop"
        )
        self.assertEqual(directive.kind, NavigationDirectiveKind.CLEAR_TARGET)
        self.assertEqual(directive.state.phase, NavigationPhase.PANORAMA)

    def test_stop_authority_is_an_explicit_phase_transition(self):
        directive = self.workflow.queue_stop(self.state)
        self.assertEqual(directive.kind, NavigationDirectiveKind.QUEUE_STOP)
        self.assertEqual(directive.state.phase, NavigationPhase.STOP_PENDING)

    def test_replan_cannot_reselect_the_cell_it_atomically_blocks(self):
        active = self.workflow.set_target(
            self.state, (8, 9), step=10, terminal=True
        ).state
        directive = self.workflow.replan(
            active,
            blocked_target_xy=(8, 9),
            replacement_target_xy=(8, 9),
            step=40,
            reason="collision_replan",
        )
        self.assertEqual(
            directive.kind, NavigationDirectiveKind.ABORT_TERMINAL
        )
        self.assertIsNone(directive.target_xy)
        self.assertEqual(directive.state.phase, NavigationPhase.PANORAMA)


if __name__ == "__main__":
    unittest.main()
