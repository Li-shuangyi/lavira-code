from typing import Any, Callable, Dict, List, Optional, Tuple

from vlnce_baselines.control.contracts import (
    NavigationCommand,
    TerminalOccupancyStatus,
)
from vlnce_baselines.control.task_state import CanonicalTaskStateStore
from vlnce_baselines.control.spatial_semantics import SpatialSemanticsKernel

from .action_transaction_workflow import ActionTransactionWorkflow
from .terminal_navigation_workflow import TerminalNavigationWorkflow


class RecoveryExecutionWorkflow:
    """L2 boundary for canonical recovery state and environment actions."""

    def __init__(
        self,
        state_store: Optional[CanonicalTaskStateStore] = None,
    ) -> None:
        self._state_store = state_store or CanonicalTaskStateStore()
        self._actions = ActionTransactionWorkflow(self._state_store)
        self._navigation = TerminalNavigationWorkflow()

    @property
    def initialized(self):
        return self._state_store.initialized

    @property
    def state(self):
        return self._state_store.state

    def start_episode(self, episode_id: str, instruction: str):
        return self._state_store.start_episode(episode_id, instruction)

    def start_visual_coverage(self, **kwargs):
        return self._state_store.start_visual_coverage(**kwargs)

    def record_visual_coverage_observation(self, **kwargs):
        return self._state_store.record_visual_coverage_observation(**kwargs)

    def complete_visual_coverage(self):
        return self._state_store.complete_visual_coverage()

    def set_visual_observation_request(self, request):
        return self._state_store.set_visual_observation_request(request)

    def mark_visual_extra_position_used(self):
        return self._state_store.mark_visual_extra_position_used()

    def commit_landmark_beliefs(self, belief_set):
        return self._state_store.commit_landmark_beliefs(belief_set)

    def reset_navigation_route(self):
        state = self._state_store.state
        directive = self._navigation.reset_route(
            state.navigation_runtime, state.route_version
        )
        if directive.state != state.navigation_runtime:
            self._state_store.commit_navigation_transition(
                directive.state, target=None
            )
        return directive

    def await_navigation_target(self):
        state = self._state_store.state
        runtime = self._navigation.await_target(state.navigation_runtime)
        self._state_store.commit_navigation_runtime(runtime)
        return runtime

    def set_runtime_navigation_target(
        self, target, *, step: int, terminal: bool
    ):
        directive = self._navigation.set_target(
            self._state_store.state.navigation_runtime,
            target,
            step=step,
            terminal=terminal,
        )
        self._state_store.commit_navigation_transition(
            directive.state, target=directive.target_xy
        )
        return directive

    def clear_navigation_target(self, *, reason: str):
        directive = self._navigation.clear_target(
            self._state_store.state.navigation_runtime,
            reason=reason,
        )
        self._state_store.commit_navigation_transition(
            directive.state, target=None
        )
        return directive

    def record_navigation_translation(self, agent_cell):
        state = self._state_store.state
        runtime = self._navigation.record_translation(
            state.navigation_runtime, agent_cell
        )
        if runtime != state.navigation_runtime:
            self._state_store.commit_navigation_runtime(runtime)
        return runtime

    def navigation_replan_reason(
        self, *, consecutive_low_displacement: int, collision_threshold: int
    ):
        return self._navigation.replan_reason(
            self._state_store.state.navigation_runtime,
            consecutive_low_displacement=consecutive_low_displacement,
            collision_threshold=collision_threshold,
        )

    def navigation_timed_out(self, *, step: int, max_steps: int):
        return self._navigation.should_timeout(
            self._state_store.state.navigation_runtime,
            step=step,
            max_steps=max_steps,
        )

    def replan_terminal_navigation(
        self,
        *,
        blocked_target_xy,
        replacement_target_xy,
        step: int,
        reason: str,
    ):
        directive = self._navigation.replan(
            self._state_store.state.navigation_runtime,
            blocked_target_xy=blocked_target_xy,
            replacement_target_xy=replacement_target_xy,
            step=step,
            reason=reason,
        )
        self._state_store.commit_navigation_transition(
            directive.state,
            target=directive.target_xy,
            blocked_target=directive.blocked_target_xy,
            blocked_reason=directive.reason,
        )
        return directive

    def navigation_arrival(
        self, *, target_reached: bool, occupancy_status=None
    ):
        occupancy = (
            None
            if occupancy_status is None
            else TerminalOccupancyStatus.from_mapping(occupancy_status)
        )
        directive = self._navigation.arrival(
            self._state_store.state.navigation_runtime,
            target_reached=target_reached,
            occupancy=occupancy,
        )
        if directive.state != self._state_store.state.navigation_runtime:
            self._state_store.commit_navigation_transition(
                directive.state, target=None
            )
        return directive

    def queue_terminal_stop(self):
        directive = self._navigation.queue_stop(
            self._state_store.state.navigation_runtime
        )
        self._state_store.commit_navigation_transition(
            directive.state, target=None
        )
        return directive

    def install_todos(self, todos: List[Dict[str, Any]]):
        return self._state_store.install_todos(todos)

    def clear_todos(self):
        return self._state_store.clear_todos()

    def preview_todo_updates(self, updates: Any):
        return self._state_store.preview_todo_updates(updates)

    def commit_todos(self, todos: List[Dict[str, Any]], **transaction):
        return self._state_store.commit_todos(todos, **transaction)

    def planning_todo_list(self):
        return self._state_store.planning_todo_list()

    def ground_todo_proposal(self, **grounding):
        return self._state_store.ground_todo_proposal(**grounding)

    def ground_immediate_route_prerequisite_from_arrival(self, **grounding):
        return (
            self._state_store
            .ground_immediate_route_prerequisite_from_arrival(**grounding)
        )

    def ground_todo_with_terminal_authority(self, **grounding):
        return self._state_store.ground_todo_with_terminal_authority(
            **grounding
        )

    def replace_confirmed_objective(self, unreliable: str, replacement: str):
        return self._actions.replace_confirmed_objective(
            unreliable,
            replacement,
        )

    def register_recovery_evidence(
        self,
        *,
        evidence_count: int,
        aggregate_evidence_id: Optional[str],
        hypothesis_id: Optional[str] = None,
    ) -> bool:
        _, should_attempt = self._state_store.register_recovery_evidence(
            evidence_count=evidence_count,
            aggregate_evidence_id=aggregate_evidence_id,
            hypothesis_id=hypothesis_id or aggregate_evidence_id,
        )
        return should_attempt

    def recovery_evidence_is_actionable(
        self, *, episode_detected: bool, evidence_count: int
    ) -> bool:
        if not episode_detected:
            return False
        state = self._state_store.state
        return bool(
            state.recovery_phase.value in {
                "inactive",
                "detected",
                "evidence_pending",
                "failed",
                "hypothesis_active",
            }
            and int(evidence_count)
            > state.last_recovery_attempt_evidence_count
        )

    def execute_recovery_activation(
        self,
        authority_id: str,
        activate: Callable[[], bool],
    ) -> bool:
        try:
            activated = bool(activate())
        except Exception:
            self._state_store.record_recovery_failure(retryable=True)
            raise
        if activated:
            self._state_store.record_recovery_authority(authority_id)
        else:
            self._state_store.record_recovery_failure(retryable=True)
        return activated

    def consume_recovery_answer(
        self,
        evidence_ids: Tuple[str, ...],
        receive_answer: Callable[[], Any],
    ):
        try:
            answer = receive_answer()
        except Exception:
            self._state_store.record_recovery_failure(retryable=False)
            raise
        if answer is None:
            self._state_store.record_recovery_failure(retryable=False)
            return None
        self._state_store.record_recovery_answer(evidence_ids)
        return answer

    def update_terminal_state(self, **changes):
        return self._state_store.update_terminal_state(**changes)

    def clear_terminal_state(self):
        return self._state_store.clear_terminal_state()

    def install_terminal_proposal(self, **proposal):
        return self._state_store.install_terminal_proposal(**proposal)

    def install_observed_terminal_proposal(self, **proposal):
        return self._state_store.install_observed_terminal_proposal(
            **proposal
        )

    def set_navigation_target(
        self,
        target: Optional[Tuple[int, int]],
        *,
        expected_route_version: int,
    ):
        return self._state_store.set_navigation_target(
            target,
            expected_route_version=expected_route_version,
        )

    def mark_navigation_target_blocked(self, target, *, reason):
        return self._state_store.mark_navigation_target_blocked(
            target, reason=reason
        )

    def record_spatial_revision(self, obstacle_signature):
        return self._state_store.record_spatial_revision(obstacle_signature)

    def blocked_cells_for_current_revision(self):
        return self._state_store.blocked_cells_for_current_revision()

    def ground_executable_objective(self, **grounding):
        return self._state_store.ground_executable_objective(**grounding)

    def pose_to_grid_cell(self, pose, *, map_resolution_cm, map_shape):
        return SpatialSemanticsKernel.pose_to_grid_cell(
            pose,
            map_resolution_cm=map_resolution_cm,
            map_shape=map_shape,
        )

    def translation_observed(self, sensor_pose):
        return SpatialSemanticsKernel.translation_observed(sensor_pose)

    def metric_distance_to_cells(self, distance_m, *, map_resolution_cm):
        return SpatialSemanticsKernel.agent_radius_cells(
            distance_m,
            map_resolution_cm=map_resolution_cm,
        )

    def navigation_target_reached(
        self,
        agent_cell,
        target_cell,
        *,
        precision_navigation,
        normal_threshold_cells,
    ):
        return SpatialSemanticsKernel.navigation_target_reached(
            agent_cell,
            target_cell,
            precision_navigation=precision_navigation,
            normal_threshold_cells=normal_threshold_cells,
        )

    def prepare_command(self, *, action: int, expected_outcome: str):
        return self._actions.prepare_command(
            action=action,
            expected_outcome=expected_outcome,
        )

    def dispatch(
        self,
        command: NavigationCommand,
        dispatch_action: Callable[[int], Any],
        *,
        authorized: bool = True,
    ):
        return self._actions.dispatch(
            command,
            dispatch_action,
            authorized=authorized,
        )

    def record_outcome(
        self,
        command: NavigationCommand,
        *,
        status: str,
        observations: Dict[str, Any],
    ):
        return self._actions.record_outcome(
            command,
            status=status,
            observations=observations,
        )

    def execute_action(self, command, dispatch_action, *, normalize_outcome):
        return self._actions.execute(
            command,
            dispatch_action,
            normalize_outcome=normalize_outcome,
        )
