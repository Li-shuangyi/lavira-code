from dataclasses import replace
from typing import Optional, Tuple

from vlnce_baselines.control.contracts import (
    GridCell,
    NavigationDirective,
    NavigationDirectiveKind,
    NavigationPhase,
    NavigationRuntimeState,
    TerminalOccupancyStatus,
)


class TerminalNavigationWorkflow:
    """Own navigation phase transitions; L3 only executes directives."""

    @staticmethod
    def start(route_version: int) -> NavigationRuntimeState:
        return NavigationRuntimeState(route_version=int(route_version))

    @staticmethod
    def reset_route(
        state: NavigationRuntimeState, route_version: int
    ) -> NavigationDirective:
        route_version = int(route_version)
        if state.route_version == route_version:
            return NavigationDirective(
                NavigationDirectiveKind.KEEP_NAVIGATING,
                state,
                reason="route_unchanged",
            )
        return NavigationDirective(
            NavigationDirectiveKind.RESET_ROUTE,
            NavigationRuntimeState(route_version=route_version),
            reason="route_version_changed",
        )

    @staticmethod
    def await_target(state: NavigationRuntimeState) -> NavigationRuntimeState:
        return replace(
            state,
            phase=NavigationPhase.TARGET_SELECTION,
            target_set_step=None,
            translation_cells=(),
        )

    @staticmethod
    def clear_target(
        state: NavigationRuntimeState, *, reason: str
    ) -> NavigationDirective:
        return NavigationDirective(
            NavigationDirectiveKind.CLEAR_TARGET,
            replace(
                state,
                phase=NavigationPhase.PANORAMA,
                target_set_step=None,
                translation_cells=(),
            ),
            reason=str(reason),
        )

    @staticmethod
    def set_target(
        state: NavigationRuntimeState,
        target_xy: GridCell,
        *,
        step: int,
        terminal: bool,
    ) -> NavigationDirective:
        target = (int(target_xy[0]), int(target_xy[1]))
        next_state = replace(
            state,
            phase=(
                NavigationPhase.TERMINAL_NAVIGATING
                if terminal
                else NavigationPhase.NAVIGATING
            ),
            target_set_step=int(step),
            translation_cells=(),
        )
        return NavigationDirective(
            NavigationDirectiveKind.SET_TARGET,
            next_state,
            target_xy=target,
            reason="terminal_target" if terminal else "visual_target",
        )

    @staticmethod
    def record_translation(
        state: NavigationRuntimeState, agent_cell: GridCell
    ) -> NavigationRuntimeState:
        if state.phase not in {
            NavigationPhase.NAVIGATING,
            NavigationPhase.TERMINAL_NAVIGATING,
        }:
            return state
        cells = (*state.translation_cells, tuple(map(int, agent_cell)))[-4:]
        return replace(state, translation_cells=cells)

    @staticmethod
    def _two_cell_cycle(cells: Tuple[GridCell, ...]) -> bool:
        if len(cells) < 4:
            return False
        first, second, third, fourth = cells[-4:]
        return first != second and first == third and second == fourth

    @classmethod
    def replan_reason(
        cls,
        state: NavigationRuntimeState,
        *,
        consecutive_low_displacement: int,
        collision_threshold: int,
    ) -> Optional[str]:
        if (
            state.phase is NavigationPhase.TERMINAL_NAVIGATING
            and cls._two_cell_cycle(state.translation_cells)
        ):
            return "terminal_two_cell_cycle"
        if int(consecutive_low_displacement) >= int(collision_threshold):
            return "collision_replan"
        return None

    @staticmethod
    def should_timeout(
        state: NavigationRuntimeState, *, step: int, max_steps: int
    ) -> bool:
        return bool(
            state.target_set_step is not None
            and int(step) - state.target_set_step >= int(max_steps)
        )

    @staticmethod
    def replan(
        state: NavigationRuntimeState,
        *,
        blocked_target_xy: GridCell,
        replacement_target_xy: Optional[GridCell],
        step: int,
        reason: str,
    ) -> NavigationDirective:
        blocked = tuple(map(int, blocked_target_xy))
        replacement = (
            None
            if replacement_target_xy is None
            else tuple(map(int, replacement_target_xy))
        )
        if replacement is None or replacement == blocked:
            return NavigationDirective(
                NavigationDirectiveKind.ABORT_TERMINAL,
                replace(
                    state,
                    phase=NavigationPhase.PANORAMA,
                    target_set_step=None,
                    translation_cells=(),
                ),
                blocked_target_xy=blocked,
                reason=(
                    f"{reason}:replacement_is_blocked_target"
                    if replacement == blocked
                    else str(reason)
                ),
            )
        phase = (
            state.phase
            if state.phase in {
                NavigationPhase.NAVIGATING,
                NavigationPhase.TERMINAL_NAVIGATING,
            }
            else NavigationPhase.TERMINAL_NAVIGATING
        )
        return NavigationDirective(
            NavigationDirectiveKind.REPLAN_TARGET,
            replace(
                state,
                phase=phase,
                target_set_step=int(step),
                translation_cells=(),
            ),
            target_xy=replacement,
            blocked_target_xy=blocked,
            reason=str(reason),
        )

    @staticmethod
    def arrival(
        state: NavigationRuntimeState,
        *,
        target_reached: bool,
        occupancy: Optional[TerminalOccupancyStatus],
    ) -> NavigationDirective:
        terminal = state.phase is NavigationPhase.TERMINAL_NAVIGATING
        occupancy_supported = bool(
            occupancy is not None and occupancy.occupancy_supported
        )
        if not target_reached and not (terminal and occupancy_supported):
            return NavigationDirective(
                NavigationDirectiveKind.KEEP_NAVIGATING,
                state,
                reason="target_not_reached",
            )
        return NavigationDirective(
            NavigationDirectiveKind.REOBSERVE,
            replace(
                state,
                phase=NavigationPhase.PANORAMA,
                target_set_step=None,
                translation_cells=(),
            ),
            reason=(
                "terminal_occupancy_supported"
                if terminal and occupancy_supported
                else "navigation_target_reached"
            ),
        )

    @staticmethod
    def queue_stop(state: NavigationRuntimeState) -> NavigationDirective:
        return NavigationDirective(
            NavigationDirectiveKind.QUEUE_STOP,
            replace(
                state,
                phase=NavigationPhase.STOP_PENDING,
                target_set_step=None,
                translation_cells=(),
            ),
            reason="terminal_stop_authorized",
        )
