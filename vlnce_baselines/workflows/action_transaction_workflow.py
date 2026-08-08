from typing import Any, Callable, Dict

from vlnce_baselines.control.contracts import NavigationCommand
from vlnce_baselines.control.task_state import CanonicalTaskStateStore


class ActionTransactionWorkflow:
    """Own the prepare -> dispatch -> outcome boundary for environment actions."""

    def __init__(self, state_store: CanonicalTaskStateStore) -> None:
        self._state_store = state_store

    def replace_confirmed_objective(self, unreliable: str, replacement: str):
        return self._state_store.replace_objective(unreliable, replacement)

    def prepare_command(
        self,
        *,
        action: int,
        expected_outcome: str,
    ) -> NavigationCommand:
        return self._state_store.prepare_command(
            action=action,
            expected_outcome=expected_outcome,
        )

    def dispatch(
        self,
        command: NavigationCommand,
        dispatch_action: Callable[[int], Any],
        *,
        authorized: bool = True,
    ) -> Any:
        self._state_store.authorize_command(
            command,
            authorized=authorized,
        )
        try:
            return dispatch_action(command.action)
        except Exception as error:
            self._state_store.record_command_outcome(
                command,
                status="dispatch_failed",
                observations={"error_type": type(error).__name__},
            )
            raise

    def record_outcome(
        self,
        command: NavigationCommand,
        *,
        status: str,
        observations: Dict[str, Any],
    ):
        return self._state_store.record_command_outcome(
            command,
            status=status,
            observations=observations,
        )

    def execute(
        self,
        command: NavigationCommand,
        dispatch_action: Callable[[int], Any],
        *,
        normalize_outcome: Callable[[Any], Dict[str, Any]],
        authorized: bool = True,
    ) -> Any:
        raw_result = self.dispatch(
            command,
            dispatch_action,
            authorized=authorized,
        )
        try:
            normalized = dict(normalize_outcome(raw_result))
            status = str(normalized.pop("status"))
            observations = normalized.pop("observations", normalized)
            self.record_outcome(
                command,
                status=status,
                observations=dict(observations),
            )
        except Exception as error:
            if self._state_store.state.pending_command == command:
                self.record_outcome(
                    command,
                    status="outcome_processing_failed",
                    observations={"error_type": type(error).__name__},
                )
            raise
        return raw_result
