"""L1 immutable storage for decision-time BeliefSnapshots."""

from __future__ import annotations

from typing import Dict

from .contracts import BeliefSnapshot


class BeliefStore:
    """Store snapshots by ID and reject conflicting reuse."""

    def __init__(self) -> None:
        self._snapshots: Dict[str, BeliefSnapshot] = {}

    def append(self, snapshot: BeliefSnapshot) -> None:
        existing = self._snapshots.get(snapshot.belief_id)
        if existing is not None and existing != snapshot:
            raise ValueError(
                f"conflicting belief_id reuse: {snapshot.belief_id}"
            )
        self._snapshots[snapshot.belief_id] = snapshot

    def get(self, belief_id: str) -> BeliefSnapshot:
        return self._snapshots[belief_id]

    def clear(self) -> None:
        self._snapshots.clear()
