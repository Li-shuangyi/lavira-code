"""L1 observe-only Evidence Envelope builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

from .contracts import (
    DecisionGateResult,
    DecisionKind,
    EvidenceEnvelope,
    GateDecision,
    GateMode,
    SupportStatus,
)
from .legacy_adapter import LegacyDecisionAdapter


class ObserveOnlyEnvelopeBuilder:
    """Build an envelope and preserve the exact source decision object."""

    def __init__(
        self,
        run_id: str,
        experiment_id: str,
        adapter: LegacyDecisionAdapter = None,
    ) -> None:
        self.run_id = run_id
        self.experiment_id = experiment_id
        self.adapter = adapter or LegacyDecisionAdapter()
        self.sequence = 0

    def observe(
        self,
        *,
        decision: Dict[str, Any],
        decision_kind: DecisionKind,
        episode_id: str,
        step: int,
        belief_id: str,
    ) -> Tuple[Dict[str, Any], EvidenceEnvelope]:
        proposal = self.adapter.to_action_proposal(
            decision=decision,
            decision_kind=decision_kind,
            episode_id=episode_id,
            step=step,
            sequence=self.sequence,
            belief_id=belief_id,
        )
        self.sequence += 1
        gate_result = DecisionGateResult(
            proposal_id=proposal.proposal_id,
            mode=GateMode.OBSERVE_ONLY,
            decision=GateDecision.ALLOW,
            support_status=SupportStatus.UNKNOWN,
            reason_codes=("legacy_decision_observed",),
            missing_evidence=(),
            conflicting_evidence_ids=(),
        )
        envelope = EvidenceEnvelope(
            run_id=self.run_id,
            experiment_id=self.experiment_id,
            episode_id=str(episode_id),
            step=int(step),
            proposal=proposal,
            belief_ref=belief_id,
            evidence_refs=proposal.evidence_ids,
            gate_result=gate_result,
        )
        return decision, envelope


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
