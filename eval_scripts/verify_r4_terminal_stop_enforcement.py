#!/usr/bin/env python3
"""Verify the bounded R4 STOP authority state machine."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
    ExecutionDisposition,
    TerminalEnforcedEvidenceEnvelope,
)
from vlnce_baselines.evidence.terminal_evidence_aggregator import (
    TerminalEvidenceAggregator,
)
from vlnce_baselines.evidence.terminal_stop_dispatcher import (
    TerminalStopEnforcementDispatcher,
)
from vlnce_baselines.evidence.terminal_stop_policy import (
    TerminalSelectiveDecisionGate,
)
from vlnce_baselines.workflows.terminal_stop_enforcement_workflow import (
    TerminalStopEnforcementWorkflow,
)


REGION = "poolside standing surface"


def source_item(
    sequence: int,
    *,
    producer: str,
    predicate: str,
    subject: str,
    object_: str,
) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"evidence:312:252:source:{sequence}",
        episode_id="312",
        step=252,
        node_id="node:312:terminal",
        source_modality=EvidenceModality.EXECUTION,
        evidence_level=EvidenceLevel.DERIVED,
        producer=producer,
        claim={
            "subject": subject,
            "predicate": predicate,
            "object": object_,
        },
        relation=EvidenceRelation.SUPPORTS,
        status=EvidenceStatus.PROVISIONAL,
        observation={},
        provenance={},
    )


def supported_bundle() -> tuple:
    visual = source_item(
        0,
        producer="visual_goal_region_producer",
        predicate="identified_in_image",
        subject=REGION,
        object_="episode:312:image",
    )
    geometry_provenance = {
        "source_visual_evidence_id": visual.evidence_id,
    }
    reachable = EvidenceItem(
        **{
            **source_item(
                1,
                producer="goal_region_geometry_binder",
                predicate="goal_region_reachable",
                subject=REGION,
                object_="episode:312:terminal",
            ).__dict__,
            "provenance": geometry_provenance,
        }
    )
    occupancy = EvidenceItem(
        **{
            **source_item(
                2,
                producer="goal_region_geometry_binder",
                predicate="agent_in_goal_region",
                subject="agent",
                object_=REGION,
            ).__dict__,
            "provenance": geometry_provenance,
        }
    )
    continuity = source_item(
        3,
        producer="terminal_continuity_producer",
        predicate="supports_terminal_transition",
        subject="la_va_terminal_continuity",
        object_="episode:312:terminal",
    )
    sources = (visual, reachable, occupancy, continuity)
    aggregate = TerminalEvidenceAggregator().aggregate(
        episode_id="312",
        step=252,
        sequence=4,
        goal_region_label=REGION,
        evidence_items=sources,
    )
    return sources + (aggregate,)


def proposal(sequence: int, evidence_items=()) -> ActionProposal:
    return ActionProposal(
        proposal_id=f"proposal:312:{252 + sequence}:vision:{sequence}",
        episode_id="312",
        step=252 + sequence,
        decision_kind=DecisionKind.VISION_ACTION,
        action="STOP",
        parameters={"target": REGION},
        evidence_ids=tuple(item.evidence_id for item in evidence_items),
        belief_id=f"belief:312:stop:{sequence}",
        expected_outcome={},
        producer="verification_fixture",
    )


def verify() -> dict:
    workflow = TerminalStopEnforcementWorkflow(
        gate=TerminalSelectiveDecisionGate(),
        dispatcher=TerminalStopEnforcementDispatcher(),
    )
    directives = [
        workflow.evaluate_stop(
            proposal=proposal(sequence),
            evidence_items=(),
        )
        for sequence in range(3)
    ]
    expected = (
        ExecutionDisposition.DEFERRED,
        ExecutionDisposition.DEFERRED,
        ExecutionDisposition.REJECTED,
    )
    if tuple(item.execution.disposition for item in directives) != expected:
        raise RuntimeError("unsupported STOP disposition matrix changed")
    if directives[0].verification_request is None:
        raise RuntimeError("first STOP did not request verification")
    if directives[1].verification_request is not None:
        raise RuntimeError("second STOP requested duplicate verification")
    metrics = workflow.apply_terminal_result(
        {"success": 1.0, "spl": 1.0, "sdtw": 1.0},
        directive=directives[2],
    )
    if metrics.get("terminal_reason") != (
        "terminal_evidence_budget_exhausted"
    ):
        raise RuntimeError("third STOP did not become ordinary failure")

    evidence = supported_bundle()
    supported_proposal = proposal(0, evidence)
    supported_workflow = TerminalStopEnforcementWorkflow(
        gate=TerminalSelectiveDecisionGate(),
        dispatcher=TerminalStopEnforcementDispatcher(),
    )
    supported = supported_workflow.evaluate_stop(
        proposal=supported_proposal,
        evidence_items=evidence,
    )
    if supported.execution.disposition != ExecutionDisposition.EXECUTED:
        raise RuntimeError("supported STOP did not execute")
    envelope = TerminalEnforcedEvidenceEnvelope(
        run_id="r4-stop-enforcement-verifier",
        experiment_id="R4-STOP-ENFORCEMENT",
        episode_id="312",
        step=252,
        proposal=supported_proposal,
        belief_ref=supported_proposal.belief_id,
        evidence_refs=supported_proposal.evidence_ids,
        gate_result=supported.gate_result,
        execution=supported.execution,
    )

    return {
        "unsupported_dispositions": [
            item.execution.disposition.value for item in directives
        ],
        "verification_requests": [
            item.verification_request is not None for item in directives
        ],
        "deferral_counts": [
            item.deferral_count for item in directives
        ],
        "third_terminal_reason": directives[2].terminal_reason,
        "third_metrics": metrics,
        "supported_disposition": (
            supported.execution.disposition.value
        ),
        "supported_budget_counts": {
            "deferrals": supported.deferral_count,
            "verifications": supported.verification_count,
        },
        "schema_version": envelope.schema_version,
        "navigate_authority": "shadow_only",
    }


def main() -> None:
    print(json.dumps(verify(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
