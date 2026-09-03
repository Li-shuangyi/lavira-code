import unittest

from vlnce_baselines.utils.prompts import (
    TERMINAL_EVIDENCE_VA_SUFFIX,
    TERMINAL_VERIFICATION_NAVIGATE_CORRECTION,
    TERMINAL_VERIFICATION_TODO_CORRECTION,
    TERMINAL_VERIFICATION_LA_COMMIT_CORRECTION,
    terminal_evidence_va_suffix,
    terminal_verification_action_is_valid,
    terminal_verification_la_commit_is_valid,
    terminal_verification_prompt_context,
    todo_completion_claim_is_consistent,
)
from vlnce_baselines.evidence.contracts import TerminalVerificationRequest


class TerminalEvidencePromptTest(unittest.TestCase):
    def test_negated_todo_completion_is_not_a_commit_claim(self):
        for reasoning in (
            "No TODO items are completed yet.",
            "None of the TODO items are complete.",
            "The first TODO is not complete.",
            "Nothing is done.",
        ):
            with self.subTest(reasoning=reasoning):
                self.assertTrue(todo_completion_claim_is_consistent({
                    "reasoning_todo": reasoning,
                    "todo_updates": [],
                }))

    def test_affirmative_todo_completion_requires_structured_update(self):
        for reasoning in (
            "Items 0-1 are effectively completed.",
            "The kitchen stage is complete.",
        ):
            with self.subTest(reasoning=reasoning):
                self.assertFalse(todo_completion_claim_is_consistent({
                    "reasoning_todo": reasoning,
                    "todo_updates": [],
                }))

    def test_recap_of_already_completed_items_needs_no_new_update(self):
        todos = [
            {"content": "Exit the room", "status": "completed"},
            {"content": "Turn left", "status": "completed"},
            {"content": "Head toward the kitchen", "status": "pending"},
        ]
        self.assertTrue(todo_completion_claim_is_consistent(
            {
                "reasoning_todo": (
                    "Items [0] 'Exit the room' and [1] 'Turn left' are "
                    "effectively completed. I am working on [2]."
                ),
                "todo_updates": [],
            },
            current_todos=todos,
        ))
        self.assertTrue(todo_completion_claim_is_consistent(
            {
                "reasoning_todo": (
                    "TODO item 0 is marked as completed in the list."
                ),
                "todo_updates": [],
            },
            current_todos=todos,
        ))

    def test_unbound_completion_prose_cannot_authorize_a_retry(self):
        self.assertTrue(todo_completion_claim_is_consistent(
            {
                "reasoning_todo": "The approach stage is complete.",
                "todo_updates": [],
            },
            current_todos=[{"content": "Exit room", "status": "pending"}],
        ))

    def test_referenced_pending_completion_requires_update(self):
        todos = [
            {"content": "Exit the room", "status": "completed"},
            {"content": "Turn left", "status": "pending"},
            {"content": "Head toward the kitchen", "status": "pending"},
        ]
        for reasoning in (
            "Items 0-2 are effectively completed.",
            "The 'Head toward the kitchen' step is complete.",
            "TODO item 1 is marked as completed in the list.",
        ):
            with self.subTest(reasoning=reasoning):
                self.assertFalse(todo_completion_claim_is_consistent(
                    {"reasoning_todo": reasoning, "todo_updates": []},
                    current_todos=todos,
                ))

    def test_default_mode_adds_no_prompt_text(self):
        self.assertEqual(terminal_evidence_va_suffix(False), "")

    def test_enabled_mode_requests_strict_terminal_payload(self):
        suffix = terminal_evidence_va_suffix(True)

        self.assertEqual(suffix, TERMINAL_EVIDENCE_VA_SUFFIX)
        self.assertIn('"terminal_evidence"', suffix)
        self.assertIn('"goal_region_bbox_2d"', suffix)
        self.assertIn("normalized [x1, y1, x2, y2]", suffix)
        self.assertIn("0..1000", suffix)
        self.assertIn("JSON booleans", suffix)
        self.assertIn(
            '"target" must exactly equal',
            suffix,
        )
        self.assertIn("bbox\n  field to JSON null", suffix)
        self.assertIn(
            '"image_alone_proves_agent_in_goal_region" to false',
            suffix,
        )
        self.assertIn(
            "Never reuse the landmark label as the goal-region label",
            suffix,
        )
        self.assertIn(
            "never copy the\n  landmark bounding box",
            suffix,
        )
        self.assertIn('action is NAVIGATE, omit "terminal_evidence"', suffix)

    def test_pending_verification_is_read_only_and_locks_region_label(self):
        context = terminal_verification_prompt_context(
            TerminalVerificationRequest(
                request_id="terminal-verification:312:1",
                proposal_id="proposal:312:252:vision_action:0",
                episode_id="312",
                step=252,
                required_predicates=("agent_in_goal_region",),
                reason_codes=("terminal_evidence_unknown",),
            ),
            "poolside standing surface",
        )

        self.assertIn("agent_in_goal_region", context)
        self.assertIn('"poolside standing surface"', context)
        self.assertIn("does not prescribe movement", context)
        self.assertIn("exactly reuse", context)
        self.assertIn("must choose NAVIGATE", context)
        self.assertIn("mark that TODO completed in todo_updates", context)
        self.assertIn("replacement landmark", context)
        self.assertIn("otherwise do not claim", context)

    def test_pending_verification_acknowledges_actual_movement(self):
        context = terminal_verification_prompt_context(
            TerminalVerificationRequest(
                request_id="terminal-verification:312:1",
                proposal_id="proposal:312:252:vision_action:0",
                episode_id="312",
                step=252,
                required_predicates=("agent_in_goal_region",),
                reason_codes=("terminal_evidence_unknown",),
            ),
            "poolside standing surface",
            intervening_movement_observed=True,
        )

        self.assertIn(
            "environment movement has occurred",
            context,
        )
        self.assertNotIn("must choose NAVIGATE", context)

    def test_pending_verification_reports_read_only_current_occupancy(self):
        context = terminal_verification_prompt_context(
            TerminalVerificationRequest(
                request_id="terminal-verification:312:1",
                proposal_id="proposal:312:252:vision_action:0",
                episode_id="312",
                step=252,
                required_predicates=("agent_in_goal_region",),
                reason_codes=("terminal_evidence_unknown",),
            ),
            "poolside standing surface",
            intervening_movement_observed=True,
            current_occupancy_status={
                "relation": "supports",
                "reason": "agent_cell_inside_persistent_footprint",
            },
        )

        self.assertIn("agent_in_goal_region=supports", context)
        self.assertIn("does not authorize STOP", context)

    def test_evidence_neutral_stop_is_rejected_before_ingestion(self):
        self.assertFalse(
            terminal_verification_action_is_valid(
                "STOP",
                requires_navigation=True,
            )
        )
        self.assertTrue(
            terminal_verification_action_is_valid(
                "NAVIGATE",
                requires_navigation=True,
            )
        )
        self.assertTrue(
            terminal_verification_action_is_valid(
                "STOP",
                requires_navigation=False,
            )
        )
        self.assertFalse(
            terminal_verification_action_is_valid(
                "STOP",
                requires_navigation=False,
                final_todo_completed=False,
            )
        )
        self.assertTrue(
            terminal_verification_action_is_valid(
                "NAVIGATE",
                requires_navigation=False,
                final_todo_completed=False,
            )
        )
        self.assertTrue(
            terminal_verification_action_is_valid(
                "STOP",
                requires_navigation=False,
                final_todo_completed=False,
                has_terminal_evidence=True,
            )
        )
        self.assertFalse(
            terminal_verification_action_is_valid(
                "STOP",
                requires_navigation=True,
                final_todo_completed=False,
                has_terminal_evidence=True,
            )
        )
        self.assertIn(
            "Return a corrected JSON decision",
            TERMINAL_VERIFICATION_NAVIGATE_CORRECTION,
        )
        self.assertIn(
            "final TODO",
            TERMINAL_VERIFICATION_TODO_CORRECTION,
        )
        self.assertIn(
            "preserve action STOP",
            TERMINAL_VERIFICATION_TODO_CORRECTION,
        )
        self.assertIn(
            "complete required terminal_evidence object",
            TERMINAL_VERIFICATION_TODO_CORRECTION,
        )
        self.assertIn(
            "after every predecessor is complete",
            TERMINAL_VERIFICATION_TODO_CORRECTION,
        )
        self.assertIn(
            "Otherwise return action NAVIGATE",
            TERMINAL_VERIFICATION_TODO_CORRECTION,
        )

    def test_la_commit_is_required_only_with_complete_visible_evidence(self):
        pending = {
            "clarification_landmark_visibility": "observed",
            "todo_updates": [],
        }
        completed = {
            "clarification_landmark_visibility": "observed",
            "todo_updates": [
                {
                    "index": 2,
                    "status": "completed",
                    "result": "Inside the retained platform footprint.",
                }
            ],
        }

        self.assertFalse(
            terminal_verification_la_commit_is_valid(
                pending,
                final_todo_index=2,
                occupancy_supported=True,
            )
        )
        self.assertTrue(
            terminal_verification_la_commit_is_valid(
                completed,
                final_todo_index=2,
                occupancy_supported=True,
            )
        )
        self.assertTrue(
            terminal_verification_la_commit_is_valid(
                pending,
                final_todo_index=2,
                occupancy_supported=False,
            )
        )
        self.assertIn(
            "does not require STOP",
            TERMINAL_VERIFICATION_LA_COMMIT_CORRECTION,
        )


if __name__ == "__main__":
    unittest.main()
