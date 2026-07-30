"""L1 append-only storage for episode-scoped EvidenceItem records."""

from __future__ import annotations

from typing import Dict, Tuple

from .contracts import EvidenceItem


class EvidenceStore:
    """Keep EvidenceItems immutable and addressable by stable IDs."""

    def __init__(self) -> None:
        self._items: Dict[str, EvidenceItem] = {}

    def append(self, item: EvidenceItem) -> None:
        if item.evidence_id in self._items:
            raise ValueError(
                f"duplicate evidence_id: {item.evidence_id}"
            )
        self._items[item.evidence_id] = item

    def get(self, evidence_id: str) -> EvidenceItem:
        return self._items[evidence_id]

    def ids_for_episode(self, episode_id: str) -> Tuple[str, ...]:
        return tuple(
            evidence_id
            for evidence_id, item in self._items.items()
            if item.episode_id == str(episode_id)
        )

    def clear(self) -> None:
        self._items.clear()
