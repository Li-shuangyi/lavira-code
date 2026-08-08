import unittest
from types import SimpleNamespace

from vlnce_baselines.control import (
    CanonicalTaskState,
    CanonicalTaskStateStore,
    NavigationDirectiveKind,
    NavigationPhase,
    NavigationRuntimeState,
)
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.workflows import RecoveryExecutionWorkflow


class CanonicalTaskStateTest(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalTaskStateStore()
        self.store.start_episode("7", "Go to the treadmill")
        self.store.install_todos([
            {"content": "Find treadmill", "status": "pending", "result": ""},
            {"content": "Wait by treadmill", "status": "pending", "result": ""},
        ])

    def test_preview_has_no_side_effect_and_commit_is_versioned(self):
        before = self.store.state
        todos, rejected, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=True,
        )
        self.assertEqual(self.store.state, before)
        self.assertEqual(rejected, [])
        self.store.commit_todos(
            todos,
            expected_state_version=version,
            authorized=True,
            proposal_id="proposal:7:1",
            expected_outcome={"status": "navigation_direction_selected"},
        )
        self.assertEqual(self.store.state.todos[0]["status"], "pending")
        self.assertEqual(
            self.store.planning_todo_list()[0]["status"], "completed"
        )
        self.assertEqual(self.store.state.todo_progress_status, "proposed")
        with self.assertRaisesRegex(RuntimeError, "stale decision"):
            self.store.commit_todos(
                todos,
                expected_state_version=version,
                authorized=True,
                proposal_id="proposal:7:1",
                expected_outcome={"status": "navigation_direction_selected"},
            )

    def test_todo_completion_is_grounded_only_by_execution_outcome(self):
        todos, _, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=True,
        )
        self.store.commit_todos(
            todos,
            expected_state_version=version,
            authorized=True,
            proposal_id="proposal:7:grounding",
            expected_outcome={"status": "landmark_observed"},
            evidence_ids=("evidence:visual:7",),
        )
        command = self.store.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.store.authorize_command(command, authorized=True)
        after_move = self.store.record_command_outcome(
            command,
            status="matched",
            observations={"translated": True, "done": False},
        )
        self.assertEqual(after_move.todo_progress_status, "proposed")
        grounded = self.store.ground_todo_proposal(
            proposal_id="proposal:7:grounding",
            semantic_evidence_ids=("evidence:visual:7",),
            outcome_status="landmark_observed",
        )
        self.assertEqual(grounded.todo_progress_status, "grounded")
        self.assertEqual(grounded.todos[0]["status"], "completed")

    def test_blocked_action_does_not_ground_todo_completion(self):
        todos, _, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=True,
        )
        self.store.commit_todos(
            todos,
            expected_state_version=version,
            authorized=True,
            proposal_id="proposal:7:blocked",
            expected_outcome={"status": "navigation_direction_selected"},
        )
        command = self.store.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.store.authorize_command(command, authorized=True)
        blocked = self.store.record_command_outcome(
            command,
            status="matched",
            observations={"translated": False, "blocked": True},
        )
        self.assertEqual(blocked.todo_progress_status, "proposed")

    def test_rejected_commit_has_no_side_effect(self):
        before = self.store.state
        todos, _, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=False,
        )
        with self.assertRaises(PermissionError):
            self.store.commit_todos(
                todos,
                expected_state_version=version,
                authorized=False,
                proposal_id="proposal:7:1",
                expected_outcome={"status": "navigation_direction_selected"},
            )
        self.assertEqual(self.store.state, before)

    def test_replacement_is_atomic_and_invalidates_route_state(self):
        before = self.store.state
        replaced = self.store.replace_objective("treadmill", "second sink")
        self.assertNotEqual(replaced.objective_id, before.objective_id)
        self.assertEqual(replaced.route_version, before.route_version + 1)
        self.assertIn("second sink", replaced.instruction)
        self.assertTrue(all("treadmill" not in item["content"] for item in replaced.todos))
        self.assertEqual(replaced.recovery_status, "replacement_confirmed")

    def test_failed_replacement_rolls_back(self):
        before = self.store.state
        with self.assertRaises(ValueError):
            self.store.replace_objective("missing", "second sink")
        self.assertEqual(self.store.state, before)

    def test_runtime_commit_boundary_applies_transition_once(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer.agent = SimpleNamespace(todo_list=self.store.state.todo_list())
        trainer._trace = lambda *args, **kwargs: None
        todos, _, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=True,
        )
        decision = {
            "action": "NAVIGATE",
            "_task_state_transition": {
                "expected_state_version": version,
                "todos": todos,
                "proposal_id": "proposal:7:runtime",
                "expected_outcome": {
                    "status": "navigation_direction_selected"
                },
                "evidence_ids": (),
            },
        }
        trainer._commit_decision_task_state(decision)
        self.assertNotIn("_task_state_transition", decision)
        self.assertEqual(trainer.agent.todo_list[0]["status"], "pending")
        self.assertEqual(self.store.state.todos[0]["status"], "pending")
        self.assertEqual(
            self.store.planning_todo_list()[0]["status"], "completed"
        )

    def test_terminal_state_has_one_owner_and_replacement_clears_it(self):
        updated = self.store.update_terminal_state(
            verification_request={"proposal_id": "stop:1"},
            goal_region_label="second sink standing region",
            blocked_target_cells={(3, 4)},
        )
        self.assertEqual(updated.terminal_state.goal_region_label,
                         "second sink standing region")
        self.assertEqual(updated.terminal_state.blocked_target_cells, ((3, 4),))

        replaced = self.store.replace_objective("treadmill", "second sink")
        self.assertIsNone(replaced.terminal_state.verification_request)
        self.assertIsNone(replaced.terminal_state.goal_region_label)
        self.assertEqual(replaced.terminal_state.blocked_target_cells, ())

    def test_navigation_target_is_route_bound(self):
        route_version = self.store.state.route_version
        targeted = self.store.set_navigation_target(
            (4, 3), expected_route_version=route_version
        )
        self.assertEqual(targeted.navigation_target, (4, 3))

        replaced = self.store.replace_objective("treadmill", "second sink")
        self.assertIsNone(replaced.navigation_target)
        with self.assertRaisesRegex(RuntimeError, "stale route"):
            self.store.set_navigation_target(
                (4, 3), expected_route_version=route_version
            )

    def test_grounding_is_bound_to_current_objective_and_route(self):
        replaced = self.store.replace_objective("treadmill", "second sink")
        grounded = self.store.ground_executable_objective(
            expected_objective_id=replaced.objective_id,
            expected_route_version=replaced.route_version,
            target_entity_id="entity:sink",
            target_instance_id="instance:visual-evidence-1",
            goal_region_label="floor beside second sink",
            target_footprint=((3, 4), (3, 5)),
            grounding_evidence_ids=("visual-evidence-1", "geometry-evidence-1"),
        )
        objective = grounded.executable_objective
        self.assertEqual(objective.target_label, "second sink")
        self.assertEqual(objective.target_instance_id,
                         "instance:visual-evidence-1")
        self.assertEqual(objective.target_footprint, ((3, 4), (3, 5)))
        self.assertEqual(grounded.grounding_status, "grounded")

        before = self.store.state
        with self.assertRaisesRegex(RuntimeError, "stale objective"):
            self.store.ground_executable_objective(
                expected_objective_id="objective:7:0",
                expected_route_version=replaced.route_version,
                target_entity_id="entity:sink",
                target_instance_id="instance:stale",
                goal_region_label="floor",
                target_footprint=((1, 1),),
                grounding_evidence_ids=("stale",),
            )
        self.assertEqual(self.store.state, before)

    def test_canonical_state_owns_execution_control_plane(self):
        required_fields = {
            "instruction",
            "todos",
            "executable_objective",
            "navigation_target",
            "recovery_phase",
            "terminal_state",
            "pending_command",
            "last_outcome",
            "progress_status",
        }
        self.assertTrue(
            required_fields.issubset(CanonicalTaskState.__dataclass_fields__)
        )

    def test_navigation_phase_target_and_blocked_ledger_commit_atomically(self):
        runtime = NavigationRuntimeState(
            phase=NavigationPhase.TERMINAL_NAVIGATING,
            route_version=self.store.state.route_version,
            target_set_step=12,
        )
        before_version = self.store.state.state_version
        state = self.store.commit_navigation_transition(
            runtime,
            target=(8, 9),
            blocked_target=(6, 7),
            blocked_reason="collision_replan",
        )
        self.assertEqual(state.state_version, before_version + 1)
        self.assertEqual(state.navigation_runtime, runtime)
        self.assertEqual(state.navigation_target, (8, 9))
        self.assertEqual(
            state.blocked_navigation_targets[-1].target_xy, (6, 7)
        )

    def test_workflow_aborts_when_geometry_reselects_blocked_target(self):
        workflow = RecoveryExecutionWorkflow(self.store)
        workflow.set_runtime_navigation_target(
            (4, 5), step=10, terminal=True
        )
        directive = workflow.replan_terminal_navigation(
            blocked_target_xy=(4, 5),
            replacement_target_xy=(4, 5),
            step=40,
            reason="collision_replan",
        )
        self.assertEqual(
            directive.kind, NavigationDirectiveKind.ABORT_TERMINAL
        )
        self.assertIsNone(self.store.state.navigation_target)
        self.assertEqual(
            self.store.state.navigation_runtime.phase, NavigationPhase.PANORAMA
        )
        self.assertEqual(
            self.store.state.blocked_navigation_targets[-1].target_xy, (4, 5)
        )


if __name__ == "__main__":
    unittest.main()
