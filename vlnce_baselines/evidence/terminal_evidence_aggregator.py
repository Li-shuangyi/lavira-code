"""L1 aggregation of explicit terminal-evidence propositions."""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from .contracts import (
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)


class TerminalEvidenceAggregator:
    """Derive terminal support without filling missing producer evidence."""

    producer_id = "terminal_evidence_aggregator"
    _specifications = (
        (
            "identified_in_image",
            "visual_goal_region_producer",
        ),
        (
            "goal_region_reachable",
            "goal_region_geometry_binder",
        ),
        (
            "agent_in_goal_region",
            "goal_region_geometry_binder",
        ),
        (
            "supports_terminal_transition",
            "terminal_continuity_producer",
        ),
    )

    @staticmethod
    def _latest(
        evidence_items: Tuple[EvidenceItem, ...],
        *,
        episode_id: str,
        step: int,
        producer: str,
        predicate: str,
    ) -> Optional[EvidenceItem]:
        matches = [
            (index, item)
            for index, item in enumerate(evidence_items)
            if item.episode_id == str(episode_id)
            and item.step <= int(step)
            and item.producer == producer
            and item.claim.get("predicate") == predicate
            and item.status
            in {EvidenceStatus.PROVISIONAL, EvidenceStatus.CONFIRMED}
        ]
        if not matches:
            return None
        return max(matches, key=lambda pair: (pair[1].step, pair[0]))[1]

    @staticmethod
    def _matches_region(
        item: EvidenceItem,
        *,
        predicate: str,
        goal_region_label: str,
        visual_evidence_id: Optional[str],
    ) -> bool:
        if predicate in {"identified_in_image", "goal_region_reachable"}:
            region_matches = (
                item.claim.get("subject") == goal_region_label
            )
        elif predicate == "agent_in_goal_region":
            region_matches = (
                item.claim.get("subject") == "agent"
                and item.claim.get("object") == goal_region_label
            )
        else:
            region_matches = True
        if not region_matches:
            return False
        if item.producer != "goal_region_geometry_binder":
            return True
        linked_ids = set(
            item.observation.get("source_visual_evidence_ids", ())
        )
        direct_id = item.provenance.get("source_visual_evidence_id")
        if direct_id:
            linked_ids.add(direct_id)
        return visual_evidence_id in linked_ids

    def aggregate(
        self,
        *,
        episode_id: str,
        step: int,
        sequence: int,
        goal_region_label: str,
        evidence_items: Tuple[EvidenceItem, ...],
    ) -> EvidenceItem:
        selected: Dict[str, Optional[EvidenceItem]] = {
            predicate: self._latest(
                evidence_items,
                episode_id=str(episode_id),
                step=int(step),
                producer=producer,
                predicate=predicate,
            )
            for predicate, producer in self._specifications
        }
        visual = selected["identified_in_image"]
        visual_id = None if visual is None else visual.evidence_id
        valid: Dict[str, EvidenceItem] = {}
        unresolved = []
        conflicting = []
        for predicate, _ in self._specifications:
            item = selected[predicate]
            if item is None or not self._matches_region(
                item,
                predicate=predicate,
                goal_region_label=goal_region_label,
                visual_evidence_id=visual_id,
            ):
                unresolved.append(predicate)
                continue
            valid[predicate] = item
            if item.relation == EvidenceRelation.CONFLICTS:
                conflicting.append(predicate)
            elif item.relation != EvidenceRelation.SUPPORTS:
                unresolved.append(predicate)

        if conflicting:
            relation = EvidenceRelation.CONFLICTS
            reason = "terminal_evidence_conflicting"
        elif unresolved:
            relation = EvidenceRelation.UNKNOWN
            reason = "terminal_evidence_incomplete"
        else:
            relation = EvidenceRelation.SUPPORTS
            reason = "terminal_evidence_sufficient_and_consistent"

        contributing_ids = tuple(
            valid[predicate].evidence_id
            for predicate, _ in self._specifications
            if predicate in valid
        )
        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:"
                f"terminal_evidence:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:terminal_evidence",
            source_modality=EvidenceModality.EXECUTION,
            evidence_level=EvidenceLevel.AGGREGATED,
            producer=self.producer_id,
            claim={
                "subject": f"episode:{episode_id}:terminal_state",
                "predicate": "terminal_completion_supported",
                "object": goal_region_label,
            },
            relation=relation,
            status=EvidenceStatus.PROVISIONAL,
            observation={
                "goal_region_label": goal_region_label,
                "contributing_evidence_ids": contributing_ids,
                "conflicting_predicates": tuple(conflicting),
                "unresolved_predicates": tuple(unresolved),
                "reason": reason,
            },
            provenance={
                "producer": self.producer_id,
                "policy_version": "r4-terminal-evidence-v1",
                "input_evidence_ids": contributing_ids,
            },
        )
