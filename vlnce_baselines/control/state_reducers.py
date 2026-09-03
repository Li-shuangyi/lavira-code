from dataclasses import replace
from typing import Any, FrozenSet

from .state_model import CanonicalTaskState


class _PureReducer:
    fields: FrozenSet[str] = frozenset()

    @classmethod
    def reduce(cls, state: CanonicalTaskState, **changes: Any) -> CanonicalTaskState:
        unknown = set(changes) - cls.fields
        if unknown:
            raise ValueError(
                f"{cls.__name__} cannot mutate fields: {sorted(unknown)}"
            )
        return replace(
            state,
            **changes,
            state_version=state.state_version + 1,
        )


class EpisodeStateReducer(_PureReducer):
    """Cross-domain route replacement is one atomic episode transaction."""

    fields = frozenset(CanonicalTaskState.__dataclass_fields__) - {
        "episode_id", "state_version"
    }


class TodoStateReducer(_PureReducer):
    fields = frozenset({
        "todos", "todos_installed", "todo_progress_status",
        "last_todo_proposal_id", "todo_evidence_ids",
        "pending_todo_proposal", "pending_todo_expected_status",
    })


class TerminalStateReducer(_PureReducer):
    fields = frozenset({"terminal_state", "terminal_proposal_id"})


class NavigationStateReducer(_PureReducer):
    fields = frozenset({
        "navigation_target", "navigation_runtime", "spatial_revision",
        "obstacle_signature", "blocked_navigation_targets",
        "executable_objective", "grounding_status",
    })


class RecoveryStateReducer(_PureReducer):
    fields = frozenset({
        "recovery_phase", "recovery_attempt_count",
        "last_recovery_attempt_evidence_count", "active_recovery_evidence_id",
        "active_hypothesis_id", "active_authority_id",
        "recovery_answer_evidence_ids",
    })


class VisualCoverageStateReducer(_PureReducer):
    fields = frozenset({
        "visual_coverage_id", "visual_coverage_objective_id",
        "visual_coverage_landmark",
        "visual_coverage_search_region", "visual_coverage_observations",
        "visual_coverage_determinate_count",
        "visual_coverage_pending_request",
        "visual_coverage_extra_position_used", "visual_source_status",
        "visual_coverage_disposition",
        "landmark_belief_snapshot_id", "landmark_belief_objective_id",
        "landmark_belief_route_version", "landmark_belief_spatial_revision",
        "landmark_beliefs",
    })


class ActionStateReducer(_PureReducer):
    fields = frozenset({
        "pending_command", "pending_command_dispatched", "last_outcome",
        "command_sequence", "recovery_phase", "progress_status",
        "todos", "pending_todo_proposal", "pending_todo_expected_status",
        "todo_progress_status", "todo_evidence_ids",
    })
