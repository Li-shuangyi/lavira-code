"""L1 adapter from existing LaViRA decisions to stable L0 contracts."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .contracts import (
    ActionProposal,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)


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
        evidence_ids: Tuple[str, ...] = (),
        uncertainty_state_id: Optional[str] = None,
    ) -> ActionProposal:
        if decision_kind == DecisionKind.LANGUAGE_ACTION:
            parameters = {
                key: decision[key]
                for key in ("direction", "waypoint")
                if key in decision
            }
        elif decision_kind == DecisionKind.VISION_ACTION:
            parameters = {
                key: decision[key]
                for key in (
                    "target",
                    "x",
                    "y",
                    "width",
                    "height",
                    "bbox_format",
                    "terminal_objective_id",
                    "terminal_state_version",
                    "terminal_route_version",
                    "terminal_pose",
                )
                if key in decision
            }
        elif decision_kind == DecisionKind.RECOVERY_ACTION:
            parameters = {
                key: decision[key]
                for key in (
                    "landmark",
                    "source",
                    "location_id",
                    "negative_evidence_count",
                    "aggregate_evidence_id",
                )
                if key in decision
            }
        elif decision_kind == DecisionKind.INTERACTION_ACTION:
            parameters = {
                key: decision[key]
                for key in (
                    "question_index",
                    "question",
                    "landmark",
                    "aggregate_evidence_id",
                    "necessary",
                    "answerable",
                    "grounded",
                    "useful_for_execution",
                    "information_source",
                    "distinguishes_hypotheses",
                    "question_budget_remaining",
                )
                if key in decision
            }
        else:
            raise ValueError(
                f"unsupported decision_kind: {decision_kind}"
            )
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
            evidence_ids=evidence_ids,
            belief_id=belief_id,
            expected_outcome=self._expected_outcome(
                decision_kind,
                action,
                decision,
            ),
            producer=self._producer(decision_kind, decision),
            uncertainty_state_id=uncertainty_state_id,
        )

    @staticmethod
    def _expected_outcome(
        decision_kind: DecisionKind,
        action: str,
        decision: Dict[str, Any],
    ) -> Dict[str, Any]:
        if decision_kind == DecisionKind.RECOVERY_ACTION:
            return {"status": "recovery_context_activated"}
        if decision_kind == DecisionKind.INTERACTION_ACTION:
            return {
                "status": (
                    "human_clarification_received"
                    if action.upper() == "REQUEST_HUMAN_CLARIFICATION"
                    else "interaction_skipped"
                )
            }
        if decision_kind == DecisionKind.LANGUAGE_ACTION:
            if action.upper() == "BACKTRACK":
                return {
                    "status": "backtrack_target_selected",
                    "waypoint": decision.get("waypoint"),
                }
            return {
                "status": "navigation_direction_selected",
                "direction": decision.get("direction", "forward"),
            }
        if decision_kind == DecisionKind.VISION_ACTION:
            return {
                "status": (
                    "episode_terminal"
                    if action.upper() == "STOP"
                    else "grounded_navigation_target_selected"
                ),
                "target": decision.get("target"),
            }
        raise ValueError(f"unsupported decision_kind: {decision_kind}")

    @staticmethod
    def _producer(
        decision_kind: DecisionKind,
        decision: Dict[str, Any],
    ) -> str:
        if decision_kind == DecisionKind.RECOVERY_ACTION:
            return "existing_lavira_recovery"
        if decision_kind == DecisionKind.INTERACTION_ACTION:
            return "existing_lavira_interaction"
        return (
            "decision_replay"
            if "_decision_replay" in decision
            else "existing_lavira"
        )

    def landmark_observation_to_evidence(
        self,
        *,
        observation: Any,
        episode_id: str,
        step: int,
        sequence: int,
        relevant: bool,
    ) -> Optional[EvidenceItem]:
        visibility = getattr(observation.visibility, "value", None)
        if not relevant or visibility not in {"observed", "not_observed"}:
            return None
        positive_grounded = bool(
            visibility == "observed"
            and getattr(observation, "positive_grounded", False)
            and getattr(observation, "positive_grounding", None)
        )
        if visibility == "observed" and not positive_grounded:
            return None
        relation = (
            EvidenceRelation.SUPPORTS
            if visibility == "observed"
            else EvidenceRelation.CONFLICTS
        )
        source = str(observation.source)
        location_id = str(observation.location_id)
        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:landmark:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:{location_id}",
            source_modality=EvidenceModality.VISION,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="legacy_landmark_observation_adapter",
            claim={
                "subject": observation.landmark,
                "predicate": "visible_at",
                "object": f"node:{episode_id}:{location_id}",
            },
            relation=relation,
            status=EvidenceStatus.PROVISIONAL,
            observation={
                "visibility": visibility,
                "positive_grounded": positive_grounded,
                "positive_quorum_met": bool(
                    getattr(observation, "positive_quorum_met", False)
                ),
            },
            provenance={
                "legacy_event": "landmark_observation",
                "source": source,
                "location_id": location_id,
                **(
                    dict(observation.positive_grounding)
                    if positive_grounded
                    else {}
                ),
            },
        )

    def dialogue_turn_to_evidence(
        self,
        *,
        turn: Any,
        episode_id: str,
        step: int,
        sequence: int,
    ) -> EvidenceItem:
        patch = turn.instruction_patch
        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:human:"
                f"{turn.question_index}:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:dialogue",
            source_modality=EvidenceModality.HUMAN_FEEDBACK,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="legacy_dialogue_turn_adapter",
            claim={
                "subject": patch.replacement_landmark,
                "predicate": "replaces_unreliable_landmark",
                "object": patch.unreliable_landmark,
            },
            relation=EvidenceRelation.SUPPORTS,
            status=EvidenceStatus.PROVISIONAL,
            observation={
                "question": turn.question,
                "answer": turn.answer,
                "trusted_fact": turn.trusted_fact,
            },
            provenance={
                "legacy_event": "dialogue_help_answered",
                "question_index": turn.question_index,
                "source": patch.source,
                "provenance": patch.provenance,
            },
        )

    def dialogue_validation_to_evidence(
        self,
        *,
        outcome: Any,
        turn: Any,
        episode_id: str,
        step: int,
        sequence: int,
        boundary: str,
        observation: Dict[str, Any],
    ) -> EvidenceItem:
        succeeded = bool(outcome.success)
        remains_provisional = (
            str(outcome.fact_status) == EvidenceStatus.PROVISIONAL.value
            and str(outcome.next_action) == "gather_evidence"
        )
        patch = turn.instruction_patch
        return EvidenceItem(
            evidence_id=(
                f"evidence:{episode_id}:{step}:validation:"
                f"{turn.question_index}:{sequence}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            node_id=f"node:{episode_id}:{boundary}",
            source_modality=(
                EvidenceModality.VISION
                if boundary == "replacement_observation"
                else EvidenceModality.EXECUTION
            ),
            evidence_level=EvidenceLevel.DERIVED,
            producer="legacy_dialogue_validation_adapter",
            claim={
                "subject": patch.replacement_landmark,
                "predicate": "validates_instruction_patch",
                "object": patch.unreliable_landmark,
            },
            relation=(
                EvidenceRelation.SUPPORTS
                if succeeded
                else EvidenceRelation.UNKNOWN
                if remains_provisional
                else EvidenceRelation.CONFLICTS
            ),
            status=(
                EvidenceStatus.PROVISIONAL
                if remains_provisional
                else EvidenceStatus.CONFIRMED
            ),
            observation={
                **observation,
                "success": succeeded,
                "next_action": outcome.next_action,
                "reason": outcome.reason,
            },
            provenance={
                "legacy_event": "dialogue_execution_validated",
                "question_index": turn.question_index,
                "boundary": boundary,
            },
        )
