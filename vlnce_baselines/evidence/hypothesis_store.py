"""L1 append-only transitions and current projections for hypotheses."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, Optional, Tuple

from .contracts import (
    HypothesisAssessment,
    HypothesisLifecycle,
    HypothesisState,
    HypothesisTransition,
    HypothesisTransitionType,
    HypothesisType,
)


class HypothesisStore:
    """Retain immutable transitions and derive the current hypothesis state."""

    def __init__(self) -> None:
        self._states: Dict[str, HypothesisState] = {}
        self._transitions: Dict[str, HypothesisTransition] = {}
        self._states_by_transition: Dict[str, HypothesisState] = {}

    def open_instruction_mismatch(
        self,
        *,
        episode_id: str,
        step: int,
        evidence_ids: Tuple[str, ...],
    ) -> Tuple[HypothesisState, HypothesisTransition]:
        hypothesis_id = f"hypothesis:{episode_id}:instruction_mismatch"
        existing = self._states.get(hypothesis_id)
        if existing is not None and existing.lifecycle == HypothesisLifecycle.ACTIVE:
            return self._append_assessment(
                state=existing,
                step=step,
                evidence_ids=evidence_ids,
            )

        transition_type = (
            HypothesisTransitionType.REOPENED
            if existing is not None
            else HypothesisTransitionType.OPENED
        )
        transition = self._new_transition(
            hypothesis_id=hypothesis_id,
            step=step,
            transition_type=transition_type,
            evidence_ids=evidence_ids,
            from_assessment=existing.assessment if existing else None,
            from_lifecycle=existing.lifecycle if existing else None,
            sequence=len(existing.transition_ids) if existing else 0,
        )
        state = HypothesisState(
            hypothesis_id=hypothesis_id,
            episode_id=str(episode_id),
            hypothesis_type=HypothesisType.INSTRUCTION_MISMATCH,
            assessment=HypothesisAssessment.SUPPORTED,
            lifecycle=HypothesisLifecycle.ACTIVE,
            supporting_evidence_ids=tuple(dict.fromkeys(evidence_ids)),
            conflicting_evidence_ids=(
                existing.conflicting_evidence_ids if existing else ()
            ),
            transition_ids=(
                (existing.transition_ids if existing else ())
                + (transition.transition_id,)
            ),
        )
        self._append(state, transition)
        return state, transition

    def _append_assessment(
        self,
        *,
        state: HypothesisState,
        step: int,
        evidence_ids: Tuple[str, ...],
    ) -> Tuple[HypothesisState, HypothesisTransition]:
        new_ids = tuple(
            evidence_id
            for evidence_id in evidence_ids
            if evidence_id not in state.supporting_evidence_ids
        )
        if not new_ids:
            return state, self._transitions[state.transition_ids[-1]]
        transition = self._new_transition(
            hypothesis_id=state.hypothesis_id,
            step=step,
            transition_type=HypothesisTransitionType.ASSESSMENT_UPDATED,
            evidence_ids=new_ids,
            from_assessment=state.assessment,
            from_lifecycle=state.lifecycle,
            sequence=len(state.transition_ids),
        )
        updated = replace(
            state,
            assessment=HypothesisAssessment.SUPPORTED,
            supporting_evidence_ids=state.supporting_evidence_ids + new_ids,
            transition_ids=state.transition_ids + (transition.transition_id,),
        )
        self._append(updated, transition)
        return updated, transition

    def resolve_instruction_mismatch(
        self,
        *,
        episode_id: str,
        step: int,
        evidence_ids: Tuple[str, ...],
        validation_succeeded: bool,
    ) -> Tuple[HypothesisState, HypothesisTransition]:
        hypothesis_id = f"hypothesis:{episode_id}:instruction_mismatch"
        state = self._states[hypothesis_id]
        if state.lifecycle != HypothesisLifecycle.ACTIVE:
            if (
                state.lifecycle == HypothesisLifecycle.RESOLVED
                and validation_succeeded
            ):
                transition = HypothesisTransition(
                    transition_id=(
                        f"transition:{hypothesis_id}:{step}:"
                        f"{len(state.transition_ids)}"
                    ),
                    hypothesis_id=hypothesis_id,
                    step=int(step),
                    transition_type=(
                        HypothesisTransitionType.ASSESSMENT_UPDATED
                    ),
                    evidence_ids=evidence_ids,
                    from_assessment=state.assessment,
                    to_assessment=HypothesisAssessment.SUPPORTED,
                    from_lifecycle=state.lifecycle,
                    to_lifecycle=state.lifecycle,
                )
                updated = replace(
                    state,
                    assessment=HypothesisAssessment.SUPPORTED,
                    supporting_evidence_ids=(
                        state.supporting_evidence_ids + evidence_ids
                    ),
                    transition_ids=(
                        state.transition_ids
                        + (transition.transition_id,)
                    ),
                )
                self._append(updated, transition)
                return updated, transition
            raise ValueError(
                f"cannot resolve inactive hypothesis: {hypothesis_id}"
            )
        assessment = (
            HypothesisAssessment.SUPPORTED
            if validation_succeeded
            else HypothesisAssessment.CONTRADICTED
        )
        transition = HypothesisTransition(
            transition_id=(
                f"transition:{hypothesis_id}:{step}:"
                f"{len(state.transition_ids)}"
            ),
            hypothesis_id=hypothesis_id,
            step=int(step),
            transition_type=HypothesisTransitionType.RESOLVED,
            evidence_ids=evidence_ids,
            from_assessment=state.assessment,
            to_assessment=assessment,
            from_lifecycle=state.lifecycle,
            to_lifecycle=HypothesisLifecycle.RESOLVED,
        )
        updated = replace(
            state,
            assessment=assessment,
            lifecycle=HypothesisLifecycle.RESOLVED,
            supporting_evidence_ids=(
                state.supporting_evidence_ids + evidence_ids
                if validation_succeeded
                else state.supporting_evidence_ids
            ),
            conflicting_evidence_ids=(
                state.conflicting_evidence_ids
                if validation_succeeded
                else state.conflicting_evidence_ids + evidence_ids
            ),
            transition_ids=state.transition_ids + (transition.transition_id,),
        )
        self._append(updated, transition)
        return updated, transition

    def retain_instruction_mismatch(
        self,
        *,
        episode_id: str,
        step: int,
        evidence_ids: Tuple[str, ...],
    ) -> Tuple[HypothesisState, HypothesisTransition]:
        hypothesis_id = f"hypothesis:{episode_id}:instruction_mismatch"
        state = self._states[hypothesis_id]
        if state.lifecycle != HypothesisLifecycle.ACTIVE:
            raise ValueError(
                f"cannot retain inactive hypothesis: {hypothesis_id}"
            )
        return self._append_assessment(
            state=state,
            step=step,
            evidence_ids=evidence_ids,
        )

    def _new_transition(
        self,
        *,
        hypothesis_id: str,
        step: int,
        transition_type: HypothesisTransitionType,
        evidence_ids: Tuple[str, ...],
        from_assessment: Optional[HypothesisAssessment],
        from_lifecycle: Optional[HypothesisLifecycle],
        sequence: int,
    ) -> HypothesisTransition:
        return HypothesisTransition(
            transition_id=f"transition:{hypothesis_id}:{step}:{sequence}",
            hypothesis_id=hypothesis_id,
            step=int(step),
            transition_type=transition_type,
            evidence_ids=evidence_ids,
            from_assessment=from_assessment,
            to_assessment=HypothesisAssessment.SUPPORTED,
            from_lifecycle=from_lifecycle,
            to_lifecycle=HypothesisLifecycle.ACTIVE,
        )

    def _append(
        self,
        state: HypothesisState,
        transition: HypothesisTransition,
    ) -> None:
        if transition.transition_id in self._transitions:
            raise ValueError(
                f"duplicate transition_id: {transition.transition_id}"
            )
        self._transitions[transition.transition_id] = transition
        self._states[state.hypothesis_id] = state
        self._states_by_transition[transition.transition_id] = state

    def active_ids_for_episode(self, episode_id: str) -> Tuple[str, ...]:
        return tuple(
            state.hypothesis_id
            for state in self._states.values()
            if state.episode_id == str(episode_id)
            and state.lifecycle == HypothesisLifecycle.ACTIVE
        )

    def get(self, hypothesis_id: str) -> HypothesisState:
        return self._states[hypothesis_id]

    def get_through(
        self,
        hypothesis_id: str,
        through_transition_id: str,
    ) -> HypothesisState:
        state = self._states_by_transition[through_transition_id]
        if state.hypothesis_id != hypothesis_id:
            raise ValueError(
                "through_transition_id belongs to a different hypothesis"
            )
        return state

    def transitions_for(
        self,
        hypothesis_id: str,
    ) -> Tuple[HypothesisTransition, ...]:
        state = self._states[hypothesis_id]
        return tuple(
            self._transitions[transition_id]
            for transition_id in state.transition_ids
        )
