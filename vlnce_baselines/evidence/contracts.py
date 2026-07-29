"""L0 Data Contracts for evidence-driven navigation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, Optional, Tuple


SCHEMA_NAME = "mis_vln.evidence_envelope"
SCHEMA_VERSION = "1.0.0"


class DecisionKind(str, Enum):
    LANGUAGE_ACTION = "language_action"
    VISION_ACTION = "vision_action"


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

    def __post_init__(self) -> None:
        if self.mode == GateMode.OBSERVE_ONLY:
            if self.decision != GateDecision.ALLOW:
                raise ValueError(
                    "observe_only gate result must preserve the action"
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
