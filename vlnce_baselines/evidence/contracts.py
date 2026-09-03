"""L0 Data Contracts for evidence-driven navigation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import math
from typing import Any, Dict, Optional, Tuple


SCHEMA_NAME = "mis_vln.evidence_envelope"
SCHEMA_VERSION = "1.0.0"
SHADOW_SCHEMA_VERSION = "1.1.0"
RECOVERY_SCHEMA_VERSION = "1.2.0"
ENFORCED_SCHEMA_VERSION = "2.0.0"
TERMINAL_ENFORCED_SCHEMA_VERSION = "3.0.0"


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


class LandmarkBeliefType(str, Enum):
    ROUTE_LANDMARK_EXPECTED = "route_landmark_expected"
    OBSERVATION_FRONTIER_GROUNDED = "observation_frontier_grounded"
    BOUNDED_VISUAL_VERIFICATION_COMPLETE = (
        "bounded_visual_verification_complete"
    )
    EXPECTED_LANDMARK_MISMATCH = "expected_landmark_mismatch"
    ACTION_RELEVANT_AMBIGUITY = "action_relevant_ambiguity"
    AUTONOMOUS_DISCRIMINATOR_AVAILABLE = (
        "autonomous_discriminator_available"
    )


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


class TerminalTodoStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    UNKNOWN = "unknown"


class TerminalProximity(str, Enum):
    NEAR = "near"
    FAR = "far"
    UNKNOWN = "unknown"


class ExecutionDisposition(str, Enum):
    EXECUTED = "executed"
    DEFERRED = "deferred"
    REJECTED = "rejected"
    NOT_EVALUATED = "not_evaluated"


class TerminalFinalDisposition(str, Enum):
    EVIDENCE_SUPPORTED = "evidence_supported"
    BEST_EFFORT_RESIDUAL_UNCERTAINTY = "best_effort_residual_uncertainty"
    VERIFICATION_CONTRADICTED = "terminal_verification_contradicted"
    VERIFICATION_SAFE_FAILURE = "terminal_verification_safe_failure"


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
class LandmarkBelief:
    belief_type: LandmarkBeliefType
    assessment: HypothesisAssessment
    supporting_evidence_ids: Tuple[str, ...] = ()
    conflicting_evidence_ids: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LandmarkBeliefSet:
    belief_id: str
    episode_id: str
    objective_id: str
    route_version: int
    spatial_revision: int
    landmark: str
    beliefs: Tuple[LandmarkBelief, ...]

    def assessment(self, belief_type: LandmarkBeliefType) -> HypothesisAssessment:
        matches = tuple(
            belief.assessment
            for belief in self.beliefs
            if belief.belief_type is belief_type
        )
        if len(matches) != 1:
            raise ValueError(f"missing or duplicate landmark belief: {belief_type.value}")
        return matches[0]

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
class TerminalContinuityContext:
    preceding_language_step: int
    preceding_language_action: str
    final_todo_status: TerminalTodoStatus
    language_pose: Optional[Tuple[float, float, float]]
    current_pose: Optional[Tuple[float, float, float]]
    language_action_count: Optional[int] = None
    current_action_count: Optional[int] = None
    language_translation_count: Optional[int] = None
    current_translation_count: Optional[int] = None
    terminal_occupancy_supported: bool = False
    incomplete_prior_todo_indexes: Tuple[int, ...] = ()


@dataclass(frozen=True)
class NormalizedBoundingBox:
    """Image-space box using the terminal prompt's 0..1000 coordinates."""

    x1: int
    y1: int
    x2: int
    y2: int

    def __post_init__(self) -> None:
        coordinates = (self.x1, self.y1, self.x2, self.y2)
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in coordinates
        ):
            raise ValueError("bounding-box coordinates must be numeric")
        if any(value < 0 or value > 1000 for value in coordinates):
            raise ValueError(
                "bounding-box coordinates must be normalized to 0..1000"
            )
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("bounding box must have positive area")

    def to_tuple(self) -> Tuple[int, int, int, int]:
        return (self.x1, self.y1, self.x2, self.y2)


@dataclass(frozen=True)
class VisualGoalRegionObservation:
    """Structured image evidence without an image-only occupancy inference."""

    landmark_label: str
    landmark_visible: bool
    landmark_bbox: Optional[NormalizedBoundingBox]
    goal_region_label: str
    goal_region_visible: bool
    goal_region_bbox: Optional[NormalizedBoundingBox]
    image_alone_proves_agent_in_goal_region: bool
    source_image_sha256: str


@dataclass(frozen=True)
class DepthSample:
    """One image pixel with a metric depth measurement."""

    pixel_x: int
    pixel_y: int
    depth_m: float

    def __post_init__(self) -> None:
        if (
            isinstance(self.pixel_x, bool)
            or isinstance(self.pixel_y, bool)
            or not isinstance(self.pixel_x, int)
            or not isinstance(self.pixel_y, int)
        ):
            raise ValueError("depth-sample pixels must be integers")
        if self.pixel_x < 0 or self.pixel_y < 0:
            raise ValueError("depth-sample pixels cannot be negative")
        if not math.isfinite(self.depth_m) or self.depth_m <= 0:
            raise ValueError("depth_m must be finite and positive")


