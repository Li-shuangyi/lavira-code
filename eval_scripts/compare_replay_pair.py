#!/usr/bin/env python3
"""Compare a detector-only replay source with a recovery treatment trace."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DECISION_EVENTS = {"language_action_decision", "vision_action_decision"}


def load_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def decision_payload(event: dict[str, Any]) -> dict[str, Any]:
    key = "decision" if event["event"] == "language_action_decision" else "bbox"
    payload = dict(event[key])
    payload.pop("_decision_replay", None)
    return payload


def decisions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if row.get("event") in DECISION_EVENTS]


def decision_summary(event: dict[str, Any]) -> dict[str, Any]:
    payload = decision_payload(event)
    return {
        "action": payload.get("action"),
        "direction": payload.get("direction"),
        "target": payload.get("target"),
    }


def first_event_step(rows: list[dict[str, Any]], event: str) -> int | None:
    return next((row["step"] for row in rows if row.get("event") == event), None)


def final_metrics(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    ends = [row.get("metrics") for row in rows if row.get("event") == "episode_end"]
    return ends[-1] if ends else None


def compare_pair(
    control_rows: list[dict[str, Any]],
    treatment_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    boundary = first_event_step(treatment_rows, "decision_replay_disabled")
    if boundary is None:
        raise ValueError("Treatment trace has no decision_replay_disabled event")

    control_decisions = decisions(control_rows)
    treatment_decisions = decisions(treatment_rows)
    treatment_prefix = [
        row for row in treatment_decisions if row["step"] <= boundary
    ]
    control_prefix = control_decisions[: len(treatment_prefix)]

    mismatches = []
    for index, (control, treatment) in enumerate(
        zip(control_prefix, treatment_prefix)
    ):
        same = (
            control["event"] == treatment["event"]
            and control["step"] == treatment["step"]
            and decision_payload(control) == decision_payload(treatment)
            and control.get("todo_list_after")
            == treatment.get("todo_list_after")
        )
        if not same:
            mismatches.append(
                {
                    "index": index,
                    "control_event": control["event"],
                    "control_step": control["step"],
                    "treatment_event": treatment["event"],
                    "treatment_step": treatment["step"],
                }
            )

    treatment_live = [
        row for row in treatment_decisions if row["step"] > boundary
    ]
    control_after = control_decisions[len(treatment_prefix) :]
    first_divergence = None
    first_behavior_divergence = None
    for control, treatment in zip(control_after, treatment_live):
        diverged = (
            control["event"] != treatment["event"]
            or control["step"] != treatment["step"]
            or decision_payload(control) != decision_payload(treatment)
        )
        if diverged and first_divergence is None:
            first_divergence = {
                "control_event": control["event"],
                "control_step": control["step"],
                "control_decision": decision_summary(control),
                "treatment_event": treatment["event"],
                "treatment_step": treatment["step"],
                "treatment_decision": decision_summary(treatment),
            }
        if first_behavior_divergence is None and (
            control["event"] != treatment["event"]
            or decision_summary(control) != decision_summary(treatment)
        ):
            first_behavior_divergence = {
                "control_event": control["event"],
                "control_step": control["step"],
                "control_decision": decision_summary(control),
                "treatment_event": treatment["event"],
                "treatment_step": treatment["step"],
                "treatment_decision": decision_summary(treatment),
            }

    return {
        "boundary_step": boundary,
        "detector_step_control": first_event_step(
            control_rows, "landmark_not_observed"
        ),
        "detector_step_treatment": first_event_step(
            treatment_rows, "landmark_not_observed"
        ),
        "recovery_step": first_event_step(
            treatment_rows, "landmark_mismatch_recovery_activated"
        ),
        "prefix_decisions_compared": len(treatment_prefix),
        "prefix_identical": (
            len(control_prefix) == len(treatment_prefix) and not mismatches
        ),
        "prefix_mismatches": mismatches,
        "control_decisions_after_boundary": len(control_after),
        "treatment_live_decisions": len(treatment_live),
        "first_divergence": first_divergence,
        "first_behavior_divergence": first_behavior_divergence,
        "control_complete": final_metrics(control_rows) is not None,
        "treatment_complete": final_metrics(treatment_rows) is not None,
        "control_metrics": final_metrics(control_rows),
        "treatment_metrics": final_metrics(treatment_rows),
    }


def markdown_report(result: dict[str, Any]) -> str:
    lines = [
        "# Paired Replay Comparison",
        "",
        f"- Boundary step: {result['boundary_step']}",
        f"- Prefix decisions compared: {result['prefix_decisions_compared']}",
        f"- Prefix identical: {result['prefix_identical']}",
        f"- Detector step (control/treatment): "
        f"{result['detector_step_control']}/{result['detector_step_treatment']}",
        f"- Recovery step: {result['recovery_step']}",
        f"- Treatment live decisions: {result['treatment_live_decisions']}",
        f"- Control complete: {result['control_complete']}",
        f"- Treatment complete: {result['treatment_complete']}",
        "",
        "## First divergence",
        "",
        "```json",
        json.dumps(result["first_divergence"], indent=2),
        "```",
        "",
        "## First behavioral divergence",
        "",
        "```json",
        json.dumps(result["first_behavior_divergence"], indent=2),
        "```",
        "",
        "## Metrics",
        "",
        "```json",
        json.dumps(
            {
                "control": result["control_metrics"],
                "treatment": result["treatment_metrics"],
            },
            indent=2,
        ),
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("control_trace", type=Path)
    parser.add_argument("treatment_trace", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    result = compare_pair(
        load_trace(args.control_trace),
        load_trace(args.treatment_trace),
    )
    report = markdown_report(result)
    if args.output:
        args.output.write_text(report)
    print(report)


if __name__ == "__main__":
    main()
