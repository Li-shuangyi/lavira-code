#!/usr/bin/env python3
"""Replay accepted R3 terminal facts through the R4 continuity producer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, Iterable, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.evidence.contracts import (
    DecisionKind,
    EvidenceRelation,
)
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
)
from vlnce_baselines.evidence.shadow_decision_gate import (
    InstructionMismatchShadowDecisionGate,
)


DEFAULT_TRACE = (
    PROJECT_ROOT
    / "artifacts"
    / "runs"
    / "reconstruction-r3-live-smoke-02"
    / "traces"
    / "episode_trace.jsonl"
)


def load_records(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def exactly_one(
    records: Iterable[Dict[str, Any]],
    *,
    event: str,
    step: int,
) -> Dict[str, Any]:
    matches = [
        record
        for record in records
        if record.get("event") == event
        and int(record.get("step", -1)) == step
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one {event} at step {step}, got {len(matches)}"
        )
    return matches[0]


def verify(trace_path: Path) -> Dict[str, Any]:
    records = load_records(trace_path)
    language = exactly_one(
        records,
        event="language_action_decision",
        step=251,
    )
    vision = exactly_one(
        records,
        event="vision_action_decision",
        step=252,
    )
    language_state = exactly_one(
        records,
        event="step_state",
        step=251,
    )
    vision_state = exactly_one(
        records,
        event="step_state",
        step=252,
    )

    if language["decision"].get("action") != "NAVIGATE":
        raise RuntimeError("R3 step-251 LA is no longer NAVIGATE")
    if vision["bbox"].get("action") != "STOP":
        raise RuntimeError("R3 step-252 VA is no longer STOP")
    intervening_actions = [
        record
        for record in records
        if record.get("event") == "action_execute"
        and int(language["step"]) < int(record.get("step", -1))
        < int(vision["step"])
    ]

    builder = EvidenceEnvelopeBuilder(
        run_id="r4-terminal-continuity-replay",
        experiment_id="R4-TERMINAL-CONTINUITY",
        gate_policy=InstructionMismatchShadowDecisionGate(
            policy_id="terminal_continuity_shadow_gate",
            policy_version="3.0.0-alpha.1",
        ),
        terminal_continuity_enabled=True,
    )
    builder.observe(
        decision=language["decision"],
        decision_kind=DecisionKind.LANGUAGE_ACTION,
        episode_id=str(language["episode_id"]),
        step=int(language["step"]),
        belief_id="belief:312:251:r4-replay",
        decision_context={
            "pose": language_state["pose"],
            "todo_list": language["todo_list_after"],
            "navigation_action_count": 0,
        },
    )
    _, envelope = builder.observe(
        decision=vision["bbox"],
        decision_kind=DecisionKind.VISION_ACTION,
        episode_id=str(vision["episode_id"]),
        step=int(vision["step"]),
        belief_id="belief:312:252:r4-replay",
        decision_context={
            "pose": vision_state["pose"],
            "navigation_action_count": len(intervening_actions),
        },
    )
    continuity_items = tuple(
        builder.evidence_store.get(evidence_id)
        for evidence_id in envelope.evidence_refs
        if ":terminal_continuity:" in evidence_id
    )
    if len(continuity_items) != 1:
        raise RuntimeError(
            "Expected exactly one terminal-continuity EvidenceItem"
        )
    item = continuity_items[0]
    if item.relation != EvidenceRelation.CONFLICTS:
        raise RuntimeError("R3 terminal continuity is not conflicting")
    if envelope.gate_result.reason_codes != (
        "terminal_continuity_conflict",
    ):
        raise RuntimeError("Shadow Gate did not surface continuity conflict")
    if envelope.gate_result.recommendation_applied:
        raise RuntimeError("R4 continuity recommendation changed runtime")

    return {
        "trace": str(trace_path),
        "language_step": language["step"],
        "vision_step": vision["step"],
        "language_action": language["decision"]["action"],
        "vision_action": vision["bbox"]["action"],
        "final_todo_status": (
            item.observation["final_todo_status"]
        ),
        "language_pose": item.observation["language_pose"],
        "vision_pose": item.observation["current_pose"],
        "pose_changed": item.observation["pose_changed"],
        "intervening_action_count": len(intervening_actions),
        "intervening_movement": (
            item.observation["intervening_movement"]
        ),
        "continuity_relation": item.relation.value,
        "gate_decision": envelope.gate_result.decision.value,
        "gate_reason_codes": list(
            envelope.gate_result.reason_codes
        ),
        "policy_version": envelope.gate_result.policy_version,
        "recommendation_applied": (
            envelope.gate_result.recommendation_applied
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--trace",
        type=Path,
        default=DEFAULT_TRACE,
    )
    args = parser.parse_args()
    print(json.dumps(verify(args.trace), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
