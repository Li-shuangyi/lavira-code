from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .contracts import (
    ActionOutcome,
    BlockedNavigationTarget,
    ExecutableObjective,
    FrozenMapping,
    NavigationCommand,
    NavigationRuntimeState,
    RecoveryPhase,
    TerminalTransactionState,
    thaw_value,
)


@dataclass(frozen=True)
class CanonicalTaskState:
    """Immutable episode state; mutation is owned by the store facade."""

    episode_id: str
    objective_id: str
    instruction: str
    todos: Tuple[FrozenMapping, ...]
    todos_installed: bool = False
    state_version: int = 0
    route_version: int = 0
    executable_objective: Optional[ExecutableObjective] = None
    navigation_target: Optional[Tuple[int, int]] = None
    navigation_runtime: NavigationRuntimeState = field(
        default_factory=NavigationRuntimeState
    )
    spatial_revision: int = 0
    obstacle_signature: Optional[str] = None
    blocked_navigation_targets: Tuple[BlockedNavigationTarget, ...] = ()
    visual_coverage_id: Optional[str] = None
    visual_coverage_objective_id: Optional[str] = None
    visual_coverage_landmark: Optional[str] = None
    visual_coverage_search_region: Optional[str] = None
    visual_coverage_observations: Tuple[FrozenMapping, ...] = ()
    visual_coverage_determinate_count: int = 0
    visual_coverage_pending_request: Optional[FrozenMapping] = None
    visual_coverage_extra_position_used: bool = False
    visual_source_status: str = "available"
    visual_coverage_disposition: str = "inactive"
    landmark_belief_snapshot_id: Optional[str] = None
    landmark_belief_objective_id: Optional[str] = None
    landmark_belief_route_version: Optional[int] = None
    landmark_belief_spatial_revision: Optional[int] = None
    landmark_beliefs: Tuple[FrozenMapping, ...] = ()
    terminal_proposal_id: Optional[str] = None
    grounding_status: str = "unresolved"
    progress_status: str = "not_started"
    todo_progress_status: str = "not_proposed"
    last_todo_proposal_id: Optional[str] = None
    todo_evidence_ids: Tuple[str, ...] = ()
    pending_todo_proposal: Tuple[FrozenMapping, ...] = ()
    pending_todo_expected_status: Optional[str] = None
    recovery_phase: RecoveryPhase = RecoveryPhase.INACTIVE
    recovery_attempt_count: int = 0
    last_recovery_attempt_evidence_count: int = 0
    active_recovery_evidence_id: Optional[str] = None
    active_hypothesis_id: Optional[str] = None
    active_authority_id: Optional[str] = None
    recovery_answer_evidence_ids: Tuple[str, ...] = ()
    pending_command: Optional[NavigationCommand] = None
    pending_command_dispatched: bool = False
    last_outcome: Optional[ActionOutcome] = None
    command_sequence: int = 0
    terminal_state: TerminalTransactionState = field(
        default_factory=TerminalTransactionState
    )

    def todo_list(self) -> List[Dict[str, Any]]:
        return [thaw_value(item) for item in self.todos]

    @property
    def recovery_status(self) -> str:
        if self.recovery_phase is RecoveryPhase.GROUNDING:
            return "replacement_confirmed"
        return self.recovery_phase.value
