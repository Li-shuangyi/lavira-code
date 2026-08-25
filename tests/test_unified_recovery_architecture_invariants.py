import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from vlnce_baselines.control import CanonicalTaskStateStore, RecoveryPhase
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.workflows import (
    ActionTransactionWorkflow,
    RecoveryExecutionWorkflow,
)


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PATH = ROOT / "vlnce_baselines" / "lavira_main.py"
PROJECTOR_PATH = (
    ROOT / "vlnce_baselines" / "evidence" / "goal_region_projection.py"
)
GEOMETRY_PATH = (
    ROOT / "vlnce_baselines" / "evidence" / "goal_region_geometry.py"
)


class UnifiedRecoveryArchitectureInvariantTest(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalTaskStateStore()
        self.store.start_episode("audit", "Go to the treadmill")
        self.store.install_todos([
            {"content": "Find treadmill", "status": "pending", "result": ""},
            {"content": "Wait by treadmill", "status": "pending", "result": ""},
        ])

    def _propose_first_todo_complete(self, proposal_id="proposal:audit:1"):
        todos, _, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "completed", "result": "seen"}],
            enforce_order=True,
        )
        return self.store.commit_todos(
            todos,
            expected_state_version=version,
            authorized=True,
            proposal_id=proposal_id,
            expected_outcome={"status": "landmark_observed"},
            evidence_ids=("evidence:visual:1",),
        )

    def test_snapshot_is_deeply_immutable(self):
        snapshot = self.store.state
        with self.assertRaises(TypeError):
            snapshot.todos[0]["status"] = "completed"
        self.assertEqual(self.store.state.state_version, snapshot.state_version)
        self.assertEqual(self.store.state.todos[0]["status"], "pending")

        terminal = self.store.update_terminal_state(
            verification_request={"proposal_id": "stop:mutable"},
            stop_bbox={"target": "standing region"},
        )
        with self.assertRaises(TypeError):
            terminal.terminal_state.verification_request["proposal_id"] = "other"
        with self.assertRaises(TypeError):
            terminal.terminal_state.stop_bbox["target"] = "other"

    def test_trace_serializes_canonical_frozen_mapping(self):
        terminal = self.store.update_terminal_state(
            stop_bbox={"target": "sink", "region": {"row": 4, "column": 3}},
        )

        payload = LaViRA._trace_value(
            {"bbox": terminal.terminal_state.stop_bbox}
        )

        self.assertEqual(
            json.loads(json.dumps(payload)),
            {"bbox": {"target": "sink", "region": {"row": 4, "column": 3}}},
        )

    def test_replacement_invalidates_all_old_objective_provenance(self):
        self._propose_first_todo_complete("proposal:old")
        command = self.store.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.store.authorize_command(command, authorized=True)
        self.store.record_command_outcome(
            command,
            status="matched",
            observations={"translated": True},
        )

        replaced = self.store.replace_objective("treadmill", "second sink")

        self.assertEqual(replaced.todo_progress_status, "not_proposed")
        self.assertIsNone(replaced.last_todo_proposal_id)
        self.assertEqual(replaced.todo_evidence_ids, ())
        self.assertIsNone(replaced.last_outcome)
        self.assertEqual(replaced.todos[0]["status"], "pending")

    def test_invalid_command_preparation_is_complete_rollback(self):
        self.store.replace_objective("treadmill", "second sink")
        before = self.store.state
        with self.assertRaises(ValueError):
            self.store.prepare_command(action=1, expected_outcome="")
        self.assertEqual(self.store.state, before)

    def test_proposal_does_not_mutate_committed_todo_or_ground_on_translation(self):
        proposed = self._propose_first_todo_complete()
        self.assertEqual(proposed.todos[0]["status"], "pending")
        self.assertEqual(
            self.store.planning_todo_list()[0]["status"], "completed"
        )

        command = self.store.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.store.authorize_command(command, authorized=True)
        after_move = self.store.record_command_outcome(
            command,
            status="matched",
            observations={"translated": True},
        )
        self.assertEqual(after_move.todos[0]["status"], "pending")
        self.assertEqual(after_move.todo_progress_status, "proposed")

        grounded = self.store.ground_todo_proposal(
            proposal_id="proposal:audit:1",
            semantic_evidence_ids=("evidence:visual:1",),
            outcome_status="landmark_observed",
        )
        self.assertEqual(grounded.todos[0]["status"], "completed")
        self.assertEqual(grounded.todo_progress_status, "grounded")

    def test_grounded_todo_cannot_be_rolled_back_by_old_pending_claim(self):
        self._propose_first_todo_complete()
        self.store.ground_todo_proposal(
            proposal_id="proposal:audit:1",
            semantic_evidence_ids=("evidence:visual:1",),
            outcome_status="landmark_observed",
        )
        todos, rejections, version = self.store.preview_todo_updates(
            [{"index": 0, "status": "pending"}],
            enforce_order=True,
        )
        self.assertEqual(
            rejections[0]["reason"], "trusted_progress_no_rollback"
        )
        after = self.store.commit_todos(
            todos,
            expected_state_version=version,
            authorized=True,
            proposal_id="proposal:old-pending",
            expected_outcome={"status": "navigation_direction_selected"},
        )
        self.assertEqual(after.todos[0]["status"], "completed")

    def test_action_transaction_closes_outcome_when_normalization_fails(self):
        workflow = ActionTransactionWorkflow(self.store)
        command = workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )

        def invalid_result(_raw):
            raise ValueError("malformed environment output")

        with self.assertRaisesRegex(ValueError, "malformed environment output"):
            workflow.execute(
                command,
                lambda _action: ["raw-result"],
                normalize_outcome=invalid_result,
            )
        self.assertIsNone(self.store.state.pending_command)
        self.assertEqual(
            self.store.state.last_outcome.status,
            "outcome_processing_failed",
        )

    def test_every_command_event_versions_and_binds_its_outcome(self):
        before_version = self.store.state.state_version
        workflow = ActionTransactionWorkflow(self.store)
        command = workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.assertEqual(self.store.state.state_version, before_version + 1)
        workflow.dispatch(command, lambda _action: None)
        self.assertEqual(self.store.state.state_version, before_version + 2)
        outcome = workflow.record_outcome(
            command,
            status="matched",
            observations={"translated": True},
        ).last_outcome
        self.assertEqual(outcome.objective_id, command.objective_id)
        self.assertEqual(outcome.route_version, command.route_version)
        self.assertEqual(outcome.command_state_version, command.state_version)
        self.assertEqual(outcome.expected_outcome, command.expected_outcome)

    def test_runtime_action_adapter_closes_fake_environment_transaction(self):
        trainer = LaViRA.__new__(LaViRA)
        trainer.task_state_store = RecoveryExecutionWorkflow(self.store)
        trainer._trace = lambda *_args, **_kwargs: None
        calls = []
        trainer.envs = SimpleNamespace(
            step=lambda actions: calls.append(actions) or [
                ({"sensor_pose": (0.2, 0.0, 0.0)}, 0.0, False, {})
            ]
        )

        outputs = trainer._execute_environment_actions([{"action": 1}])

        self.assertEqual(len(outputs), 1)
        self.assertEqual(calls, [[{"action": 1}]])
        self.assertIsNone(self.store.state.pending_command)
        self.assertEqual(self.store.state.last_outcome.status, "matched")
        self.assertTrue(self.store.state.last_outcome.observations["translated"])

    def test_failed_recovery_can_retry_with_new_evidence_and_identity(self):
        workflow = RecoveryExecutionWorkflow(self.store)
        first = workflow.register_recovery_evidence(
            evidence_count=3,
            aggregate_evidence_id="evidence:aggregate:1",
            hypothesis_id="hypothesis:1",
        )
        self.assertTrue(first)
        workflow.execute_recovery_activation(
            "authority:failed:1", lambda: True
        )
        workflow.consume_recovery_answer((), lambda: None)
        self.assertEqual(self.store.state.recovery_phase, RecoveryPhase.FAILED)

        retry = workflow.register_recovery_evidence(
            evidence_count=4,
            aggregate_evidence_id="evidence:aggregate:2",
            hypothesis_id="hypothesis:2",
        )
        self.assertTrue(retry)
        self.assertEqual(
            self.store.state.recovery_phase,
            RecoveryPhase.HYPOTHESIS_ACTIVE,
        )
        self.assertEqual(
            self.store.state.active_hypothesis_id,
            "hypothesis:2",
        )

    def test_stop_command_binds_immutable_terminal_snapshot(self):
        workflow = RecoveryExecutionWorkflow(self.store)
        snapshot = workflow.install_terminal_proposal(
            proposal_id="proposal:stop:1",
            evidence_ids=("evidence:terminal:1",),
            authority_id="authority:stop:1",
            goal_region_label="standing region beside sink",
            stop_bbox={"target": "standing region beside sink"},
        )
        command = workflow.prepare_command(
            action=0,
            expected_outcome="episode_terminal",
        )
        self.assertEqual(command.terminal_proposal_id, "proposal:stop:1")
        self.assertEqual(
            command.terminal_snapshot_digest,
            snapshot.terminal_state.snapshot.digest,
        )
        with self.assertRaises(TypeError):
            snapshot.terminal_state.snapshot.stop_bbox["target"] = "other"

    def test_observe_only_stop_binds_snapshot_without_evidence_authority(self):
        workflow = RecoveryExecutionWorkflow(self.store)
        with self.assertRaisesRegex(ValueError, "requires proposal, evidence"):
            workflow.install_terminal_proposal(
                proposal_id="proposal:stop:strict",
                evidence_ids=(),
                authority_id="authority:strict",
                goal_region_label="top of stair landing",
                stop_bbox={"target": "top of stair landing"},
            )

        snapshot = workflow.install_observed_terminal_proposal(
            proposal_id="proposal:stop:observed",
            evidence_ids=(),
            authority_id="authority:observe-only-passthrough",
            goal_region_label="top of stair landing",
            stop_bbox={"target": "top of stair landing"},
        )
        command = workflow.prepare_command(
            action=0,
            expected_outcome="episode_terminal",
        )

        self.assertEqual(snapshot.terminal_state.snapshot.evidence_ids, ())
        self.assertEqual(
            command.terminal_snapshot_digest,
            snapshot.terminal_state.snapshot.digest,
        )
        self.assertTrue(
            all(item["status"] == "pending" for item in snapshot.todos)
        )

    def test_terminal_authority_grounds_provisional_todo_before_stop(self):
        proposed = self._propose_first_todo_complete("proposal:todo:terminal")
        todos = self.store.planning_todo_list()
        todos[-1]["status"] = "completed"
        todos[-1]["result"] = "occupancy verified"
        proposed = self.store.commit_todos(
            todos,
            expected_state_version=proposed.state_version,
            authorized=True,
            proposal_id="proposal:todo:terminal:final",
            expected_outcome={"status": "terminal_candidate_selected"},
            evidence_ids=("evidence:visual:1",),
        )
        grounded = self.store.ground_todo_with_terminal_authority(
            terminal_proposal_id="proposal:stop:terminal",
            terminal_evidence_ids=("evidence:terminal:1",),
            authority_id="authority:terminal:1",
        )
        self.assertEqual(grounded.todo_progress_status, "grounded")
        self.assertEqual(grounded.todos[-1]["status"], "completed")
        self.assertIn(
            "terminal-proposal:proposal:stop:terminal",
            grounded.todo_evidence_ids,
        )

    def test_terminal_authority_can_complete_only_pending_final_todo(self):
        proposed = self._propose_first_todo_complete("proposal:todo:terminal")
        todos = self.store.planning_todo_list()
        proposed = self.store.commit_todos(
            todos,
            expected_state_version=proposed.state_version,
            authorized=True,
            proposal_id="proposal:todo:terminal:pending-final",
            expected_outcome={"status": "terminal_candidate_selected"},
            evidence_ids=("evidence:visual:1",),
        )

        grounded = self.store.ground_todo_with_terminal_authority(
            terminal_proposal_id="proposal:stop:terminal",
            terminal_evidence_ids=("evidence:terminal:1",),
            authority_id="authority:terminal:1",
        )

        self.assertEqual(grounded.todos[-1]["status"], "completed")
        self.assertEqual(
            grounded.todos[-1]["result"],
            "evidence-supported terminal authority",
        )

    def test_l3_does_not_own_recovery_phase_transitions(self):
        source = RUNTIME_PATH.read_text(encoding="utf-8")
        self.assertNotIn(".transition_recovery(", source)
        self.assertNotIn("RecoveryPhase.", source)
        self.assertNotIn(".state.recovery_phase", source)

    def test_spatial_production_paths_use_one_kernel_owner(self):
        runtime = RUNTIME_PATH.read_text(encoding="utf-8")
        projector = PROJECTOR_PATH.read_text(encoding="utf-8")
        geometry = GEOMETRY_PATH.read_text(encoding="utf-8")
        self.assertIn("task_state_store.navigation_target_reached(", runtime)
        self.assertNotIn("np.sqrt((target_map_x", runtime)
        self.assertNotIn("100.0 / observation.map_resolution_cm", projector)
        self.assertNotIn("100.0 / observation.map_resolution_cm", geometry)
        self.assertIn("SpatialSemanticsKernel.pose_to_grid_cell", projector)
        self.assertIn("SpatialSemanticsKernel.agent_radius_cells", geometry)

    def test_blocked_target_requires_explicit_spatial_revision_to_expire(self):
        route_version = self.store.state.route_version
        self.store.set_navigation_target(
            (4, 3), expected_route_version=route_version
        )
        blocked = self.store.mark_navigation_target_blocked(
            (4, 3), reason="collision"
        )
        self.assertEqual(blocked.spatial_revision, 0)
        with self.assertRaisesRegex(RuntimeError, "blocked target"):
            self.store.set_navigation_target(
                (4, 3), expected_route_version=route_version
            )

        revised = self.store.record_spatial_revision("obstacle-map:v1")
        self.assertEqual(revised.spatial_revision, 1)
        selected = self.store.set_navigation_target(
            (4, 3), expected_route_version=route_version
        )
        self.assertEqual(selected.navigation_target, (4, 3))


if __name__ == "__main__":
    unittest.main()
