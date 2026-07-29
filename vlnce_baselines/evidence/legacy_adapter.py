"""L1 adapter from existing LaViRA decisions to stable L0 contracts."""

from __future__ import annotations

from typing import Any, Dict

from .contracts import ActionProposal, DecisionKind


class LegacyDecisionAdapter:
    """Normalize existing LA/VA output without changing the source decision."""

    def to_action_proposal(
        self,
        *,
        decision: Dict[str, Any],
        decision_kind: DecisionKind,
        episode_id: str,
        step: int,
        sequence: int,
        belief_id: str,
    ) -> ActionProposal:
        if decision_kind == DecisionKind.LANGUAGE_ACTION:
            parameters = {
                key: decision[key]
                for key in ("direction", "waypoint")
                if key in decision
            }
        else:
            parameters = {
                key: decision[key]
                for key in (
                    "target",
                    "x",
                    "y",
                    "width",
                    "height",
                    "bbox_format",
                )
                if key in decision
            }
        action = str(decision.get("action", "NAVIGATE"))
        return ActionProposal(
            proposal_id=(
                f"proposal:{episode_id}:{step}:"
                f"{decision_kind.value}:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            decision_kind=decision_kind,
            action=action,
            parameters=parameters,
            evidence_ids=(),
            belief_id=belief_id,
            expected_outcome={
                "status": "not_declared_by_legacy_producer",
            },
            producer=(
                "decision_replay"
                if "_decision_replay" in decision
                else "existing_lavira"
            ),
        )