@dataclass(frozen=True)
class CameraIntrinsics:
    """Pinhole camera parameters needed for deterministic projection."""

    fx: float
    fy: float
    cx: float
    cy: float

    def __post_init__(self) -> None:
        values = (self.fx, self.fy, self.cx, self.cy)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("camera intrinsics must be finite")
        if self.fx <= 0 or self.fy <= 0:
            raise ValueError("camera focal lengths must be positive")


@dataclass(frozen=True, order=True)
class MapCell:
    """A row/column address in the persistent metric map."""

    row: int
    column: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.row, bool)
            or isinstance(self.column, bool)
            or not isinstance(self.row, int)
            or not isinstance(self.column, int)
        ):
            raise ValueError("map-cell coordinates must be integers")
        if self.row < 0 or self.column < 0:
            raise ValueError("map-cell coordinates cannot be negative")


@dataclass(frozen=True)
class GoalRegionGeometryObservation:
    """Inputs for binding one visual region to persistent map geometry."""

    observation_id: str
    goal_region_label: str
    source_visual_evidence_id: str
    source_image_sha256: str
    depth_samples: Tuple[DepthSample, ...]
    camera_intrinsics: CameraIntrinsics
    camera_pose: Tuple[float, float, float]
    current_agent_pose: Tuple[float, float, float]
    map_resolution_cm: int
    map_shape: Tuple[int, int]
    traversable_cells: Tuple[MapCell, ...]
    agent_radius_m: float = 0.0
    reliable_far_threshold_m: Optional[float] = None

    def __post_init__(self) -> None:
        if not self.observation_id or not self.goal_region_label:
            raise ValueError("geometry observation identity cannot be empty")
        if not self.source_visual_evidence_id:
            raise ValueError("source visual evidence must be identified")
        if self.map_resolution_cm <= 0:
            raise ValueError("map resolution must be positive")
        if not math.isfinite(self.agent_radius_m) or self.agent_radius_m < 0:
            raise ValueError("agent radius must be finite and nonnegative")
        if (
            self.reliable_far_threshold_m is not None
            and (
                not math.isfinite(self.reliable_far_threshold_m)
                or self.reliable_far_threshold_m <= 0
            )
        ):
            raise ValueError("far threshold must be finite and positive")
        if (
            len(self.map_shape) != 2
            or self.map_shape[0] <= 0
            or self.map_shape[1] <= 0
        ):
            raise ValueError("map shape must contain two positive dimensions")
        for pose in (self.camera_pose, self.current_agent_pose):
            if len(pose) != 3 or not all(math.isfinite(v) for v in pose):
                raise ValueError("poses must contain three finite values")
        for cell in self.traversable_cells:
            if (
                cell.row >= self.map_shape[0]
                or cell.column >= self.map_shape[1]
            ):
                raise ValueError("traversable cell lies outside map")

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
    supporting_evidence_ids: Tuple[str, ...] = ()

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
class TerminalVerificationRequest:
    """One bounded request for additional terminal evidence."""

    request_id: str
    proposal_id: str
    episode_id: str
    step: int
    required_predicates: Tuple[str, ...]
    reason_codes: Tuple[str, ...]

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


@dataclass(frozen=True)
class TerminalEnforcedEvidenceEnvelope:
    """Schema-3 authority record restricted to a vision STOP candidate."""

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
    schema_version: str = TERMINAL_ENFORCED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_name != SCHEMA_NAME:
            raise ValueError("terminal envelope must use canonical schema")
        if self.schema_version != TERMINAL_ENFORCED_SCHEMA_VERSION:
            raise ValueError("terminal envelope requires schema 3.0.0")
        if (
            self.proposal.decision_kind != DecisionKind.VISION_ACTION
            or self.proposal.action.upper() != "STOP"
        ):
            raise ValueError(
                "terminal enforcement is restricted to vision STOP"
            )
        if self.gate_result.mode != GateMode.ENFORCED:
            raise ValueError(
                "terminal envelope requires an enforced GateResult"
            )
        if self.proposal.proposal_id != self.gate_result.proposal_id:
            raise ValueError("gate result must reference STOP candidate")
        if self.proposal.proposal_id != self.execution.proposal_id:
            raise ValueError("execution must reference STOP candidate")
        if self.proposal.belief_id != self.belief_ref:
            raise ValueError("belief_ref must match proposal belief")
        if self.proposal.evidence_ids != self.evidence_refs:
            raise ValueError("evidence_refs must match proposal evidence")
        if not self.gate_result.recommendation_applied:
            raise ValueError(
                "terminal disposition requires applied Gate authority"
            )
        executed = self.execution.executed_action
        if executed is not None and (
            executed.action != self.proposal.action
            or executed.parameters != self.proposal.parameters
        ):
            raise ValueError("executed STOP must match candidate identity")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
