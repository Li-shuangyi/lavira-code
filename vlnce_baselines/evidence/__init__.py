"""Versioned evidence contracts, stores, adapters, and gate policies."""

from .contracts import (
    ActionExecution,
    ActionProposal,
    BeliefSnapshot,
    LandmarkBelief,
    LandmarkBeliefSet,
    LandmarkBeliefType,
    DecisionGateResult,
    EnforcedEvidenceEnvelope,
    EvidenceItem,
    EvidenceEnvelope,
    ExecutedAction,
    HypothesisState,
    HypothesisRevisionRef,
    HypothesisTransition,
    OutcomeObservation,
    RecoveryAttempt,
    TerminalContinuityContext,
    TerminalTodoStatus,
    TerminalEnforcedEvidenceEnvelope,
    TerminalVerificationRequest,
    NormalizedBoundingBox,
    VisualGoalRegionObservation,
    CameraIntrinsics,
    DepthSample,
    GoalRegionGeometryObservation,
    MapCell,
)
from .belief_store import BeliefStore
from .evidence_store import EvidenceStore
from .evidence_selection import (
    DecisionTimeEvidenceSelectionPolicy,
    EvidenceSelectionAudit,
)
from .hypothesis_store import HypothesisStore
from .outcome_store import OutcomeStore
from .recovery_attempt_store import RecoveryAttemptStore
from .envelope_builder import (
    EvidenceEnvelopeBuilder,
    ObserveOnlyEnvelopeBuilder,
)
from .shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from .landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from .landmark_belief_assessor import LandmarkBeliefAssessor
from .landmark_context_evidence import LandmarkContextEvidenceProducer
from .schema_consumer import (
    EnvelopeConsumerPolicy,
    EnvelopeSchemaConsumer,
    SchemaConsumptionAudit,
    UnsupportedEnvelopeSchema,
)
from .selective_enforcement import (
    EnforcementEvaluation,
    EnforcementPolicyError,
    InstructionMismatchSelectiveDecisionGate,
    SelectiveEnforcementDispatcher,
    SelectiveEnforcementEvaluator,
)
from .terminal_continuity import TerminalContinuityProducer
from .visual_goal_region import VisualGoalRegionProducer
from .goal_region_geometry import GoalRegionGeometryBinder
from .goal_region_projection import GoalRegionProjector
from .goal_region_depth_sampler import GoalRegionDepthSampler
from .terminal_perception_parser import (
    ParsedTerminalPerception,
    TerminalPerceptionParser,
)
from .terminal_evidence_aggregator import TerminalEvidenceAggregator
from .terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from .terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)

__all__ = [
    "ActionExecution",
    "ActionProposal",
    "BeliefSnapshot",
    "LandmarkBelief",
    "LandmarkBeliefSet",
    "LandmarkBeliefType",
    "LandmarkBeliefAssessor",
    "BeliefStore",
    "DecisionGateResult",
    "EnforcedEvidenceEnvelope",
    "EvidenceItem",
    "EvidenceEnvelope",
    "EvidenceEnvelopeBuilder",
    "EvidenceStore",
    "DecisionTimeEvidenceSelectionPolicy",
    "EvidenceSelectionAudit",
    "ExecutedAction",
    "HypothesisState",
    "HypothesisRevisionRef",
    "HypothesisStore",
    "HypothesisTransition",
    "OutcomeObservation",
    "OutcomeStore",
    "ObserveOnlyEnvelopeBuilder",
    "RecoveryAttempt",
    "RecoveryAttemptStore",
    "TerminalContinuityContext",
    "TerminalContinuityProducer",
    "TerminalTodoStatus",
    "TerminalEnforcedEvidenceEnvelope",
    "TerminalVerificationRequest",
    "NormalizedBoundingBox",
    "VisualGoalRegionObservation",
    "VisualGoalRegionProducer",
    "CameraIntrinsics",
    "DepthSample",
    "GoalRegionGeometryBinder",
    "GoalRegionGeometryObservation",
    "GoalRegionProjector",
    "GoalRegionDepthSampler",
    "ParsedTerminalPerception",
    "TerminalPerceptionParser",
    "TerminalEvidenceAggregator",
    "TerminalSelectiveDecisionGate",
    "TerminalStopEnforcementDispatcher",
    "MapCell",
    "InstructionMismatchShadowDecisionGate",
    "LandmarkConflictEvidenceAggregator",
    "EnvelopeConsumerPolicy",
    "EnvelopeSchemaConsumer",
    "SchemaConsumptionAudit",
    "UnsupportedEnvelopeSchema",
    "EnforcementEvaluation",
    "EnforcementPolicyError",
    "InstructionMismatchSelectiveDecisionGate",
    "SelectiveEnforcementDispatcher",
    "SelectiveEnforcementEvaluator",
]
