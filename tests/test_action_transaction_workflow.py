import unittest

from vlnce_baselines.control import CanonicalTaskStateStore, RecoveryPhase
from vlnce_baselines.workflows import ActionTransactionWorkflow


class ActionTransactionWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalTaskStateStore()
        self.store.start_episode("7", "Go to the treadmill")
        self.store.install_todos([
            {"content": "Find treadmill", "status": "pending", "result": ""},
            {"content": "Wait by treadmill", "status": "pending", "result": ""},
        ])
        self.workflow = ActionTransactionWorkflow(self.store)

    def install_stop_snapshot(self, suffix="1"):
        return self.store.install_terminal_proposal(
            proposal_id=f"proposal:stop:{suffix}",
            evidence_ids=(f"evidence:stop:{suffix}",),
            authority_id=f"authority:stop:{suffix}",
            goal_region_label="standing region beside target",
            stop_bbox={"target": "standing region beside target"},
        )

    def test_replacement_updates_executable_objective_and_invalidates_route(self):
        before = self.store.state

        after = self.workflow.replace_confirmed_objective(
            "treadmill", "second sink"
        )

        self.assertNotEqual(after.objective_id, before.objective_id)
        self.assertEqual(after.route_version, before.route_version + 1)
        self.assertEqual(after.executable_objective.target_label, "second sink")
        self.assertIsNone(after.navigation_target)
        self.assertIsNone(after.terminal_proposal_id)
        self.assertEqual(after.recovery_phase, RecoveryPhase.GROUNDING)

    def test_failed_replacement_is_a_complete_rollback(self):
        before = self.store.state

        with self.assertRaises(ValueError):
            self.workflow.replace_confirmed_objective("missing", "second sink")

        self.assertEqual(self.store.state, before)

    def test_command_is_version_bound_and_requires_one_outcome(self):
        command = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        state = self.store.state
        self.assertEqual(command.objective_id, state.objective_id)
        self.assertEqual(command.state_version, state.state_version)
        self.assertEqual(command.route_version, state.route_version)

        with self.assertRaisesRegex(RuntimeError, "unresolved command"):
            self.workflow.prepare_command(
                action=2, expected_outcome="heading_change_observed"
            )

        calls = []
        result = self.workflow.dispatch(
            command,
            lambda action: calls.append(action) or "environment-result",
        )
        self.assertEqual(result, "environment-result")
        self.assertEqual(calls, [1])

        with self.assertRaisesRegex(RuntimeError, "outcome"):
            self.workflow.prepare_command(
                action=2, expected_outcome="heading_change_observed"
            )

        after = self.workflow.record_outcome(
            command,
            status="matched",
            observations={"translated": True},
        )
        self.assertIsNone(after.pending_command)
        self.assertEqual(after.last_outcome.command_id, command.command_id)
        self.assertEqual(after.progress_status, "advanced")

        with self.assertRaisesRegex(RuntimeError, "already resolved"):
            self.workflow.record_outcome(
                command,
                status="matched",
                observations={"translated": True},
            )

    def test_rejected_dispatch_neither_calls_environment_nor_mutates_state(self):
        command = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        before = self.store.state
        calls = []

        with self.assertRaises(PermissionError):
            self.workflow.dispatch(
                command,
                lambda action: calls.append(action),
                authorized=False,
            )

        self.assertEqual(calls, [])
        self.assertEqual(self.store.state, before)

    def test_dispatch_failure_is_recorded_before_another_command(self):
        command = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )

        def fail(_action):
            raise OSError("environment unavailable")

        with self.assertRaisesRegex(OSError, "environment unavailable"):
            self.workflow.dispatch(command, fail)

        self.assertIsNone(self.store.state.pending_command)
        self.assertEqual(self.store.state.last_outcome.status, "dispatch_failed")

    def test_pending_stop_snapshot_blocks_state_refresh(self):
        self.install_stop_snapshot("pending")
        command = self.workflow.prepare_command(
            action=0,
            expected_outcome="episode_terminal",
        )
        todos = self.store.state.todo_list()

        with self.assertRaisesRegex(RuntimeError, "pending command"):
            self.store.commit_todos(
                todos,
                expected_state_version=self.store.state.state_version,
                authorized=True,
                proposal_id="proposal:7:stop-refresh",
                expected_outcome={"status": "navigation_direction_selected"},
            )

        self.workflow.dispatch(command, lambda _action: None)
        self.workflow.record_outcome(
            command,
            status="matched",
            observations={"done": True},
        )

    def test_recovery_lifecycle_rejects_skips_but_allows_retry(self):
        self.store.transition_recovery(RecoveryPhase.DETECTED)
        self.store.transition_recovery(RecoveryPhase.EVIDENCE_PENDING)
        self.store.transition_recovery(RecoveryPhase.HYPOTHESIS_ACTIVE)
        self.store.mark_recovery_attempt(3)
        self.store.transition_recovery(RecoveryPhase.AUTHORIZED)
        self.store.transition_recovery(RecoveryPhase.ANSWER_RECEIVED)
        self.store.transition_recovery(RecoveryPhase.GROUNDING)
        self.store.transition_recovery(RecoveryPhase.EVIDENCE_PENDING)
        self.assertEqual(
            self.store.state.recovery_phase, RecoveryPhase.EVIDENCE_PENDING
        )

        with self.assertRaisesRegex(ValueError, "illegal recovery transition"):
            self.store.transition_recovery(RecoveryPhase.COMPLETED)

    def test_recovery_retry_requires_new_evidence(self):
        self.store.transition_recovery(RecoveryPhase.DETECTED)
        self.store.transition_recovery(RecoveryPhase.HYPOTHESIS_ACTIVE)
        self.store.mark_recovery_attempt(3)
        self.store.transition_recovery(RecoveryPhase.EVIDENCE_PENDING)
        self.store.transition_recovery(RecoveryPhase.HYPOTHESIS_ACTIVE)

        with self.assertRaisesRegex(RuntimeError, "newly accumulated evidence"):
            self.store.mark_recovery_attempt(3)

        after = self.store.mark_recovery_attempt(4)
        self.assertEqual(after.recovery_attempt_count, 2)
        self.assertEqual(after.last_recovery_attempt_evidence_count, 4)

    def test_recovery_action_and_stop_advance_lifecycle_automatically(self):
        self.workflow.replace_confirmed_objective("treadmill", "second sink")
        action = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.assertEqual(self.store.state.recovery_phase, RecoveryPhase.ACTING)
        self.workflow.dispatch(action, lambda _action: None)
        self.workflow.record_outcome(
            action,
            status="matched",
            observations={"translated": True},
        )

        self.install_stop_snapshot("complete")
        stop = self.workflow.prepare_command(
            action=0,
            expected_outcome="episode_terminal",
        )
        self.assertEqual(
            self.store.state.recovery_phase,
            RecoveryPhase.TERMINAL_CANDIDATE,
        )
        self.workflow.dispatch(stop, lambda _action: None)
        after = self.workflow.record_outcome(
            stop,
            status="matched",
            observations={"done": True},
        )
        self.assertEqual(after.recovery_phase, RecoveryPhase.COMPLETED)


if __name__ == "__main__":
    unittest.main()
