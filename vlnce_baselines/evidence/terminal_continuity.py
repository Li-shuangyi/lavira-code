"""L1 producer for LA-to-VA terminal continuity evidence."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    TerminalContinuityContext,
    TerminalTodoStatus,
)


class TerminalContinuityProducer:
    """Assess whether a STOP agrees with the preceding language decision."""

    producer_id = "terminal_continuity_producer"

    @staticmethod
    def _pose(
        value: Any,
    ) -> Optional[Tuple[float, float, float]]:
        if not isinstance(value, (list, tuple)) or len(value) < 3:
            return None
        return tuple(float(item) for item in value[:3])

    @staticmethod
    def _final_todo_status(
        todo_list: Any,
    ) -> TerminalTodoStatus:
        if not isinstance(todo_list, (list, tuple)) or not todo_list:
            return TerminalTodoStatus.UNKNOWN
        final_item = todo_list[-1]
        if not isinstance(final_item, dict):
            return TerminalTodoStatus.UNKNOWN
        status = str(final_item.get("status", "")).strip().lower()
        if status == TerminalTodoStatus.PENDING.value:
            return TerminalTodoStatus.PENDING
        if status == TerminalTodoStatus.COMPLETED.value:
            return TerminalTodoStatus.COMPLETED
        return TerminalTodoStatus.UNKNOWN

    @staticmethod
    def _incomplete_prior_todo_indexes(todo_list: Any) -> Tuple[int, ...]:
        if not isinstance(todo_list, (list, tuple)) or not todo_list:
            return ()
        return tuple(
            index
            for index, item in enumerate(todo_list[:-1])
            if not isinstance(item, dict)
            or str(item.get("status", "")).strip().lower()
            != TerminalTodoStatus.COMPLETED.value
        )

    def context_from_decisions(
        self,
        *,
        preceding_language_step: int,
        preceding_language_action: str,
        preceding_context: Dict[str, Any],
        current_context: Dict[str, Any],
    ) -> TerminalContinuityContext:
        return TerminalContinuityContext(
            preceding_language_step=int(preceding_language_step),
            preceding_language_action=str(preceding_language_action),
            final_todo_status=self._final_todo_status(
                preceding_context.get("todo_list")
            ),
            language_pose=self._pose(preceding_context.get("pose")),
            current_pose=self._pose(current_context.get("pose")),
            language_action_count=self._action_count(
                preceding_context.get("navigation_action_count")
            ),
            current_action_count=self._action_count(
                current_context.get("navigation_action_count")
            ),
            language_translation_count=self._action_count(
                preceding_context.get("navigation_translation_count")
            ),
            current_translation_count=self._action_count(
                current_context.get("navigation_translation_count")
            ),
            terminal_occupancy_supported=(
                current_context.get("terminal_occupancy_relation")
                == EvidenceRelation.SUPPORTS.value
            ),
            incomplete_prior_todo_indexes=(
                self._incomplete_prior_todo_indexes(
                    preceding_context.get("todo_list")
                )
            ),
        )

    @staticmethod
    def _action_count(value: Any) -> Optional[int]:
        if value is None:
            return None
        count = int(value)
        if count < 0:
            raise ValueError("navigation_action_count cannot be negative")
        return count

    @staticmethod
    def _intervening_movement(
        context: TerminalContinuityContext,
    ) -> Optional[bool]:
        if (
            context.language_translation_count is not None
            and context.current_translation_count is not None
        ):
            if (
                context.current_translation_count
                < context.language_translation_count
            ):
                raise ValueError(
                    "navigation_translation_count cannot decrease"
                )
            return (
                context.current_translation_count
                > context.language_translation_count
            )
        if (
            context.language_action_count is not None
            and context.current_action_count is not None
        ):
            if (
                context.current_action_count
                < context.language_action_count
            ):
                raise ValueError(
                    "navigation_action_count cannot decrease"
                )
            return (
                context.current_action_count
                > context.language_action_count
            )
        if context.language_pose is None or context.current_pose is None:
            return None
        return any(
            abs(current - previous) > 1e-6
            for previous, current in zip(
                context.language_pose,
                context.current_pose,
            )
        )

    def produce(
        self,
        *,
        episode_id: str,
        step: int,
        sequence: int,
        context: TerminalContinuityContext,
    ) -> EvidenceItem:
        intervening_movement = self._intervening_movement(context)
        pose_changed = (
            None
            if context.language_pose is None
            or context.current_pose is None
            else any(
                abs(current - previous) > 1e-6
                for previous, current in zip(
                    context.language_pose,
                    context.current_pose,
                )
            )
        )
        heading_only_reobservation = bool(
            context.language_translation_count is not None
            and context.current_translation_count is not None
            and context.current_translation_count
            == context.language_translation_count
            and context.language_action_count is not None
            and context.current_action_count is not None
            and context.current_action_count
            > context.language_action_count
            and pose_changed is True
        )
        if context.incomplete_prior_todo_indexes:
            relation = EvidenceRelation.CONFLICTS
            reason = "required_route_action_missing"
        elif (
            context.final_todo_status == TerminalTodoStatus.PENDING
            and heading_only_reobservation
        ):
            relation = EvidenceRelation.SUPPORTS
            reason = "pending_terminal_todo_reobserved_without_translation"
        elif (
            context.final_todo_status == TerminalTodoStatus.PENDING
            and intervening_movement is False
            and context.terminal_occupancy_supported
        ):
            relation = EvidenceRelation.SUPPORTS
            reason = "pending_terminal_todo_already_occupies_goal_region"
        elif (
            context.final_todo_status == TerminalTodoStatus.PENDING
            and intervening_movement is False
        ):
            relation = EvidenceRelation.CONFLICTS
            reason = "pending_terminal_todo_without_intervening_movement"
        elif (
            context.final_todo_status == TerminalTodoStatus.COMPLETED
            and intervening_movement is False
        ):
            relation = EvidenceRelation.SUPPORTS
            reason = "completed_terminal_todo_with_stable_pose"
        else:
            relation = EvidenceRelation.UNKNOWN
            reason = "terminal_continuity_not_determined"

        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:"
                f"terminal_continuity:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:terminal_transition",
            source_modality=EvidenceModality.EXECUTION,
            evidence_level=EvidenceLevel.DERIVED,
            producer=self.producer_id,
            claim={
                "subject": "la_va_terminal_continuity",
                "predicate": "supports_terminal_transition",
                "object": f"episode:{episode_id}:step:{step}",
            },
            relation=relation,
            status=EvidenceStatus.CONFIRMED,
            observation={
                "preceding_language_step": (
                    context.preceding_language_step
                ),
                "preceding_language_action": (
                    context.preceding_language_action
                ),
                "final_todo_status": (
                    context.final_todo_status.value
                ),
                "language_pose": context.language_pose,
                "current_pose": context.current_pose,
                "language_action_count": (
                    context.language_action_count
                ),
                "current_action_count": context.current_action_count,
                "language_translation_count": (
                    context.language_translation_count
                ),
                "current_translation_count": (
                    context.current_translation_count
                ),
                "intervening_movement": intervening_movement,
                "pose_changed": pose_changed,
                "heading_only_reobservation": heading_only_reobservation,
                "terminal_occupancy_supported": (
                    context.terminal_occupancy_supported
                ),
                "incomplete_prior_todo_indexes": (
                    context.incomplete_prior_todo_indexes
                ),
                "reason": reason,
            },
            provenance={
                "producer": self.producer_id,
                "inputs": (
                    "preceding_language_decision",
                    "current_vision_decision",
                ),
            },
        )
