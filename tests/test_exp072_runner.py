import unittest

from eval_scripts.run_exp072 import architecture_gates, load_protocol, plan, verdict


class Exp072RunnerTest(unittest.TestCase):
    def test_plan_locks_new_ids_for_three_frozen_units(self):
        items = plan(load_protocol())
        self.assertEqual(
            [(item["replicate"], item["episode_id"]) for item in items],
            [(1, "454"), (2, "643"), (2, "1148")],
        )
        self.assertTrue(all(item["run_id"].startswith("exp072-") for item in items))

    def test_architecture_gate_requires_bound_post_replacement_outcome(self):
        lifecycle_names = (
            "landmark_mismatch_opportunity",
            "landmark_mismatch_recovery_activated",
            "dialogue_help_requested",
            "dialogue_facts_updated",
            "confirmed_instruction_patch_applied",
            "stale_route_state_invalidated",
        )
        events = [{"event": name, "step": 20} for name in lifecycle_names]
        events[3]["fact_status"] = "confirmed"
        events[4].update(
            {
                "previous_objective_id": "objective:old",
                "objective_id": "objective:new",
                "route_version": 2,
            }
        )
        events[5].update({"objective_id": "objective:new", "route_version": 2})
        events.extend(
            [
                {
                    "event": "canonical_task_state_committed",
                    "step": 20,
                    "objective_id": "objective:new",
                    "route_version": 2,
                },
                {
                    "event": "episode_end",
                    "step": 30,
                },
                {
                    "event": "canonical_action_outcome_recorded",
                    "step": 21,
                    "command": {
                        "command_id": "command:1",
                        "objective_id": "objective:new",
                        "route_version": 2,
                        "expected_outcome": "translation_or_blockage_observed",
                    },
                    "outcome": {
                        "command_id": "command:1",
                        "objective_id": "objective:new",
                        "route_version": 2,
                        "expected_outcome": "translation_or_blockage_observed",
                    },
                },
            ]
        )
        events.insert(
            4,
            {
                "event": "canonical_action_outcome_recorded",
                "step": 20,
                "command": {
                    "command_id": "command:pre-patch",
                    "objective_id": "objective:old",
                    "route_version": 1,
                    "expected_outcome": "heading_change_observed",
                },
                "outcome": {
                    "command_id": "command:pre-patch",
                    "objective_id": "objective:old",
                    "route_version": 1,
                    "expected_outcome": "heading_change_observed",
                },
            },
        )
        treatment = {"contract_valid": True, "treatment_delivered": True}
        self.assertTrue(all(architecture_gates(events, treatment).values()))
        events[-1]["outcome"]["objective_id"] = "objective:old"
        self.assertFalse(
            architecture_gates(events, treatment)[
                "canonical_action_transaction_closed"
            ]
        )

    def test_verdict_requires_all_gates_and_two_successes(self):
        def record(success):
            return {"gates": {"contract": True}, "metrics": {"success": success}}

        self.assertEqual(verdict([record(1)], 3, 2), "partial")
        self.assertEqual(
            verdict([record(1), record(1), record(0)], 3, 2),
            "level1_passed",
        )
        self.assertEqual(
            verdict([record(1), record(0), record(0)], 3, 2),
            "limited_existence",
        )


if __name__ == "__main__":
    unittest.main()
