"""L0 Data Contracts for evidence-driven navigation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, Optional, Tuple


SCHEMA_NAME = "mis_vln.evidence_envelope"
SCHEMA_VERSION = "1.0.0"
SHADOW_SCHEMA_VERSION = "1.1.0"
RECOVERY_SCHEMA_VERSION = "1.2.0"
ENFORCED_SCHEMA_VERSION = "2.0.0"


class DecisionKind(str, Enum):
    LANGUAGE_ACTION = "language_action"
    VISION_ACTION = "vision_action"
    RECOVERY_ACTION = "recovery_action"
    INTERACTION_ACTION = "interaction_action"


class GateMode(str, Enum):
    OBSERVE_ONLY = "observe_only"
    SHADOW = "shadow"
    ENFORCED = "enforced"


class GateDecision(str, Enum):
    ALLOW = "allow"
    GATHER_EVIDENCE = "gather_evidence"
    SUSPICIOUS = "suspicious"
    ASK = "ask"
    TERMINATE = "terminate"


class SupportStatus(str, Enum):
    SUFFICIENT = "sufficient"
    INSUFFICIENT = "insufficient"
    CONFLICTING = "conflicting"
    UNKNOWN = "unknown"


class EvidenceModality(str, Enum):
    LANGUAGE = "language"
    VISION = "vision"
    GEOMETRY = "geometry"
    EXECUTION = "execution"
    HUMAN_FEEDBACK = "human_feedback"


class EvidenceLevel(str, Enum):
    ATOMIC = "atomic"
    AGGREGATED = "aggregated"
    DERIVED = "derived"


class EvidenceRelation(str, Enum):
    SUPPORTS = "supports"
    CONFLICTS = "conflicts"
    UNKNOWN = "unknown"


class EvidenceStatus(str, Enum):
    PROVISIONAL = "provisional"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class HypothesisType(str, Enum):
    INSUFFICIENT_OBSERVATION = "insufficient_observation"
    INTENT_AMBIGUITY = "intent_ambiguity"
    INSTRUCTION_MISMATCH = "instruction_mismatch"
    WRONG_ROUTE_BRANCH = "wrong_route_branch"
    PATH_OBSTRUCTION = "path_obstruction"
    NAVIGATION_STAGNATION = "navigation_stagnation"
    CAPABILITY_INSUFFICIENCY = "capability_insufficiency"


class HypothesisAssessment(str, Enum):
    INCONCLUSIVE = "inconclusive"
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"


class HypothesisLifecycle(str, Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"


class HypothesisTransitionType(str, Enum):
    OPENED = "opened"
    ASSESSMENT_UPDATED = "assessment_updated"
    RESOLVED = "resolved"
    REOPENED = "reopened"


class OutcomeStatus(str, Enum):
    MATCHED = "matched"
    VIOLATED = "violated"
    INCONCLUSIVE = "inconclusive"
    NOT_EVALUATED = "not_evaluated"


class RecoveryAttemptStatus(str, Enum):
    PROPOSED = "proposed"
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_APPLICABLE = "not_applicable"


class ExecutionDisposition(str, Enum):
    EXECUTED = "executed"
    DEFERRED = "deferred"
    REJECTED = "rejected"
    NOT_EVALUATED = "not_evaluated"


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    episode_id: str
    step: int
    node_id: str
    source_modality: EvidenceModality
    evidence_level: EvidenceLevel
    producer: str
    claim: Dict[str, Any]
    relation: EvidenceRelation
    status: EvidenceStatus
    observation: Dict[str, Any]
    provenance: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class HypothesisState:
    hypothesis_id: str
    episode_id: str
    hypothesis_type: HypothesisType
    assessment: HypothesisAssessment
    lifecycle: HypothesisLifecycle
    supporting_evidence_ids: Tuple[str, ...]
    conflicting_evidence_ids: Tuple[str, ...]
    transition_ids: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class HypothesisTransition:
    transition_id: str
    hypothesis_id: str
    step: int
    transition_type: HypothesisTransitionType
    evidence_ids: Tuple[str, ...]
    from_assessment: Optional[HypothesisAssessment]
    to_assessment: HypothesisAssessment
    from_lifecycle: Optional[HypothesisLifecycle]
    to_lifecycle: HypothesisLifecycle

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class HypothesisRevisionRef:
    hypothesis_id: str
    through_transition_id: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BeliefSnapshot:
    belief_id: str
    episode_id: str
    step: int
    original_instruction: str
    active_instruction_patches: Tuple[Dict[str, Any], ...]
    active_hypotheses: Tuple[str, ...]
    evidence_ids: Tuple[str, ...]
    hypothesis_revision_refs: Tuple[HypothesisRevisionRef, ...] = ()

    def __post_init__(self) -> None:
        referenced_ids = tuple(
            ref.hypothesis_id for ref in self.hypothesis_revision_refs
        )
        if referenced_ids != self.active_hypotheses:
            raise ValueError(
                "hypothesis_revision_refs must exactly address "
                "active_hypotheses"
            )
        if any(
            not ref.through_transition_id
            for ref in self.hypothesis_revision_refs
        ):
            raise ValueError("through_transition_id must not be empty")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OutcomeObservation:
    outcome_id: str
    proposal_id: str
    episode_id: str
    start_step: int
    end_step: int
    observations: Dict[str, Any]
    outcome_status: OutcomeStatus
    evidence_ids: Tuple[str, ...]

    def __post_init__(self) -> None:
        if self.end_step < self.start_step:
            raise ValueError("outcome end_step cannot precede start_step")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RecoveryAttempt:
    recovery_attempt_id: str
    episode_id: str
    step: int
    action: str
    expected_information_or_recovery: str
    status: RecoveryAttemptStatus
    produced_evidence_ids: Tuple[str, ...]
    hypothesis_ids: Tuple[str, ...]
    proposal_id: Optional[str] = None
    schema_name: str = "mis_vln.recovery_attempt"
    schema_version: str = RECOVERY_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActionProposal:
    proposal_id: str
    episode_id: str
    step: int
    decision_kind: DecisionKind
    action: str
    parameters: Dict[str, Any]
    evidence_ids: Tuple[str, ...]
    belief_id: str
    expected_outcome: Dict[str, Any]
    producer: str
    uncertainty_state_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DecisionGateResult:
    proposal_id: str
    mode: GateMode
    decision: GateDecision
    support_status: SupportStatus
    reason_codes: Tuple[str, ...]
    missing_evidence: Tuple[str, ...]
    conflicting_evidence_ids: Tuple[str, ...]
    policy_id: str = "observe_only_passthrough"
    policy_version: str = "1.0.0"
    recommendation_applied: bool = False

    def __post_init__(self) -> None:
        if self.mode in {GateMode.OBSERVE_ONLY, GateMode.SHADOW}:
            if self.recommendation_applied:
                raise ValueError(
                    f"{self.mode.value} recommendation cannot be applied"
                )
        if self.mode == GateMode.OBSERVE_ONLY:
            if self.decision != GateDecision.ALLOW:
                raise ValueError(
                    "observe_only gate result must preserve the action"
                )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExecutedAction:
    proposal_id: str
    action: str
    parameters: Dict[str, Any]
    executor: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ActionExecution:
    proposal_id: str
    disposition: ExecutionDisposition
    executed_action: Optional[ExecutedAction] = None
    reason_codes: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.disposition == ExecutionDisposition.EXECUTED:
            if self.executed_action is None:
                raise ValueError(
                    "executed disposition requires executed_action identity"
                )
            if self.executed_action.proposal_id != self.proposal_id:
                raise ValueError(
                    "executed action must reference the candidate proposal"
                )
        elif self.executed_action is not None:
            raise ValueError(
                f"{self.disposition.value} disposition cannot report an "
                "executed action"
            )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvidenceEnvelope:
    run_id: str
    experiment_id: str
    episode_id: str
    step: int
    proposal: ActionProposal
    belief_ref: str
    evidence_refs: Tuple[str, ...]
    gate_result: DecisionGateResult
    outcome_ref: Optional[str] = None
    schema_name: str = SCHEMA_NAME
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.gate_result.mode == GateMode.ENFORCED:
            raise ValueError(
                "schema 1.x envelope cannot contain an enforced GateResult"
            )
        if self.proposal.proposal_id != self.gate_result.proposal_id:
            raise ValueError("gate result must reference the envelope proposal")
        if self.proposal.belief_id != self.belief_ref:
            raise ValueError("belief_ref must match proposal.belief_id")
        if self.proposal.evidence_ids != self.evidence_refs:
            raise ValueError(
                "evidence_refs must match proposal.evidence_ids"
            )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EnforcedEvidenceEnvelope:
    """Schema-2 candidate record with an explicit runtime disposition."""

    run_id: str
    experiment_id: str
    episode_id: str
    step: int
    proposal: ActionProposal
    belief_ref: str
    evidence_refs: Tuple[str, ...]
    gate_result: DecisionGateResult
    execution: ActionExecution
    outcome_ref: Optional[str] = None
    schema_name: str = SCHEMA_NAME
    schema_version: str = ENFORCED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_name != SCHEMA_NAME:
            raise ValueError("enforced envelope must use the canonical schema")
        if self.schema_version != ENFORCED_SCHEMA_VERSION:
            raise ValueError(
                "enforced envelope must use exact schema version 2.0.0"
            )
        if self.proposal.decision_kind not in {
            DecisionKind.RECOVERY_ACTION,
            DecisionKind.INTERACTION_ACTION,
        }:
            raise ValueError(
                "enforcement is restricted to recovery/interaction "
                "boundaries"
            )
        if self.gate_result.mode != GateMode.ENFORCED:
            raise ValueError(
                "schema 2.0 envelope requires an enforced GateResult"
            )
        if self.proposal.proposal_id != self.gate_result.proposal_id:
            raise ValueError("gate result must reference the candidate")
        if self.proposal.proposal_id != self.execution.proposal_id:
            raise ValueError("execution must reference the candidate")
        if self.proposal.belief_id != self.belief_ref:
            raise ValueError("belief_ref must match proposal.belief_id")
        if self.proposal.evidence_ids != self.evidence_refs:
            raise ValueError(
                "evidence_refs must match proposal.evidence_ids"
            )

        disposition = self.execution.disposition
        if disposition == ExecutionDisposition.NOT_EVALUATED:
            if self.gate_result.recommendation_applied:
                raise ValueError(
                    "not_evaluated cannot report Gate authority as applied"
                )
        elif not self.gate_result.recommendation_applied:
            raise ValueError(
                f"{disposition.value} requires applied Gate authority"
            )

        executed_action = self.execution.executed_action
        if executed_action is not None:
            if executed_action.action != self.proposal.action:
                raise ValueError(
                    "executed action must match candidate action identity"
                )
            if executed_action.parameters != self.proposal.parameters:
                raise ValueError(
                    "executed action parameters must match the candidate"
                )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
