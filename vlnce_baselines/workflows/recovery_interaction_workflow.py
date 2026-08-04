"""L2 orchestration for clarification validation and bounded re-query."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    DialogueTurn,
    ExecutionValidation,
)


@dataclass(frozen=True)
class RecoveryInteractionDirective:
    """Next workflow step after validating a proposed terminal action."""

    validation: ExecutionValidation
    prepared_question: Optional[str] = None

    @property
    def should_accept_terminal_action(self) -> bool:
        return self.validation.next_action != "requery"


class RecoveryInteractionWorkflow:
    """Sequence validation, re-query preparation, and human interaction."""

    def __init__(self, dialogue: DialogueRecovery) -> None:
        self.dialogue = dialogue

    def evaluate_stop_proposal(
        self,
        clarification_visibility: str,
        *,
        goal_region_supported: bool = True,
    ) -> RecoveryInteractionDirective:
        validation = self.dialogue.validate_stop_proposal(
            clarification_visibility,
            goal_region_supported=goal_region_supported,
        )
        if validation is None:
            raise ValueError(
                "stop validation requires an active clarification turn"
            )
        question = (
            self.dialogue.prepare_question()
            if validation.next_action == "requery"
            else None
        )
        return RecoveryInteractionDirective(
            validation=validation,
            prepared_question=question,
        )

    def request_prepared_clarification(
        self,
        question: str,
    ) -> Optional[DialogueTurn]:
        return self.dialogue.answer_prepared_question(question)

    def apply_terminal_result(
        self,
        metrics: Dict[str, Any],
        *,
        terminal_reason: Optional[str],
    ) -> Dict[str, Any]:
        """Project a workflow terminal reason onto episode metrics."""
        failure_reasons = {
            "clarification_budget_exhausted",
            "clarification_requery_rejected",
            "selective_enforcement_policy_error",
            "recovery_execution_timeout",
        }
        if terminal_reason not in failure_reasons:
            return metrics
        metrics["success"] = 0.0
        metrics["spl"] = 0.0
        metrics["sdtw"] = 0.0
        metrics["terminal_reason"] = terminal_reason
        metrics["failed_clarification_count"] = (
            self.dialogue.failed_clarification_count
        )
        return metrics
