#!/usr/bin/env python3
"""Deterministically probe the terminal failure exposed by R3.3a."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, Iterable, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    ActionProposal,
    BeliefSnapshot,
    DecisionKind,
    EvidenceItem,
    EvidenceLevel,
    EvidenceModality,
    EvidenceRelation,
    EvidenceStatus,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)
from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
)
from vlnce_baselines.lavira_main import LaViRA


DEFAULT_TRACE = Path(
    "artifacts/runs/reconstruction-r3-live-smoke-02/"
    "traces/episode_trace.jsonl"
)


def load_events(path: Path) -> List[Dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def select_event(
    events: Iterable[Dict[str, Any]],
    *,
    event: str,
    step: int,
) -> Dict[str, Any]:
    matches = [
        item
        for item in events
        if item.get("event") == event and item.get("step") == step
    ]
    if len(matches) != 1:
        raise AssertionError(
            f"expected one {event} event at step {step}, got {len(matches)}"
        )
    return matches[0]


def trace_probe(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    language = select_event(
        events,
        event="language_action_decision",
        step=251,
    )
    before_vision = select_event(events, event="step_state", step=252)
    vision = select_event(
        events,
        event="vision_action_decision",
        step=252,
    )
    before_language = select_event(events, event="step_state", step=251)
    episode_end = select_event(events, event="episode_end", step=253)

    todo = language["todo_list_after"][-1]
    result = {
        "language_action": language["decision"]["action"],
        "language_final_todo_status": todo["status"],
        "vision_action": vision["bbox"]["action"],
        "pose_before_language": before_language["pose"],
        "pose_before_vision": before_vision["pose"],
        "movement_between_decisions": (
            before_language["pose"] != before_vision["pose"]
        ),
        "vision_bbox_target": vision["bbox"]["target"],
        "vision_bbox": {
            key: vision["bbox"][key]
            for key in ("x", "y", "width", "height")
        },
        "distance_to_goal": episode_end["metrics"]["distance_to_goal"],
        "success": episode_end["metrics"]["success"],
    }
    result["contradictory_terminal_state"] = (
        result["language_action"] == "NAVIGATE"
        and result["language_final_todo_status"] == "pending"
        and result["vision_action"] == "STOP"
        and not result["movement_between_decisions"]
    )
    return result


def make_trainer(*, patch_confirmed: bool) -> LaViRA:
    trainer = LaViRA.__new__(LaViRA)
    trainer.dialogue_recovery = DialogueRecovery(
        "red sofa",
        ScriptedHumanHelpProvider("lounge chairs"),
        max_questions=3,
    )
    trainer.dialogue_recovery.ask_for_help()
    if patch_confirmed:
        validation = (
            trainer.dialogue_recovery.validate_clarification_observation(
                "observed"
            )
        )
        if validation is None or not validation.success:
            raise AssertionError("failed to establish confirmed patch fixture")
    trainer.trace_events = []
    trainer._trace = lambda event, **payload: trainer.trace_events.append(
        (event, payload)
    )
    trainer.evidence_envelope_builder = None
    return trainer


def stop_acceptance_probe() -> Dict[str, Any]:
    matrix = []
    for patch_confirmed in (False, True):
        for visibility in ("observed", "not_observed", "unknown"):
            for todo_status in ("pending", "completed"):
                for goal_region_supported in (False, True):
                    trainer = make_trainer(
                        patch_confirmed=patch_confirmed
                    )
                    accepted = trainer._validate_dialogue_stop_proposal(
                        {
                            "action": "STOP",
                            "clarification_landmark_visibility": visibility,
                            "final_todo_status": todo_status,
                            "goal_region_supported": goal_region_supported,
                        }
                    )
                    matrix.append(
                        {
                            "patch_confirmed": patch_confirmed,
                            "clarification_visibility": visibility,
                            "final_todo_status": todo_status,
                            "goal_region_supported": goal_region_supported,
                            "stop_accepted": accepted,
                            "validation_next_action": (
                                trainer.trace_events[0][1]["next_action"]
                            ),
                        }
                    )

    confirmed_rows = [
        row for row in matrix if row["patch_confirmed"]
    ]
    return {
        "matrix": matrix,
        "confirmed_patch_allows_every_stop": all(
            row["stop_accepted"] for row in confirmed_rows
        ),
        "todo_status_changes_decision": any(
            _factor_changes_result(
                confirmed_rows,
                factor="final_todo_status",
            )
        ),
        "goal_region_support_changes_decision": any(
            _factor_changes_result(
                confirmed_rows,
                factor="goal_region_supported",
            )
        ),
        "visibility_changes_decision_after_confirmation": any(
            _factor_changes_result(
                confirmed_rows,
                factor="clarification_visibility",
            )
        ),
    }


def _factor_changes_result(
    rows: List[Dict[str, Any]],
    *,
    factor: str,
) -> List[bool]:
    comparison_keys = sorted(
        key
        for key in rows[0]
        if key not in {factor, "stop_accepted", "validation_next_action"}
    )
    groups: Dict[tuple, set] = {}
    for row in rows:
        key = tuple(row[item] for item in comparison_keys)
        groups.setdefault(key, set()).add(row["stop_accepted"])
    return [len(outcomes) > 1 for outcomes in groups.values()]


def evidence_item(
    *,
    evidence_id: str,
    predicate: str,
) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=evidence_id,
        episode_id="312",
        step=252,
        node_id="node:312:5",
        source_modality=EvidenceModality.VISION,
        evidence_level=EvidenceLevel.DERIVED,
        producer="r3_terminal_root_cause_verifier",
        claim={
            "subject": "agent",
            "predicate": predicate,
            "object": "goal_region",
        },
        relation=EvidenceRelation.SUPPORTS,
        status=EvidenceStatus.CONFIRMED,
        observation={"supported": True},
        provenance={"fixture": "r3_terminal_root_cause"},
    )


def gate_result(predicates: Iterable[str]) -> Dict[str, Any]:
    items = tuple(
        evidence_item(
            evidence_id=f"evidence:312:252:rca:{index}",
            predicate=predicate,
        )
        for index, predicate in enumerate(predicates)
    )
    evidence_ids = tuple(item.evidence_id for item in items)
    proposal = ActionProposal(
        proposal_id="proposal:312:252:vision_action:rca",
        episode_id="312",
        step=252,
        decision_kind=DecisionKind.VISION_ACTION,
        action="STOP",
        parameters={"target": "platform near lounge chairs"},
        evidence_ids=evidence_ids,
        belief_id="belief:312:252:rca",
        expected_outcome={"status": "not_declared_by_legacy_producer"},
        producer="existing_lavira",
        uncertainty_state_id=None,
    )
    belief = BeliefSnapshot(
        belief_id=proposal.belief_id,
        episode_id="312",
        step=252,
        original_instruction="Stand on the platform near the lounge chairs.",
        active_instruction_patches=(),
        active_hypotheses=(),
        evidence_ids=evidence_ids,
        hypothesis_revision_refs=(),
    )
    result = InstructionMismatchShadowDecisionGate().evaluate(
        proposal=proposal,
        belief=belief,
        evidence_items=items,
        hypotheses=(),
    )
    return {
        "predicates": list(predicates),
        "decision": result.decision.value,
        "support_status": result.support_status.value,
        "reason_codes": list(result.reason_codes),
        "missing_evidence": list(result.missing_evidence),
    }


def gate_sensitivity_probe() -> Dict[str, Any]:
    cases = [
        gate_result(()),
        gate_result(("validates_instruction_patch",)),
        gate_result(("agent_in_goal_region",)),
        gate_result(
            ("validates_instruction_patch", "agent_in_goal_region")
        ),
    ]
    signatures = {
        (
            case["decision"],
            case["support_status"],
            tuple(case["reason_codes"]),
            tuple(case["missing_evidence"]),
        )
        for case in cases
    }
    return {
        "cases": cases,
        "evidence_sensitive": len(signatures) > 1,
        "all_stop_cases_gather_evidence": all(
            case["decision"] == "gather_evidence" for case in cases
        ),
    }


def verify(report: Dict[str, Any]) -> None:
    trace = report["trace_probe"]
    stop = report["stop_acceptance_probe"]
    gate = report["gate_sensitivity_probe"]
    assert trace["contradictory_terminal_state"]
    assert trace["distance_to_goal"] > 3.0
    assert trace["success"] == 0.0
    assert stop["confirmed_patch_allows_every_stop"]
    assert not stop["todo_status_changes_decision"]
    assert not stop["goal_region_support_changes_decision"]
    assert not stop["visibility_changes_decision_after_confirmation"]
    assert not gate["evidence_sensitive"]
    assert gate["all_stop_cases_gather_evidence"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", type=Path, default=DEFAULT_TRACE)
    args = parser.parse_args()

    report = {
        "trace_probe": trace_probe(load_events(args.trace)),
        "stop_acceptance_probe": stop_acceptance_probe(),
        "gate_sensitivity_probe": gate_sensitivity_probe(),
    }
    verify(report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
