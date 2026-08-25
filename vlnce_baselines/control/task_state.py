import copy
import re
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from .contracts import (
    ActionOutcome,
    BlockedNavigationTarget,
    ExecutableObjective,
    FrozenMapping,
    NavigationCommand,
    NavigationRuntimeState,
    RecoveryPhase,
    TerminalSnapshot,
    TerminalTransactionState,
    freeze_value,
    thaw_value,
)
from .state_model import CanonicalTaskState
from .state_reducers import (
    ActionStateReducer,
    EpisodeStateReducer,
    NavigationStateReducer,
    RecoveryStateReducer,
    TerminalStateReducer,
    TodoStateReducer,
)


class CanonicalTaskStateStore:
    """Single owner for task semantics shared by recovery and navigation."""

    def __init__(self) -> None:
        self._state: Optional[CanonicalTaskState] = None

    @property
    def initialized(self) -> bool:
        return self._state is not None

    @property
    def state(self) -> CanonicalTaskState:
        if self._state is None:
            raise RuntimeError("canonical task state is not initialized")
        return self._state

    def start_episode(self, episode_id: str, instruction: str) -> CanonicalTaskState:
        episode_id = str(episode_id)
        instruction = str(instruction)
        self._state = CanonicalTaskState(
            episode_id=episode_id,
            objective_id=f"objective:{episode_id}:0",
            instruction=instruction,
            todos=(),
        )
        return self._state

    def _require_no_pending_command(self) -> None:
        if self.state.pending_command is not None:
            raise RuntimeError(
                "canonical state has a pending command awaiting outcome"
            )

    def install_todos(self, todos: List[Dict[str, Any]]) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        self._state = TodoStateReducer.reduce(
            state,
            todos=tuple(freeze_value(item) for item in todos),
            todos_installed=True,
            pending_todo_proposal=(),
            pending_todo_expected_status=None,
        )
        return self._state

    def clear_todos(self) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        self._state = TodoStateReducer.reduce(
            state,
            todos=(),
            todos_installed=False,
            pending_todo_proposal=(),
            pending_todo_expected_status=None,
        )
        return self._state

    def update_terminal_state(self, **changes: Any) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        allowed = set(TerminalTransactionState.__dataclass_fields__)
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(
                f"unknown terminal state fields: {sorted(unknown)}"
            )
        normalized = {
            key: freeze_value(value) for key, value in changes.items()
        }
        if "blocked_target_cells" in normalized:
            normalized["blocked_target_cells"] = tuple(
                sorted(
                    (
                        (int(cell.row), int(cell.column))
                        if hasattr(cell, "row") and hasattr(cell, "column")
                        else (int(cell[0]), int(cell[1]))
                    )
                    for cell in normalized["blocked_target_cells"]
                )
            )
        terminal_state = replace(state.terminal_state, **normalized)
        self._state = TerminalStateReducer.reduce(
            state,
            terminal_state=terminal_state,
        )
        return self._state

    def install_terminal_proposal(
        self,
        *,
        proposal_id: str,
        evidence_ids: Tuple[str, ...],
        authority_id: str,
        goal_region_label: str,
        stop_bbox: Any,
    ) -> CanonicalTaskState:
        return self._install_terminal_proposal_snapshot(
            proposal_id=proposal_id,
            evidence_ids=evidence_ids,
            authority_id=authority_id,
            goal_region_label=goal_region_label,
            stop_bbox=stop_bbox,
            require_evidence=True,
        )

    def install_observed_terminal_proposal(
        self,
        *,
        proposal_id: str,
        evidence_ids: Tuple[str, ...],
        authority_id: str,
        goal_region_label: str,
        stop_bbox: Any,
    ) -> CanonicalTaskState:
        """Bind an observe-only STOP without granting grounding authority."""
        return self._install_terminal_proposal_snapshot(
            proposal_id=proposal_id,
            evidence_ids=evidence_ids,
            authority_id=authority_id,
            goal_region_label=goal_region_label,
            stop_bbox=stop_bbox,
            require_evidence=False,
        )

    def _install_terminal_proposal_snapshot(
        self,
        *,
        proposal_id: str,
        evidence_ids: Tuple[str, ...],
        authority_id: str,
        goal_region_label: str,
        stop_bbox: Any,
        require_evidence: bool,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        proposal_id = str(proposal_id or "").strip()
        authority_id = str(authority_id or "").strip()
        goal_region_label = str(goal_region_label or "").strip()
        evidence_ids = tuple(str(item).strip() for item in evidence_ids)
        if (
            not proposal_id
            or not authority_id
            or not goal_region_label
            or (require_evidence and not evidence_ids)
            or any(not item for item in evidence_ids)
        ):
            raise ValueError(
                "terminal proposal requires proposal, evidence, authority, and region"
            )
        snapshot = TerminalSnapshot.create(
            proposal_id=proposal_id,
            evidence_ids=evidence_ids,
            authority_id=authority_id,
            objective_id=state.objective_id,
            route_version=state.route_version,
            state_version=state.state_version,
            goal_region_label=goal_region_label,
            stop_bbox=stop_bbox,
        )
        terminal_state = replace(
            state.terminal_state,
            goal_region_label=goal_region_label,
            stop_bbox=snapshot.stop_bbox,
            snapshot=snapshot,
        )
        self._state = TerminalStateReducer.reduce(
            state,
            terminal_proposal_id=proposal_id,
            terminal_state=terminal_state,
        )
        return self._state

    def clear_terminal_state(self) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        self._state = TerminalStateReducer.reduce(
            state,
            terminal_state=TerminalTransactionState(),
            terminal_proposal_id=None,
        )
        return self._state

    def set_navigation_target(
        self,
        target: Optional[Tuple[int, int]],
        *,
        expected_route_version: int,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        if int(expected_route_version) != state.route_version:
            raise RuntimeError(
                "stale route version: "
                f"expected {expected_route_version}, current "
                f"{state.route_version}"
            )
        normalized = None
        if target is not None:
            if len(target) != 2:
                raise ValueError("navigation target must contain map x and y")
            normalized = (int(target[0]), int(target[1]))
            if normalized[0] < 0 or normalized[1] < 0:
                raise ValueError("navigation target must be nonnegative")
            blocked_cells = {
                item.target_xy
                for item in state.blocked_navigation_targets
                if item.spatial_revision == state.spatial_revision
            }
            if normalized in blocked_cells:
                raise RuntimeError(
                    "blocked target requires an explicit spatial revision"
                )
        self._state = NavigationStateReducer.reduce(
            state,
            navigation_target=normalized,
        )
        return self._state

    def commit_navigation_runtime(
        self, runtime: NavigationRuntimeState
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        if runtime.route_version != state.route_version:
            raise RuntimeError("navigation runtime route version is stale")
        self._state = NavigationStateReducer.reduce(
            state,
            navigation_runtime=runtime,
        )
        return self._state

    def commit_navigation_transition(
        self,
        runtime: NavigationRuntimeState,
        *,
        target: Optional[Tuple[int, int]],
        blocked_target: Optional[Tuple[int, int]] = None,
        blocked_reason: Optional[str] = None,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        if runtime.route_version != state.route_version:
            raise RuntimeError("navigation runtime route version is stale")
        normalized_target = (
            None
            if target is None
            else (int(target[0]), int(target[1]))
        )
        if normalized_target is not None and min(normalized_target) < 0:
            raise ValueError("navigation target must be nonnegative")
        blocked = state.blocked_navigation_targets
        if blocked_target is not None:
            normalized_blocked = (
                int(blocked_target[0]), int(blocked_target[1])
            )
            reason = str(blocked_reason or "").strip()
            if min(normalized_blocked) < 0 or not reason:
                raise ValueError(
                    "blocked target requires a valid cell and reason"
                )
            blocked = tuple(sorted((
                *(
                    item
                    for item in blocked
                    if not (
                        item.target_xy == normalized_blocked
                        and item.spatial_revision == state.spatial_revision
                    )
                ),
                BlockedNavigationTarget(
                    target_xy=normalized_blocked,
                    spatial_revision=state.spatial_revision,
                    reason=reason,
                ),
            )))
        blocked_cells = {
            item.target_xy
            for item in blocked
            if item.spatial_revision == state.spatial_revision
        }
        if normalized_target in blocked_cells:
            raise RuntimeError(
                "blocked target requires an explicit spatial revision"
            )
        self._state = NavigationStateReducer.reduce(
            state,
            navigation_runtime=runtime,
            navigation_target=normalized_target,
            blocked_navigation_targets=blocked,
        )
        return self._state

    def mark_navigation_target_blocked(
        self,
        target: Tuple[int, int],
        *,
        reason: str,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        normalized = (int(target[0]), int(target[1]))
        reason = str(reason).strip()
        if min(normalized) < 0 or not reason:
            raise ValueError("blocked target requires a valid cell and reason")
        retained = tuple(
            item
            for item in state.blocked_navigation_targets
            if not (
                item.target_xy == normalized
                and item.spatial_revision == state.spatial_revision
            )
        )
        blocked = tuple(sorted((
            *retained,
            BlockedNavigationTarget(
                target_xy=normalized,
                spatial_revision=state.spatial_revision,
                reason=reason,
            ),
        )))
        self._state = NavigationStateReducer.reduce(
            state,
            navigation_target=(
                None if state.navigation_target == normalized
                else state.navigation_target
            ),
            blocked_navigation_targets=blocked,
        )
        return self._state

    def record_spatial_revision(self, obstacle_signature: str):
        self._require_no_pending_command()
        state = self.state
        signature = str(obstacle_signature).strip()
        if not signature:
            raise ValueError("spatial revision requires an obstacle signature")
        if signature == state.obstacle_signature:
            return state
        self._state = NavigationStateReducer.reduce(
            state,
            obstacle_signature=signature,
            spatial_revision=state.spatial_revision + 1,
        )
        return self._state

    def blocked_cells_for_current_revision(self):
        state = self.state
        return tuple(
            item.target_xy
            for item in state.blocked_navigation_targets
            if item.spatial_revision == state.spatial_revision
        )

    def ground_executable_objective(
        self,
        *,
        expected_objective_id: str,
        expected_route_version: int,
        target_entity_id: str,
        target_instance_id: str,
        goal_region_label: str,
        target_footprint: Tuple[Tuple[int, int], ...],
        grounding_evidence_ids: Tuple[str, ...],
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        if str(expected_objective_id) != state.objective_id:
            raise RuntimeError("stale objective grounding")
        if int(expected_route_version) != state.route_version:
            raise RuntimeError("stale route grounding")
        if state.executable_objective is None:
            raise RuntimeError("no executable objective is available")
        footprint = tuple(
            sorted(
                {(int(row), int(column)) for row, column in target_footprint}
            )
        )
        evidence_ids = tuple(str(item) for item in grounding_evidence_ids)
        values = {
            "target_entity_id": str(target_entity_id).strip(),
            "target_instance_id": str(target_instance_id).strip(),
            "goal_region_label": str(goal_region_label).strip(),
        }
        if (
            not footprint
            or not evidence_ids
            or any(not value for value in values.values())
        ):
            raise ValueError(
                "grounded objective requires identity, footprint, and evidence"
            )
        objective = replace(
            state.executable_objective,
            target_footprint=footprint,
            grounding_evidence_ids=evidence_ids,
            **values,
        )
        self._state = NavigationStateReducer.reduce(
            state,
            executable_objective=objective,
            grounding_status="grounded",
        )
        return self._state

    def preview_todo_updates(
        self,
        updates: Any,
        *,
        enforce_order: bool,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], int]:
        state = self.state
        todos = self.planning_todo_list()
        rejections: List[Dict[str, Any]] = []
        if not isinstance(updates, list):
            return todos, rejections, state.state_version
        completed_before = [item.get("status") == "completed" for item in todos]
        for update in updates:
            if not isinstance(update, dict):
                continue
            index = update.get("index")
            if not isinstance(index, int) or not 0 <= index < len(todos):
                continue
            if update.get("status") == "completed" and str(update.get("result", "")).strip():
                if enforce_order and index > 0 and not completed_before[index - 1]:
                    rejections.append({
                        "index": index,
                        "reason": "immediate_predecessor_not_previously_completed",
                        "predecessor_index": index - 1,
                    })
                    continue
                todos[index]["status"] = "completed"
                todos[index]["result"] = str(update["result"])
            elif update.get("status") == "pending":
                if state.todos[index].get("status") == "completed":
                    rejections.append({
                        "index": index,
                        "reason": "trusted_progress_no_rollback",
                    })
                    todos[index] = thaw_value(state.todos[index])
                else:
                    todos[index]["status"] = "pending"
        return todos, rejections, state.state_version

    def planning_todo_list(self) -> List[Dict[str, Any]]:
        source = self.state.pending_todo_proposal or self.state.todos
        return [thaw_value(item) for item in source]

    def commit_todos(
        self,
        todos: List[Dict[str, Any]],
        *,
        expected_state_version: int,
        authorized: bool,
        proposal_id: str,
        expected_outcome: Dict[str, Any],
        evidence_ids: Tuple[str, ...] = (),
    ) -> CanonicalTaskState:
        state = self.state
        self._require_no_pending_command()
        if not authorized:
            raise PermissionError("decision state transition was not authorized")
        if expected_state_version != state.state_version:
            raise RuntimeError(
                "stale decision state version: "
                f"expected {expected_state_version}, current {state.state_version}"
            )
        proposal_id = str(proposal_id).strip()
        if not proposal_id or not isinstance(expected_outcome, dict):
            raise ValueError(
                "TODO transition requires a typed action proposal binding"
            )
        if not str(expected_outcome.get("status", "")).strip():
            raise ValueError("TODO proposal must declare an expected outcome")
        self._state = TodoStateReducer.reduce(
            state,
            pending_todo_proposal=tuple(freeze_value(item) for item in todos),
            pending_todo_expected_status=str(expected_outcome["status"]).strip(),
            todo_progress_status="proposed",
            last_todo_proposal_id=proposal_id,
            todo_evidence_ids=tuple(str(item) for item in evidence_ids),
        )
        return self._state

    def ground_todo_proposal(
        self,
        *,
        proposal_id: str,
        semantic_evidence_ids: Tuple[str, ...],
        outcome_status: str,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        evidence_ids = tuple(str(item).strip() for item in semantic_evidence_ids)
        if str(proposal_id).strip() != state.last_todo_proposal_id:
            raise RuntimeError("TODO grounding does not match pending proposal")
        if not state.pending_todo_proposal:
            raise RuntimeError("no TODO proposal is awaiting semantic evidence")
        if str(outcome_status).strip() != state.pending_todo_expected_status:
            raise RuntimeError("TODO grounding outcome does not match proposal")
        if not evidence_ids or any(not item for item in evidence_ids):
            raise ValueError("TODO grounding requires semantic evidence")
        if not set(state.todo_evidence_ids).issubset(set(evidence_ids)):
            raise RuntimeError("TODO grounding is missing proposal evidence")
        self._state = TodoStateReducer.reduce(
            state,
            todos=state.pending_todo_proposal,
            pending_todo_proposal=(),
            pending_todo_expected_status=None,
            todo_progress_status="grounded",
            todo_evidence_ids=evidence_ids,
        )
        return self._state

    def ground_todo_with_terminal_authority(
        self,
        *,
        terminal_proposal_id: str,
        terminal_evidence_ids: Tuple[str, ...],
        authority_id: str,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        if not state.pending_todo_proposal:
            return state
        proposal_id = str(terminal_proposal_id).strip()
        authority_id = str(authority_id).strip()
        evidence_ids = tuple(
            str(item).strip() for item in terminal_evidence_ids
        )
        todos = [thaw_value(item) for item in state.pending_todo_proposal]
        if any(item.get("status") != "completed" for item in todos[:-1]):
            raise RuntimeError(
                "terminal authority cannot skip an incomplete prior TODO"
            )
        if todos[-1].get("status") != "completed":
            todos[-1]["status"] = "completed"
            todos[-1]["result"] = (
                "evidence-supported terminal authority"
            )
        if (
            not proposal_id
            or not authority_id
            or not evidence_ids
            or any(not item for item in evidence_ids)
        ):
            raise ValueError(
                "terminal TODO grounding requires proposal, evidence, and authority"
            )
        bound_evidence = tuple(dict.fromkeys((
            *state.todo_evidence_ids,
            *evidence_ids,
            f"terminal-proposal:{proposal_id}",
            authority_id,
        )))
        self._state = TodoStateReducer.reduce(
            state,
            todos=tuple(freeze_value(item) for item in todos),
            pending_todo_proposal=(),
            pending_todo_expected_status=None,
            todo_progress_status="grounded",
            todo_evidence_ids=bound_evidence,
        )
        return self._state

    def replace_objective(
        self,
        unreliable_landmark: str,
        replacement_landmark: str,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        unreliable_landmark = str(unreliable_landmark).strip()
        replacement_landmark = str(replacement_landmark).strip()
        if not unreliable_landmark or not replacement_landmark:
            raise ValueError("objective replacement labels must be non-empty")
        pattern = re.compile(re.escape(unreliable_landmark), re.IGNORECASE)
        instruction, instruction_count = pattern.subn(
            replacement_landmark, state.instruction
        )
        todos = state.todo_list()
        todo_count = 0
        for item in todos:
            content, count = pattern.subn(
                replacement_landmark, str(item.get("content", ""))
            )
            item["content"] = content
            if count:
                item["status"] = "pending"
                item["result"] = ""
            todo_count += count
        if instruction_count < 1 or todo_count < 1:
            raise ValueError(
                "confirmed clarification must replace the unreliable landmark "
                "in both instruction and TODO state"
            )
        route_version = state.route_version + 1
        self._state = EpisodeStateReducer.reduce(
            state,
            objective_id=f"objective:{state.episode_id}:{route_version}",
            instruction=instruction,
            todos=tuple(freeze_value(item) for item in todos),
            route_version=route_version,
            executable_objective=ExecutableObjective(
                target_label=replacement_landmark,
            ),
            navigation_target=None,
            navigation_runtime=NavigationRuntimeState(
                route_version=route_version
            ),
            blocked_navigation_targets=(),
            terminal_proposal_id=None,
            terminal_state=TerminalTransactionState(),
            grounding_status="unresolved",
            progress_status="not_started",
            todo_progress_status="not_proposed",
            last_todo_proposal_id=None,
            todo_evidence_ids=(),
            pending_todo_proposal=(),
            pending_todo_expected_status=None,
            last_outcome=None,
            active_recovery_evidence_id=None,
            active_hypothesis_id=None,
            active_authority_id=None,
            recovery_answer_evidence_ids=(),
            recovery_phase=RecoveryPhase.GROUNDING,
        )
        return self._state

    def transition_recovery(
        self,
        next_phase: RecoveryPhase,
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        next_phase = RecoveryPhase(next_phase)
        legal = {
            RecoveryPhase.INACTIVE: {RecoveryPhase.DETECTED},
            RecoveryPhase.DETECTED: {
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.HYPOTHESIS_ACTIVE,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.EVIDENCE_PENDING: {
                RecoveryPhase.HYPOTHESIS_ACTIVE,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.HYPOTHESIS_ACTIVE: {
                RecoveryPhase.AUTHORIZED,
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.AUTHORIZED: {
                RecoveryPhase.ANSWER_RECEIVED,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.ANSWER_RECEIVED: {
                RecoveryPhase.GROUNDING,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.GROUNDING: {
                RecoveryPhase.ACTING,
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.ACTING: {
                RecoveryPhase.TERMINAL_CANDIDATE,
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.TERMINAL_CANDIDATE: {
                RecoveryPhase.COMPLETED,
                RecoveryPhase.ACTING,
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.FAILED,
            },
            RecoveryPhase.FAILED: {
                RecoveryPhase.DETECTED,
                RecoveryPhase.EVIDENCE_PENDING,
                RecoveryPhase.HYPOTHESIS_ACTIVE,
            },
            RecoveryPhase.COMPLETED: set(),
        }
        if next_phase not in legal[state.recovery_phase]:
            raise ValueError(
                "illegal recovery transition: "
                f"{state.recovery_phase.value} -> {next_phase.value}"
            )
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_phase=next_phase,
        )
        return self._state

    def mark_recovery_attempt(self, evidence_count: int) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        evidence_count = int(evidence_count)
        if state.recovery_phase is not RecoveryPhase.HYPOTHESIS_ACTIVE:
            raise RuntimeError(
                "recovery attempt requires an active hypothesis"
            )
        if evidence_count <= state.last_recovery_attempt_evidence_count:
            raise RuntimeError(
                "recovery retry requires newly accumulated evidence"
            )
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_attempt_count=state.recovery_attempt_count + 1,
            last_recovery_attempt_evidence_count=evidence_count,
        )
        return self._state

    def register_recovery_evidence(
        self,
        *,
        evidence_count: int,
        aggregate_evidence_id: Optional[str],
        hypothesis_id: Optional[str],
    ) -> Tuple[CanonicalTaskState, bool]:
        self._require_no_pending_command()
        state = self.state
        evidence_count = int(evidence_count)
        if evidence_count <= state.last_recovery_attempt_evidence_count:
            return state, False
        evidence_id = str(aggregate_evidence_id or "").strip() or None
        hypothesis = str(hypothesis_id or "").strip() or None
        if evidence_id is None or hypothesis is None:
            next_phase = RecoveryPhase.EVIDENCE_PENDING
        else:
            next_phase = RecoveryPhase.HYPOTHESIS_ACTIVE
        if state.recovery_phase not in {
            RecoveryPhase.INACTIVE,
            RecoveryPhase.DETECTED,
            RecoveryPhase.EVIDENCE_PENDING,
            RecoveryPhase.FAILED,
            RecoveryPhase.HYPOTHESIS_ACTIVE,
        }:
            return state, False
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_phase=next_phase,
            active_recovery_evidence_id=evidence_id,
            active_hypothesis_id=hypothesis,
            active_authority_id=None,
            recovery_answer_evidence_ids=(),
            recovery_attempt_count=(
                state.recovery_attempt_count + (1 if hypothesis else 0)
            ),
            last_recovery_attempt_evidence_count=(
                evidence_count if hypothesis else state.last_recovery_attempt_evidence_count
            ),
        )
        return self._state, bool(hypothesis)

    def record_recovery_authority(self, authority_id: str) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        authority_id = str(authority_id).strip()
        if state.recovery_phase is not RecoveryPhase.HYPOTHESIS_ACTIVE:
            raise RuntimeError("recovery authority requires an active hypothesis")
        if not authority_id:
            raise ValueError("recovery authority id is required")
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_phase=RecoveryPhase.AUTHORIZED,
            active_authority_id=authority_id,
        )
        return self._state

    def record_recovery_answer(
        self, evidence_ids: Tuple[str, ...]
    ) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        evidence_ids = tuple(str(item).strip() for item in evidence_ids)
        if state.recovery_phase is not RecoveryPhase.AUTHORIZED:
            raise RuntimeError("recovery answer requires authority")
        if not evidence_ids or any(not item for item in evidence_ids):
            raise ValueError("recovery answer requires evidence")
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_phase=RecoveryPhase.ANSWER_RECEIVED,
            recovery_answer_evidence_ids=evidence_ids,
        )
        return self._state

    def record_recovery_failure(self, *, retryable: bool) -> CanonicalTaskState:
        self._require_no_pending_command()
        state = self.state
        self._state = RecoveryStateReducer.reduce(
            state,
            recovery_phase=(
                RecoveryPhase.EVIDENCE_PENDING if retryable else RecoveryPhase.FAILED
            ),
            active_authority_id=None,
        )
        return self._state

    def prepare_command(
        self,
        *,
        action: int,
        expected_outcome: str,
    ) -> NavigationCommand:
        expected_outcome = str(expected_outcome).strip()
        if not expected_outcome:
            raise ValueError("command expected_outcome must be declared")
        state = self.state
        if state.pending_command is not None:
            detail = (
                "outcome" if state.pending_command_dispatched
                else "unresolved command"
            )
            raise RuntimeError(f"canonical state has an {detail}")
        recovery_phase = state.recovery_phase
        if recovery_phase is RecoveryPhase.GROUNDING:
            recovery_phase = RecoveryPhase.ACTING
        if action == 0 and recovery_phase is RecoveryPhase.ACTING:
            recovery_phase = RecoveryPhase.TERMINAL_CANDIDATE
        terminal_snapshot = state.terminal_state.snapshot
        if int(action) == 0 and terminal_snapshot is None:
            raise RuntimeError("STOP command requires a terminal proposal snapshot")
        command_state_version = state.state_version + 1
        command = NavigationCommand(
            command_id=(
                f"command:{state.episode_id}:{state.command_sequence + 1}"
            ),
            action=int(action),
            objective_id=state.objective_id,
            state_version=command_state_version,
            route_version=state.route_version,
            expected_outcome=expected_outcome,
            terminal_proposal_id=(
                terminal_snapshot.proposal_id if int(action) == 0 else None
            ),
            terminal_snapshot_digest=(
                terminal_snapshot.digest if int(action) == 0 else None
            ),
        )
        self._state = ActionStateReducer.reduce(
            state,
            recovery_phase=recovery_phase,
            pending_command=command,
            pending_command_dispatched=False,
            command_sequence=state.command_sequence + 1,
        )
        return command

    def authorize_command(
        self,
        command: NavigationCommand,
        *,
        authorized: bool,
    ) -> CanonicalTaskState:
        state = self.state
        if not authorized:
            raise PermissionError("command dispatch was not authorized")
        if state.pending_command != command:
            raise RuntimeError("command is not the canonical pending command")
        if state.pending_command_dispatched:
            raise RuntimeError("command was already dispatched")
        if (
            command.objective_id != state.objective_id
            or command.state_version != state.state_version
            or command.route_version != state.route_version
        ):
            raise RuntimeError("stale command state binding")
        self._state = ActionStateReducer.reduce(
            state,
            pending_command_dispatched=True,
        )
        return self._state

    def record_command_outcome(
        self,
        command: NavigationCommand,
        *,
        status: str,
        observations: Dict[str, Any],
    ) -> CanonicalTaskState:
        state = self.state
        if state.pending_command is None:
            if (
                state.last_outcome is not None
                and state.last_outcome.command_id == command.command_id
            ):
                raise RuntimeError("command outcome was already resolved")
            raise RuntimeError("no command is awaiting an outcome")
        if state.pending_command != command:
            raise RuntimeError("outcome does not match the pending command")
        if not state.pending_command_dispatched:
            raise RuntimeError("command was not dispatched")
        status = str(status).strip()
        if not status:
            raise ValueError("command outcome status must be declared")
        observations = copy.deepcopy(dict(observations))
        if observations.get("translated") is True:
            progress_status = "advanced"
        elif (
            observations.get("blocked") is True
            or observations.get("collision") is True
        ):
            progress_status = "blocked"
        elif command.action == 0 and observations.get("done") is True:
            progress_status = "terminal"
        else:
            progress_status = "observed"
        recovery_phase = state.recovery_phase
        if (
            command.action == 0
            and status == "matched"
            and observations.get("done") is True
            and recovery_phase is RecoveryPhase.TERMINAL_CANDIDATE
        ):
            recovery_phase = RecoveryPhase.COMPLETED
        self._state = ActionStateReducer.reduce(
            state,
            pending_command=None,
            pending_command_dispatched=False,
            last_outcome=ActionOutcome(
                command_id=command.command_id,
                status=status,
                observations=freeze_value(observations),
                objective_id=command.objective_id,
                command_state_version=command.state_version,
                route_version=command.route_version,
                expected_outcome=command.expected_outcome,
                terminal_proposal_id=command.terminal_proposal_id,
                terminal_snapshot_digest=command.terminal_snapshot_digest,
            ),
            progress_status=progress_status,
            recovery_phase=recovery_phase,
        )
        return self._state
