"""Transitional Evidence Envelope construction and workflow seam."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Tuple

from .contracts import (
    BeliefSnapshot,
    DecisionGateResult,
    DecisionKind,
    EnforcedEvidenceEnvelope,
    EvidenceEnvelope,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    GateDecision,
    GateMode,
    HypothesisRevisionRef,
    OutcomeObservation,
    OutcomeStatus,
    RecoveryAttempt,
    RecoveryAttemptStatus,
    RECOVERY_SCHEMA_VERSION,
    SHADOW_SCHEMA_VERSION,
    SCHEMA_VERSION,
    SupportStatus,
    TerminalEnforcedEvidenceEnvelope,
    VisualGoalRegionObservation,
    GoalRegionGeometryObservation,
)
from .belief_store import BeliefStore
from .legacy_adapter import LegacyDecisionAdapter
from .evidence_store import EvidenceStore
from .evidence_selection import DecisionTimeEvidenceSelectionPolicy
from .hypothesis_store import HypothesisStore
from .landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from .landmark_belief_assessor import LandmarkBeliefAssessor
from .landmark_context_evidence import LandmarkContextEvidenceProducer
from .outcome_store import OutcomeStore
from .recovery_attempt_store import RecoveryAttemptStore
from .selective_enforcement import SelectiveEnforcementDispatcher
from .terminal_continuity import TerminalContinuityProducer
from .visual_goal_region import VisualGoalRegionProducer
from .goal_region_geometry import GoalRegionGeometryBinder
from .terminal_evidence_aggregator import TerminalEvidenceAggregator


class EvidenceEnvelopeBuilder:
    """Build an envelope and preserve the exact source decision object."""

    def __init__(
        self,
        run_id: str,
        experiment_id: str,
        adapter: LegacyDecisionAdapter = None,
        evidence_store: EvidenceStore = None,
        hypothesis_store: HypothesisStore = None,
        belief_store: BeliefStore = None,
        outcome_store: OutcomeStore = None,
        recovery_attempt_store: RecoveryAttemptStore = None,
        gate_policy=None,
        conflict_aggregator: LandmarkConflictEvidenceAggregator = None,
        landmark_belief_assessor: LandmarkBeliefAssessor = None,
        landmark_context_evidence_producer: LandmarkContextEvidenceProducer = None,
        enforcement_dispatcher: SelectiveEnforcementDispatcher = None,
        terminal_continuity_producer: TerminalContinuityProducer = None,
        terminal_continuity_enabled: bool = False,
        visual_goal_region_producer: VisualGoalRegionProducer = None,
        goal_region_geometry_binder: GoalRegionGeometryBinder = None,
        terminal_evidence_aggregator: TerminalEvidenceAggregator = None,
        evidence_selection_policy: DecisionTimeEvidenceSelectionPolicy = None,
    ) -> None:
        self.run_id = run_id
        self.experiment_id = experiment_id
        self.adapter = adapter or LegacyDecisionAdapter()
        self.evidence_store = evidence_store or EvidenceStore()
        self.hypothesis_store = hypothesis_store or HypothesisStore()
        self.belief_store = belief_store or BeliefStore()
        self.outcome_store = outcome_store or OutcomeStore()
        self.recovery_attempt_store = (
            recovery_attempt_store or RecoveryAttemptStore()
        )
        self.gate_policy = gate_policy
        self.conflict_aggregator = (
            conflict_aggregator
            or LandmarkConflictEvidenceAggregator()
        )
        self.landmark_belief_assessor = (
            landmark_belief_assessor or LandmarkBeliefAssessor()
        )
        self.landmark_context_evidence_producer = (
            landmark_context_evidence_producer
            or LandmarkContextEvidenceProducer()
        )
        self.enforcement_dispatcher = (
            enforcement_dispatcher or SelectiveEnforcementDispatcher()
        )
        self.terminal_continuity_producer = (
            terminal_continuity_producer
            or TerminalContinuityProducer()
        )
        self.terminal_continuity_enabled = bool(
            terminal_continuity_enabled
        )
        self.visual_goal_region_producer = (
            visual_goal_region_producer or VisualGoalRegionProducer()
        )
        self.goal_region_geometry_binder = (
            goal_region_geometry_binder or GoalRegionGeometryBinder()
        )
        self.terminal_evidence_aggregator = (
            terminal_evidence_aggregator or TerminalEvidenceAggregator()
        )
        self.evidence_selection_policy = (
            evidence_selection_policy
            or DecisionTimeEvidenceSelectionPolicy()
        )
        self.sequence = 0
        self._pending_proposals = {}
        self._proposals_by_id = {}
        self._envelopes_by_proposal = {}
        self._finalized_outcomes = []
        self._finalized_envelopes = []
        self._aggregated_landmark_keys = set()
        self._landmark_conflict_aggregate_ids = {}
        self._new_aggregated_evidence = []
        self._new_aggregate_hypothesis_transitions = []
        self._latest_language_decisions = {}
        self._new_terminal_continuity_evidence = []
        self._evidence_selection_audits = {}

    def record_landmark_context_evidence(
        self,
        *,
        state,
        step: int,
        route_landmark_expected: bool,
        observation_frontier_grounded: bool,
    ) -> Tuple:
        """Append current route, execution, uncertainty, and coverage facts."""
        items = self.landmark_context_evidence_producer.produce(
            state=state,
            step=int(step),
            sequence_start=len(
                self.evidence_store.ids_for_episode(state.episode_id)
            ),
            route_landmark_expected=route_landmark_expected,
            observation_frontier_grounded=observation_frontier_grounded,
        )
        for item in items:
            self.evidence_store.append(item)
        return items

    def record_todo_progress_evidence(
        self,
        *,
        state,
        proposed_todos,
        previous_planning_todos,
        proposal_id: str,
        step: int,
    ):
        """Record only newly observed, ordered TODO completions."""
        completed = tuple(
            {
                "index": index,
                "content": str(proposed.get("content", "")),
                "result": str(proposed.get("result", "")),
            }
            for index, (previous, proposed) in enumerate(
                zip(previous_planning_todos, proposed_todos)
            )
            if previous.get("status") != "completed"
            and proposed.get("status") == "completed"
            and str(proposed.get("result", "")).strip()
        )
        if not completed:
            return None
        item = EvidenceItem(
            evidence_id=(
                f"evidence:{state.episode_id}:{int(step)}:"
                "todo_progress:"
                f"{len(self.evidence_store.ids_for_episode(state.episode_id))}"
            ),
            episode_id=state.episode_id,
            step=int(step),
            node_id=f"node:{state.episode_id}:todo_progress",
            source_modality=EvidenceModality.LANGUAGE,
            evidence_level=EvidenceLevel.ATOMIC,
            producer="language_panorama_todo_observation",
            claim={
                "subject": state.objective_id,
                "predicate": "ordered_todo_progress_observed",
                "object": completed,
            },
            relation=EvidenceRelation.SUPPORTS,
            status=EvidenceStatus.CONFIRMED,
            observation={"completed_todos": completed},
            provenance={
                "proposal_id": str(proposal_id),
                "objective_id": state.objective_id,
                "route_version": state.route_version,
                "spatial_revision": state.spatial_revision,
            },
        )
        self.evidence_store.append(item)
        return item

    def record_visual_goal_region(
        self,
        *,
        observation: VisualGoalRegionObservation,
        episode_id: str,
        step: int,
    ) -> Tuple:
        """Append typed terminal image evidence at an explicit workflow seam."""
        sequence_start = len(
            self.evidence_store.ids_for_episode(str(episode_id))
        )
        items = self.visual_goal_region_producer.produce(
            episode_id=str(episode_id),
            step=int(step),
            sequence_start=sequence_start,
            observation=observation,
        )
        for item in items:
            self.evidence_store.append(item)
        return items

    def record_goal_region_geometry(
        self,
        *,
        observation: GoalRegionGeometryObservation,
        episode_id: str,
        step: int,
    ) -> Tuple:
        """Append geometry evidence without invoking runtime navigation."""
        sequence_start = len(
            self.evidence_store.ids_for_episode(str(episode_id))
        )
        items = self.goal_region_geometry_binder.bind(
            episode_id=str(episode_id),
            step=int(step),
            sequence_start=sequence_start,
            observation=observation,
        )
        for item in items:
            self.evidence_store.append(item)
        return items

    def reset_terminal_geometry_episode(self, episode_id: str) -> None:
        """Discard retained terminal-region geometry for one episode."""
        self.goal_region_geometry_binder.reset_episode(str(episode_id))

    def record_terminal_evidence_aggregate(
        self,
        *,
        episode_id: str,
        step: int,
        goal_region_label: str,
    ):
        """Append a derived terminal assessment without applying authority."""
        evidence_items = tuple(
            self.evidence_store.get(evidence_id)
            for evidence_id in self.evidence_store.ids_for_episode(
                str(episode_id)
            )
        )
        aggregate = self.terminal_evidence_aggregator.aggregate(
            episode_id=str(episode_id),
            step=int(step),
            sequence=len(evidence_items),
            goal_region_label=goal_region_label,
            evidence_items=evidence_items,
        )
        self.evidence_store.append(aggregate)
        return aggregate

    def observe(
        self,
        *,
        decision: Dict[str, Any],
        decision_kind: DecisionKind,
        episode_id: str,
        step: int,
        belief_id: str,
        original_instruction: str = "not_available_at_adapter_boundary",
        active_instruction_patches: Tuple[Dict[str, Any], ...] = (),
        decision_context: Dict[str, Any] = None,
        defer_terminal_authority: bool = False,
    ) -> Tuple[
        Dict[str, Any],
        EvidenceEnvelope | EnforcedEvidenceEnvelope,
    ]:
        self._finalize_pending(
            episode_id=str(episode_id),
            end_step=int(step),
            observations={"boundary": "next_high_level_decision"},
            outcome_status=OutcomeStatus.INCONCLUSIVE,
        )
        normalized_context = dict(decision_context or {})
        self._record_terminal_continuity(
            decision=decision,
            decision_kind=decision_kind,
            episode_id=str(episode_id),
            step=int(step),
            decision_context=normalized_context,
        )
        active_hypothesis_ids = (
            self.hypothesis_store.active_ids_for_episode(episode_id)
        )
        hypothesis_revision_refs = tuple(
            HypothesisRevisionRef(
                hypothesis_id=hypothesis_id,
                through_transition_id=(
                    self.hypothesis_store.get(
                        hypothesis_id
                    ).transition_ids[-1]
                ),
            )
            for hypothesis_id in active_hypothesis_ids
        )
        decision_time_evidence = tuple(
            self.evidence_store.get(evidence_id)
            for evidence_id in self.evidence_store.ids_for_episode(
                str(episode_id)
            )
        )
        required_evidence_ids = (
            self.evidence_selection_policy.required_ids(
                evidence_items=decision_time_evidence,
                episode_id=str(episode_id),
                step=int(step),
            )
        )
        proposal = self.adapter.to_action_proposal(
            decision=decision,
            decision_kind=decision_kind,
            episode_id=episode_id,
            step=step,
            sequence=self.sequence,
            belief_id=belief_id,
            evidence_ids=required_evidence_ids,
            uncertainty_state_id=(
                active_hypothesis_ids[0]
                if active_hypothesis_ids
                else None
            ),
        )
        belief = BeliefSnapshot(
            belief_id=belief_id,
            episode_id=str(episode_id),
            step=int(step),
            original_instruction=str(original_instruction),
            active_instruction_patches=active_instruction_patches,
            active_hypotheses=active_hypothesis_ids,
            evidence_ids=proposal.evidence_ids,
            hypothesis_revision_refs=hypothesis_revision_refs,
        )
        if proposal.proposal_id in self._proposals_by_id:
            raise ValueError(
                f"duplicate proposal_id: {proposal.proposal_id}"
            )
        selection_audit = self.evidence_selection_policy.audit(
            selected_evidence_ids=proposal.evidence_ids,
            evidence_items=decision_time_evidence,
            episode_id=str(episode_id),
            step=int(step),
        )
        if not selection_audit.exact:
            raise ValueError(
                "action proposal violates evidence-selection policy"
            )
        self._evidence_selection_audits[
            proposal.proposal_id
        ] = selection_audit
        self.belief_store.append(belief)
        self._proposals_by_id[proposal.proposal_id] = proposal
        self.sequence += 1
        if (
            defer_terminal_authority
            and proposal.decision_kind == DecisionKind.VISION_ACTION
            and proposal.action.upper() == "STOP"
        ):
            gate_result = DecisionGateResult(
                proposal_id=proposal.proposal_id,
                mode=GateMode.OBSERVE_ONLY,
                decision=GateDecision.ALLOW,
                support_status=SupportStatus.UNKNOWN,
                reason_codes=("terminal_authority_deferred_to_l2",),
                missing_evidence=(),
                conflicting_evidence_ids=(),
            )
        else:
            gate_result = self._evaluate_gate(proposal, belief)
        common_envelope = {
            "run_id": self.run_id,
            "experiment_id": self.experiment_id,
            "episode_id": str(episode_id),
            "step": int(step),
            "proposal": proposal,
            "belief_ref": belief_id,
            "evidence_refs": proposal.evidence_ids,
            "gate_result": gate_result,
        }
        if gate_result.mode == GateMode.ENFORCED:
            envelope = EnforcedEvidenceEnvelope(
                **common_envelope,
                execution=self.enforcement_dispatcher.disposition(
                    proposal=proposal,
                    gate_result=gate_result,
                ),
            )
        else:
            envelope = EvidenceEnvelope(
                **common_envelope,
                schema_version=(
                    RECOVERY_SCHEMA_VERSION
                    if proposal.decision_kind
                    in {
                        DecisionKind.RECOVERY_ACTION,
                        DecisionKind.INTERACTION_ACTION,
                    }
                    else SHADOW_SCHEMA_VERSION
                    if gate_result.mode == GateMode.SHADOW
                    else SCHEMA_VERSION
                ),
            )
        self._pending_proposals[str(episode_id)] = proposal
        self._envelopes_by_proposal[proposal.proposal_id] = envelope
        if decision_kind == DecisionKind.LANGUAGE_ACTION:
            self._latest_language_decisions[str(episode_id)] = {
                "step": int(step),
                "action": proposal.action,
                "context": normalized_context,
            }
        return decision, envelope

    def apply_terminal_enforcement(
        self,
        *,
        proposal_id: str,
        gate_result: DecisionGateResult,
        execution,
    ) -> TerminalEnforcedEvidenceEnvelope:
        """Store L0 terminal results produced by an owning L2 workflow."""
        proposal_id = str(proposal_id)
        envelope = self._envelopes_by_proposal[proposal_id]
        terminal_envelope = TerminalEnforcedEvidenceEnvelope(
            run_id=envelope.run_id,
            experiment_id=envelope.experiment_id,
            episode_id=envelope.episode_id,
            step=envelope.step,
            proposal=envelope.proposal,
            belief_ref=envelope.belief_ref,
            evidence_refs=envelope.evidence_refs,
            gate_result=gate_result,
            execution=execution,
        )
        self._envelopes_by_proposal[proposal_id] = terminal_envelope
        return terminal_envelope

    def evidence_selection_audit_for(self, proposal_id: str):
        """Return the immutable coverage audit for one proposal."""
        return self._evidence_selection_audits[str(proposal_id)]

    def _record_terminal_continuity(
        self,
        *,
        decision: Dict[str, Any],
        decision_kind: DecisionKind,
        episode_id: str,
        step: int,
        decision_context: Dict[str, Any],
    ) -> None:
        if (
            not self.terminal_continuity_enabled
            or decision_kind != DecisionKind.VISION_ACTION
            or str(decision.get("action", "")).upper() != "STOP"
        ):
            return
        self.record_terminal_continuity_for_stop(
            decision=decision,
            episode_id=episode_id,
            step=step,
            decision_context=decision_context,
        )

    def record_terminal_continuity_for_stop(
        self,
        *,
        decision: Dict[str, Any],
        episode_id: str,
        step: int,
        decision_context: Dict[str, Any],
    ):
        if str(decision.get("action", "")).upper() != "STOP":
            raise ValueError("terminal continuity requires a STOP decision")
        episode_id = str(episode_id)
        existing = tuple(
            self.evidence_store.get(evidence_id)
            for evidence_id in self.evidence_store.ids_for_episode(
                episode_id
            )
            if (
                self.evidence_store.get(evidence_id).step == int(step)
                and self.evidence_store.get(evidence_id).producer
                == "terminal_continuity_producer"
            )
        )
        if existing:
            return existing[-1]
        preceding = self._latest_language_decisions.get(episode_id)
        if preceding is None:
            return None
        context = self.terminal_continuity_producer.context_from_decisions(
            preceding_language_step=preceding["step"],
            preceding_language_action=preceding["action"],
            preceding_context=preceding["context"],
            current_context=decision_context,
        )
        sequence = len(self.evidence_store.ids_for_episode(episode_id))
        item = self.terminal_continuity_producer.produce(
            episode_id=episode_id,
            step=step,
            sequence=sequence,
            context=context,
        )
        self.evidence_store.append(item)
        self._new_terminal_continuity_evidence.append(item)
        return item

    def drain_terminal_continuity_evidence(self) -> Tuple:
        items = tuple(self._new_terminal_continuity_evidence)
        self._new_terminal_continuity_evidence.clear()
        return items

    def _evaluate_gate(
        self,
        proposal,
        belief,
    ) -> DecisionGateResult:
        if self.gate_policy is None:
            return DecisionGateResult(
                proposal_id=proposal.proposal_id,
                mode=GateMode.OBSERVE_ONLY,
                decision=GateDecision.ALLOW,
                support_status=SupportStatus.UNKNOWN,
                reason_codes=("legacy_decision_observed",),
                missing_evidence=(),
                conflicting_evidence_ids=(),
            )
        evidence_items = tuple(
            self.evidence_store.get(evidence_id)
            for evidence_id in proposal.evidence_ids
        )
        hypotheses = tuple(
            self.hypothesis_store.get(hypothesis_id)
            for hypothesis_id in belief.active_hypotheses
        )
        try:
            return self.gate_policy.evaluate(
                proposal=proposal,
                belief=belief,
                evidence_items=evidence_items,
                hypotheses=hypotheses,
            )
        except Exception as error:
            return self.gate_policy.fail_open(proposal, error)

    def record_landmark_observation(
        self,
        *,
        observation: Any,
        episode_id: str,
        step: int,
        relevant: bool,
        canonical_binding: Dict[str, Any] = None,
    ):
        item = self.adapter.landmark_observation_to_evidence(
            observation=observation,
            episode_id=episode_id,
            step=step,
            sequence=len(self.evidence_store.ids_for_episode(episode_id)),
            relevant=relevant,
        )
        if item is not None:
            if canonical_binding:
                item = replace(
                    item,
                    provenance={
                        **item.provenance,
                        "visual_coverage_id": str(
                            canonical_binding["visual_coverage_id"]
                        ),
                        "objective_id": str(
                            canonical_binding["objective_id"]
                        ),
                        "route_version": int(
                            canonical_binding["route_version"]
                        ),
                        "spatial_revision": int(
                            canonical_binding["spatial_revision"]
                        ),
                    },
                )
            self.evidence_store.append(item)
            aggregate_key = (
                str(episode_id),
                str(item.claim.get("subject")),
            )
            if aggregate_key not in self._aggregated_landmark_keys:
                episode_items = tuple(
                    self.evidence_store.get(evidence_id)
                    for evidence_id
                    in self.evidence_store.ids_for_episode(episode_id)
                )
                aggregate = self.conflict_aggregator.aggregate(
                    trigger_item=item,
                    evidence_items=episode_items,
                    episode_id=episode_id,
                    step=step,
                    sequence=len(episode_items),
                )
                if aggregate is not None:
                    self.evidence_store.append(aggregate)
                    self._aggregated_landmark_keys.add(aggregate_key)
                    self._landmark_conflict_aggregate_ids[
                        aggregate_key
                    ] = aggregate.evidence_id
                    self._new_aggregated_evidence.append(aggregate)
                    state, transition = (
                        self.hypothesis_store.open_instruction_mismatch(
                            episode_id=episode_id,
                            step=step,
                            evidence_ids=(aggregate.evidence_id,),
                        )
                    )
                    self._new_aggregate_hypothesis_transitions.append(
                        (state, transition)
                    )
        return item

    def drain_aggregated_evidence(self):
        items = tuple(self._new_aggregated_evidence)
        self._new_aggregated_evidence.clear()
        return items

    def record_landmark_belief_aggregate(
        self,
        *,
        belief_set,
        episode_id: str,
        step: int,
    ):
        """Append one belief-derived mismatch and open its hypothesis."""
        aggregate_key = (str(episode_id), str(belief_set.landmark))
        existing_id = self._landmark_conflict_aggregate_ids.get(aggregate_key)
        if existing_id is not None:
            return self.evidence_store.get(existing_id)
        aggregate = self.landmark_belief_assessor.aggregate_evidence(
            belief_set,
            evidence_items=tuple(
                self.evidence_store.get(evidence_id)
                for evidence_id in self.evidence_store.ids_for_episode(
                    str(episode_id)
                )
            ),
            step=int(step),
            sequence=len(
                self.evidence_store.ids_for_episode(str(episode_id))
            ),
        )
        self.evidence_store.append(aggregate)
        self._aggregated_landmark_keys.add(aggregate_key)
        self._landmark_conflict_aggregate_ids[aggregate_key] = (
            aggregate.evidence_id
        )
        self._new_aggregated_evidence.append(aggregate)
        state, transition = self.hypothesis_store.open_instruction_mismatch(
            episode_id=str(episode_id),
            step=int(step),
            evidence_ids=(aggregate.evidence_id,),
        )
        self._new_aggregate_hypothesis_transitions.append(
            (state, transition)
        )
        return aggregate

    def drain_aggregate_hypothesis_transitions(self):
        transitions = tuple(
            self._new_aggregate_hypothesis_transitions
        )
        self._new_aggregate_hypothesis_transitions.clear()
        return transitions

    def landmark_conflict_aggregate_id(
        self,
        *,
        episode_id: str,
        landmark: str,
    ):
        return self._landmark_conflict_aggregate_ids.get(
            (str(episode_id), str(landmark))
        )

    def get_proposal(self, proposal_id: str):
        return self._proposals_by_id[str(proposal_id)]

    def record_dialogue_turn(
        self,
        *,
        turn: Any,
        episode_id: str,
        step: int,
    ):
        item = self.adapter.dialogue_turn_to_evidence(
            turn=turn,
            episode_id=episode_id,
            step=step,
            sequence=len(self.evidence_store.ids_for_episode(episode_id)),
        )
        self.evidence_store.append(item)
        state, transition = self.hypothesis_store.open_instruction_mismatch(
            episode_id=episode_id,
            step=step,
            evidence_ids=(item.evidence_id,),
        )
        return item, state, transition

    def record_recovery_attempt(
        self,
        *,
        episode_id: str,
        step: int,
        question_index: int,
        produced_evidence_ids: Tuple[str, ...],
        hypothesis_ids: Tuple[str, ...],
        proposal_id: str,
    ) -> RecoveryAttempt:
        if not produced_evidence_ids or not hypothesis_ids:
            raise ValueError(
                "completed recovery attempt requires produced evidence "
                "and a hypothesis"
            )
        proposal = self._proposals_by_id.get(str(proposal_id))
        if proposal is None:
            raise ValueError(
                "recovery attempt proposal_id does not resolve"
            )
        if (
            proposal.episode_id != str(episode_id)
            or proposal.decision_kind
            != DecisionKind.INTERACTION_ACTION
            or proposal.action.upper()
            != "REQUEST_HUMAN_CLARIFICATION"
        ):
            raise ValueError(
                "recovery attempt must reference a same-episode "
                "human-clarification interaction proposal"
            )
        if int(proposal.parameters.get("question_index", -1)) != int(
            question_index
        ):
            raise ValueError(
                "recovery attempt question_index does not match proposal"
            )
        for evidence_id in produced_evidence_ids:
            item = self.evidence_store.get(evidence_id)
            if (
                item.episode_id != str(episode_id)
                or item.step != int(step)
                or item.step < proposal.step
                or evidence_id in proposal.evidence_ids
                or item.source_modality
                != EvidenceModality.HUMAN_FEEDBACK
                or int(item.provenance.get("question_index", -1))
                != int(question_index)
                or item.observation.get("question")
                != proposal.parameters.get("question")
            ):
                raise ValueError(
                    "recovery attempt evidence must be the matching "
                    "post-proposal human answer"
                )
        for hypothesis_id in hypothesis_ids:
            hypothesis = self.hypothesis_store.get(hypothesis_id)
            if hypothesis.episode_id != str(episode_id):
                raise ValueError(
                    "recovery attempt hypothesis episode mismatch"
                )
        if (
            proposal.uncertainty_state_id is not None
            and proposal.uncertainty_state_id not in hypothesis_ids
        ):
            raise ValueError(
                "recovery attempt does not reference proposal uncertainty"
            )
        attempt = RecoveryAttempt(
            recovery_attempt_id=(
                f"recovery:{episode_id}:{step}:human_clarification:"
                f"{question_index}"
            ),
            episode_id=str(episode_id),
            step=int(step),
            action="request_human_clarification",
            expected_information_or_recovery=(
                "obtain a replacement for the unreliable instruction "
                "landmark"
            ),
            status=RecoveryAttemptStatus.COMPLETED,
            produced_evidence_ids=produced_evidence_ids,
            hypothesis_ids=hypothesis_ids,
            proposal_id=proposal_id,
        )
        self.recovery_attempt_store.append(attempt)
        return attempt

    def finalize_action_outcome(
        self,
        *,
        episode_id: str,
        proposal_id: str,
        end_step: int,
        observations: Dict[str, Any],
        outcome_status: OutcomeStatus,
    ) -> None:
        pending = self._pending_proposals.get(str(episode_id))
        if pending is None or pending.proposal_id != str(proposal_id):
            raise ValueError(
                "typed outcome must finalize the current pending proposal"
            )
        self._finalize_pending(
            episode_id=str(episode_id),
            end_step=int(end_step),
            observations=observations,
            outcome_status=outcome_status,
        )

    def record_dialogue_validation(
        self,
        *,
        outcome: Any,
        turn: Any,
        episode_id: str,
        step: int,
        boundary: str,
        observation: Dict[str, Any],
    ):
        item = self.adapter.dialogue_validation_to_evidence(
            outcome=outcome,
            turn=turn,
            episode_id=episode_id,
            step=step,
            sequence=len(self.evidence_store.ids_for_episode(episode_id)),
            boundary=boundary,
            observation=observation,
        )
        self.evidence_store.append(item)
        remains_provisional = (
            str(outcome.fact_status) == "provisional"
            and str(outcome.next_action) == "gather_evidence"
        )
        update_hypothesis = (
            self.hypothesis_store.retain_instruction_mismatch
            if remains_provisional
            else self.hypothesis_store.resolve_instruction_mismatch
        )
        update_args = {
            "episode_id": episode_id,
            "step": step,
            "evidence_ids": (item.evidence_id,),
        }
        if not remains_provisional:
            update_args["validation_succeeded"] = bool(outcome.success)
        state, transition = update_hypothesis(
            **update_args
        )
        return item, state, transition

    def finalize_episode(
        self,
        *,
        episode_id: str,
        end_step: int,
        metrics: Dict[str, Any],
    ) -> None:
        proposal = self._pending_proposals.get(str(episode_id))
        if proposal is None:
            return
        is_stop = proposal.action.upper() == "STOP"
        success = bool(metrics.get("success"))
        status = (
            OutcomeStatus.MATCHED
            if is_stop and success
            else OutcomeStatus.VIOLATED
            if is_stop and not success
            else OutcomeStatus.INCONCLUSIVE
        )
        self._finalize_pending(
            episode_id=str(episode_id),
            end_step=int(end_step),
            observations={
                "boundary": "episode_end",
                "metrics": metrics,
            },
            outcome_status=status,
        )

    def drain_finalized_outcomes(self) -> Tuple[OutcomeObservation, ...]:
        outcomes = tuple(self._finalized_outcomes)
        self._finalized_outcomes.clear()
        return outcomes

    def drain_finalized_envelopes(
        self,
    ) -> Tuple[
        EvidenceEnvelope | EnforcedEvidenceEnvelope,
        ...,
    ]:
        envelopes = tuple(self._finalized_envelopes)
        self._finalized_envelopes.clear()
        return envelopes

    def _finalize_pending(
        self,
        *,
        episode_id: str,
        end_step: int,
        observations: Dict[str, Any],
        outcome_status: OutcomeStatus,
    ) -> None:
        proposal = self._pending_proposals.pop(str(episode_id), None)
        if proposal is None:
            return
        current_ids = self.evidence_store.ids_for_episode(episode_id)
        prior_ids = set(proposal.evidence_ids)
        outcome = OutcomeObservation(
            outcome_id=f"outcome:{proposal.proposal_id}",
            proposal_id=proposal.proposal_id,
            episode_id=str(episode_id),
            start_step=proposal.step,
            end_step=int(end_step),
            observations=observations,
            outcome_status=outcome_status,
            evidence_ids=tuple(
                evidence_id
                for evidence_id in current_ids
                if evidence_id not in prior_ids
            ),
        )
        self.outcome_store.append(outcome)
        self._finalized_outcomes.append(outcome)
        initial_envelope = self._envelopes_by_proposal.pop(
            proposal.proposal_id
        )
        self._finalized_envelopes.append(
            replace(initial_envelope, outcome_ref=outcome.outcome_id)
        )


def load_run_identity(trace_path: str) -> Tuple[str, str]:
    """Resolve Run and Experiment IDs from the canonical run manifest."""
    path = Path(trace_path)
    run_dir = path.parent.parent
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return run_dir.name or "unscoped", "UNREGISTERED"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    run_id = str(manifest.get("run_id") or run_dir.name)
    experiment_id = str(
        manifest.get("experiment_id")
        or manifest.get("run", {}).get("protocol_id")
        or "UNREGISTERED"
    )
    return run_id, experiment_id


# Backward-compatible R1 name. New integrations should use the mode-neutral
# builder name because the same envelope boundary now supports shadow mode.
ObserveOnlyEnvelopeBuilder = EvidenceEnvelopeBuilder
