import unittest

from vlnce_baselines.control import CanonicalTaskStateStore, RecoveryPhase
from vlnce_baselines.workflows import ActionTransactionWorkflow


class RecoveryExecutionRegressionTest(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalTaskStateStore()
        self.store.start_episode("episode", "Go to the billiards table")
        self.store.install_todos([
            {"content": "Find billiards table", "status": "pending", "result": ""}
        ])
        self.workflow = ActionTransactionWorkflow(self.store)

    def install_stop_snapshot(self, suffix="1"):
        return self.store.install_terminal_proposal(
            proposal_id=f"proposal:stop:{suffix}",
            evidence_ids=(f"evidence:stop:{suffix}",),
            authority_id=f"authority:stop:{suffix}",
            goal_region_label="standing region beside sink",
            stop_bbox={"target": "standing region beside sink"},
        )

    def resolve(self, command, **observations):
        self.workflow.dispatch(command, lambda _action: None)
        return self.workflow.record_outcome(
            command,
            status="matched",
            observations=observations,
        )

    def test_stale_pre_recovery_route_cannot_execute_after_replacement(self):
        old = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.resolve(old, translated=True)
        replaced = self.workflow.replace_confirmed_objective(
            "billiards table", "sink"
        )
        calls = []

        with self.assertRaisesRegex(RuntimeError, "canonical pending command"):
            self.workflow.dispatch(old, lambda action: calls.append(action))

        self.assertEqual(calls, [])
        self.assertNotEqual(old.objective_id, replaced.objective_id)
        self.assertGreater(replaced.route_version, old.route_version)

    def test_oracle_arrival_without_stop_is_not_recovery_completion(self):
        self.workflow.replace_confirmed_objective("billiards table", "sink")
        movement = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        state = self.resolve(movement, translated=True, oracle_success=True)

        self.assertEqual(state.recovery_phase, RecoveryPhase.ACTING)
        self.assertNotEqual(state.recovery_phase, RecoveryPhase.COMPLETED)
        self.assertEqual(state.progress_status, "advanced")

    def test_authorized_stop_snapshot_cannot_drift_before_dispatch(self):
        self.workflow.replace_confirmed_objective("billiards table", "sink")
        movement = self.workflow.prepare_command(
            action=1,
            expected_outcome="translation_or_blockage_observed",
        )
        self.resolve(movement, translated=True)
        self.install_stop_snapshot("drift")
        stop = self.workflow.prepare_command(
            action=0,
            expected_outcome="episode_terminal",
        )

        with self.assertRaisesRegex(RuntimeError, "pending command"):
            self.store.set_navigation_target(
                (5, 5),
                expected_route_version=self.store.state.route_version,
            )

        final = self.resolve(stop, done=True)
        self.assertEqual(final.recovery_phase, RecoveryPhase.COMPLETED)


if __name__ == "__main__":
    unittest.main()
