"""L1 version-aware consumption policy for Evidence Envelope records."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional, Tuple

from .contracts import (
    DecisionKind,
    ENFORCED_SCHEMA_VERSION,
    RECOVERY_SCHEMA_VERSION,
    SCHEMA_NAME,
    SCHEMA_VERSION,
    SHADOW_SCHEMA_VERSION,
    TERMINAL_ENFORCED_SCHEMA_VERSION,
)


class EnvelopeConsumerPolicy(str, Enum):
    AUTHORITATIVE = "authoritative"
    OBSERVABILITY = "observability"


class UnsupportedEnvelopeSchema(ValueError):
    pass


@dataclass(frozen=True)
class SchemaConsumptionAudit:
    schema_name: Optional[str]
    schema_version: Optional[str]
    decision_kind: Optional[str]
    action: str
    reason: str


class EnvelopeSchemaConsumer:
    """Dispatch exact schema versions or reject/skip them explicitly."""

    DEFAULT_ROUTES = {
        SCHEMA_VERSION: (
            DecisionKind.LANGUAGE_ACTION.value,
            DecisionKind.VISION_ACTION.value,
        ),
        SHADOW_SCHEMA_VERSION: (
            DecisionKind.LANGUAGE_ACTION.value,
            DecisionKind.VISION_ACTION.value,
        ),
        RECOVERY_SCHEMA_VERSION: (
            DecisionKind.RECOVERY_ACTION.value,
            DecisionKind.INTERACTION_ACTION.value,
        ),
        ENFORCED_SCHEMA_VERSION: (
            DecisionKind.RECOVERY_ACTION.value,
            DecisionKind.INTERACTION_ACTION.value,
        ),
        TERMINAL_ENFORCED_SCHEMA_VERSION: (
            DecisionKind.VISION_ACTION.value,
        ),
    }

    def __init__(
        self,
        *,
        policy: EnvelopeConsumerPolicy,
        supported_versions: Tuple[str, ...],
    ) -> None:
        self.policy = EnvelopeConsumerPolicy(policy)
        self.supported_versions = tuple(supported_versions)
        self.audits: list[SchemaConsumptionAudit] = []

    def consume(
        self,
        record: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        schema_name = record.get("schema_name")
        schema_version = record.get("schema_version")
        proposal = record.get("proposal")
        decision_kind = (
            proposal.get("decision_kind")
            if isinstance(proposal, dict)
            else None
        )
        proposal_action = (
            proposal.get("action")
            if isinstance(proposal, dict)
            else None
        )
        reason = self._unsupported_reason(
            schema_name=schema_name,
            schema_version=schema_version,
            decision_kind=decision_kind,
            proposal_action=proposal_action,
        )
        if reason is None:
            return record
        if self.policy == EnvelopeConsumerPolicy.AUTHORITATIVE:
            raise UnsupportedEnvelopeSchema(reason)
        self.audits.append(
            SchemaConsumptionAudit(
                schema_name=schema_name,
                schema_version=schema_version,
                decision_kind=decision_kind,
                action="skipped",
                reason=reason,
            )
        )
        return None

    def _unsupported_reason(
        self,
        *,
        schema_name: Any,
        schema_version: Any,
        decision_kind: Any,
        proposal_action: Any,
    ) -> Optional[str]:
        if schema_name != SCHEMA_NAME:
            return f"unsupported schema_name: {schema_name!r}"
        if schema_version not in self.supported_versions:
            return f"unsupported schema_version: {schema_version!r}"
        allowed_kinds = self.DEFAULT_ROUTES.get(schema_version)
        if allowed_kinds is None:
            return f"no exact route for schema_version: {schema_version!r}"
        if decision_kind not in allowed_kinds:
            return (
                f"decision_kind {decision_kind!r} is invalid for "
                f"schema_version {schema_version!r}"
            )
        if (
            schema_version == TERMINAL_ENFORCED_SCHEMA_VERSION
            and str(proposal_action).upper() != "STOP"
        ):
            return (
                f"action {proposal_action!r} is invalid for "
                f"schema_version {schema_version!r}"
            )
        return None
