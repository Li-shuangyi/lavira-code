import unittest

from eval_scripts.aggregate_exp024 import summarize


def row(episode, condition, success, *, activated=False):
    return {
        "episode_id": episode,
        "condition": condition,
        "run_id": f"{episode}-{condition}",
        "success": float(success),
        "spl": 0.0,
        "ndtw": 0.0,
        "distance_to_goal": 1.0,
        "path_length": 1.0,
        "steps_taken": 1.0,
        "mismatch_opportunity": activated,
        "mismatch_activated": activated,
        "evidence_selection_exact": True,
    }


class AggregateExp024Test(unittest.TestCase):
    def test_success_without_activation_is_not_attributed_to_mechanism(self):
        frozen = []
        current = []
        for episode, injected, current_success, activated in (
            ("454", 1, 1, True),
            ("705", 0, 0, False),
            ("765", 0, 1, False),
        ):
            frozen.extend((
                row(episode, "normal", 1),
                row(episode, "injected", injected),
                row(episode, "mechanism", 0),
            ))
            current.append(row(episode, "mechanism", current_success, activated=activated))

        primary = summarize(frozen, current)["primary"]

        self.assertEqual(primary["recovered_injected_failures"], 1)
        self.assertEqual(primary["descriptive_recovery_rate"], 0.5)
        self.assertEqual(primary["mechanism_attributable_recoveries"], 0)
        self.assertEqual(primary["mechanism_attributable_recovery_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()
