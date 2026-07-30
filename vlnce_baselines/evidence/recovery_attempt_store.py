"""L1 append-only storage for RecoveryAttempts."""

from __future__ import annotations

from typing import Dict

from .contracts import RecoveryAttempt


class RecoveryAttemptStore:
    def __init__(self) -> None:
        self._attempts: Dict[str, RecoveryAttempt] = {}

    def append(self, attempt: RecoveryAttempt) -> None:
        if attempt.recovery_attempt_id in self._attempts:
            raise ValueError(
                "duplicate recovery_attempt_id: "
                f"{attempt.recovery_attempt_id}"
            )
        self._attempts[attempt.recovery_attempt_id] = attempt

    def get(self, recovery_attempt_id: str) -> RecoveryAttempt:
        return self._attempts[recovery_attempt_id]
