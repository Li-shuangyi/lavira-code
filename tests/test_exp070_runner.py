import unittest

from eval_scripts.run_exp070 import level1_gates, plan


class Exp070RunnerTest(unittest.TestCase):
    def test_plan_is_one_excluded_level1_pilot(self):
        self.assertEqual(plan(), [{"trial_index": 1, "replicate": 1, "episode_id": "187", "condition": "mechanism", "role": "level1_pilot", "run_id": "exp070-level1-r1-ep187-mechanism"}])

    def test_level1_gates_require_atomic_state_transition(self):
        events = [
            {"event": "landmark_mismatch_opportunity", "step": 76},
            {"event": "landmark_mismatch_recovery_activated", "step": 76},
            {"event": "dialogue_help_requested", "step": 76},
            {"event": "dialogue_facts_updated", "step": 76, "fact_status": "confirmed"},
            {"event": "confirmed_instruction_patch_applied", "step": 76, "previous_objective_id": "objective:187:0", "objective_id": "objective:187:1", "route_version": 1},
            {"event": "stale_route_state_invalidated", "step": 76, "objective_id": "objective:187:1", "route_version": 1},
            {"event": "canonical_task_state_committed", "step": 76, "objective_id": "objective:187:1", "route_version": 1},
            {"event": "episode_end"},
        ]
        treatment = {"contract_valid": True, "treatment_delivered": True}
        self.assertTrue(all(level1_gates(events, treatment).values()))
        events[4]["objective_id"] = "objective:187:0"
        self.assertFalse(level1_gates(events, treatment)["objective_replaced"])


if __name__ == "__main__":
    unittest.main()
