"""L1 append-only storage for proposal OutcomeObservations."""

from __future__ import annotations

from typing import Dict

from .contracts import OutcomeObservation


class OutcomeStore:
    def __init__(self) -> None:
        self._outcomes: Dict[str, OutcomeObservation] = {}

    def append(self, outcome: OutcomeObservation) -> None:
        if outcome.outcome_id in self._outcomes:
            raise ValueError(f"duplicate outcome_id: {outcome.outcome_id}")
        self._outcomes[outcome.outcome_id] = outcome

    def get(self, outcome_id: str) -> OutcomeObservation:
        return self._outcomes[outcome_id]


