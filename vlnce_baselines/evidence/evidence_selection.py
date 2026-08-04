"""L1 decision-time evidence selection and coverage auditing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Tuple

from .contracts import EvidenceItem


@dataclass(frozen=True)
class EvidenceSelectionAudit:
    """Exact comparison between policy-required and selected evidence IDs."""

    policy_id: str
    policy_version: str
    required_evidence_ids: Tuple[str, ...]
    selected_evidence_ids: Tuple[str, ...]
    missing_evidence_ids: Tuple[str, ...]
    unexpected_evidence_ids: Tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.missing_evidence_ids

    @property
    def exact(self) -> bool:
        return self.complete and not self.unexpected_evidence_ids

    def to_dict(self) -> Dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "required_evidence_ids": list(self.required_evidence_ids),
            "selected_evidence_ids": list(self.selected_evidence_ids),
            "missing_evidence_ids": list(self.missing_evidence_ids),
            "unexpected_evidence_ids": list(
                self.unexpected_evidence_ids
            ),
            "complete": self.complete,
            "exact": self.exact,
        }


class DecisionTimeEvidenceSelectionPolicy:
    """Require every canonical item available for the episode at decision time."""

    policy_id = "all_canonical_episode_evidence_at_decision_time"
    policy_version = "1.0.0"

    def required_ids(
        self,
        *,
        evidence_items: Iterable[EvidenceItem],
        episode_id: str,
        step: int,
    ) -> Tuple[str, ...]:
        episode_id = str(episode_id)
        step = int(step)
        return tuple(
            item.evidence_id
            for item in evidence_items
            if item.episode_id == episode_id and item.step <= step
        )

    def audit(
        self,
        *,
        selected_evidence_ids: Iterable[str],
        evidence_items: Iterable[EvidenceItem],
        episode_id: str,
        step: int,
    ) -> EvidenceSelectionAudit:
        required = self.required_ids(
            evidence_items=evidence_items,
            episode_id=episode_id,
            step=step,
        )
        selected = tuple(selected_evidence_ids)
        required_set = set(required)
        selected_set = set(selected)
        return EvidenceSelectionAudit(
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            required_evidence_ids=required,
            selected_evidence_ids=selected,
            missing_evidence_ids=tuple(
                evidence_id
                for evidence_id in required
                if evidence_id not in selected_set
            ),
            unexpected_evidence_ids=tuple(
                evidence_id
                for evidence_id in selected
                if evidence_id not in required_set
            ),
        )
