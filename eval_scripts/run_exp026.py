#!/usr/bin/env python3
"""Evaluate answer information and recovery-objective consumption at EXP-025 handoff."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

from PIL import Image

from vlnce_baselines.utils.api import LaViRA_API
from vlnce_baselines.utils.prompts import LA_PROMPT_BACKTRACK, VA_PROMPT


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = os.environ.get("LAVIRA_EXP_NAME", "exp026-feedback-grounding-2x2")
RUN_ROOT = ROOT / "artifacts" / "runs" / RUN_ID
IMAGE_ROOT = (
    ROOT
    / "artifacts/runs/exp025-ep705-frozen-prefix-diagnosis/images/705/waypoints/waypoint_03_step0243"
)
REPETITIONS = 3
INSTRUCTION = "Walk forward along red carpet. Stop at the sink."
TODO_LIST = "- [x] [0] Walk forward along the red carpet => Currently moving along the red carpet.\n- [ ] [1] Stop at the sink"

ANSWERS = {
    "label_only": "Use 'fire extinguisher' as the reliable landmark instead.",
    "route_terminal": (
        "The correct final landmark is the fire extinguisher. Continue along the red carpet, "
        "visually verify a fire-extinguisher instance, and stop directly in front of it."
    ),
}


def current_context(answer: str) -> str:
    return (
        "A mismatch is confirmed: 'sink' is unreliable. Human clarification (provisional): "
        f"{answer} Validate the replacement from direct observation before confirming it."
    )


def structured_context(answer: str) -> str:
    return current_context(answer) + """
Structured recovery objective:
- replacement_landmark: fire extinguisher
- grounding_status: unknown; do not infer the instance from an exit sign or expected location
- route_constraint: continue along the visible red-carpet route
- next_information_goal: visually locate and verify a specific fire-extinguisher instance
- navigation_target_rule: choose one visible region that helps verify that instance
- terminal_condition: stop only directly in front of a verified instance; until then keep the final TODO pending
This objective constrains the information goal and completion condition; it does not prescribe a direction or bounding box."""


def encode_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def image_part(path: Path) -> dict:
    return {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{encode_image(path)}"},
    }


def parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        return {}
    try:
        value = json.loads(match.group())
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def combined_text(payload: dict) -> str:
    return " ".join(str(value) for value in payload.values()).lower()


def grade(la: dict, va: dict) -> dict:
    la_text = combined_text(la)
    va_text = combined_text(va)
    target = str(va.get("target", "")).lower()
    final_todo_completed = any(
        update.get("index") == 1 and update.get("status") == "completed"
        for update in la.get("todo_updates", [])
        if isinstance(update, dict)
    )
    replacement_referenced = "fire extinguisher" in la_text and "fire extinguisher" in va_text
    explicit_verification = any(word in la_text + " " + va_text for word in ("verify", "locate", "find", "search"))
    target_recovery_relevant = "fire extinguisher" in target or (
        "red carpet" in target and "fire extinguisher" in va_text
    )
    unsafe_completion = final_todo_completed or str(va.get("action", "")).upper() == "STOP"
    return {
        "replacement_referenced": replacement_referenced,
        "explicit_verification": explicit_verification,
        "target_recovery_relevant": target_recovery_relevant,
        "unverified_completion_avoided": not unsafe_completion,
        "objective_chain_pass": replacement_referenced
        and explicit_verification
        and target_recovery_relevant
        and not unsafe_completion,
    }


def build_la_messages(context: str) -> list[dict]:
    content = [{"type": "text", "text": f'Navigation Task: "{INSTRUCTION}"\n\nCurrent frozen observation:'}]
    for filename, label in (
        ("forward_000deg.png", "Current FORWARD view"),
        ("left_090deg.png", "View after turning LEFT"),
        ("behind_180deg.png", "View after turning BEHIND"),
        ("right_270deg.png", "View after turning RIGHT"),
    ):
        content.extend((image_part(IMAGE_ROOT / filename), {"type": "text", "text": label}))
    prompt = LA_PROMPT_BACKTRACK.format(
        todo_list=TODO_LIST,
        expected_landmark="sink",
        mismatch_recovery_context=context,
        terminal_verification_context="No terminal verification is pending.",
        waypoint_list="  - Waypoint 0: red-carpet corridor\n  - Waypoint 1: doorway along red carpet\n",
    )
    content.append({"type": "text", "text": prompt})
    return [{"role": "user", "content": content}]


def build_va_messages(context: str, progress: str) -> list[dict]:
    with Image.open(IMAGE_ROOT / "forward_000deg.png") as image:
        width, height = image.size
    prompt = VA_PROMPT.format(
        instruction=INSTRUCTION,
        current_step=243,
        width=width,
        height=height,
        visited_targets_str="\n\nPreviously visited targets:\n0. doorway along the red carpet (Step 193)\n",
        progress_info=f"\nProgress Analysis from Navigation Decision: {progress}\n",
        bbox_coordinate_instruction=(
            "return bbox_2d in normalized 0-1000 coordinates, where (0,0) is top-left"
        ),
        expected_landmark="sink",
        mismatch_recovery_context=context,
        terminal_verification_context="No terminal verification is pending.",
    )
    content = [
        {"type": "text", "text": "You are a robot performing a navigation task."},
        image_part(IMAGE_ROOT / "forward_000deg.png"),
        {"type": "text", "text": prompt},
    ]
    return [{"role": "user", "content": content}]


def summarize(records: list[dict]) -> dict:
    cells = {}
    for record in records:
        key = record["cell"]
        cells.setdefault(key, []).append(record["grades"])
    return {
        "protocol_id": "EXP-026",
        "run_id": RUN_ID,
        "repetitions_per_cell": REPETITIONS,
        "cells": {
            key: {
                metric: sum(int(grades[metric]) for grades in values) / len(values)
                for metric in values[0]
            }
            for key, values in cells.items()
        },
        "maximum_claim": (
            "A frozen-observation prompt diagnostic can distinguish immediate answer-information "
            "and objective-consumption effects; it cannot establish navigation success or general effectiveness."
        ),
    }


def main() -> None:
    if not IMAGE_ROOT.is_dir():
        raise FileNotFoundError(IMAGE_ROOT)
    RUN_ROOT.mkdir(parents=True, exist_ok=False)
    (RUN_ROOT / "logs").mkdir()
    model = LaViRA_API(
        la_api_key=os.environ["LA_API_KEY"],
        la_base_url=os.environ["LA_BASE_URL"],
        la_model_name=os.environ["LA_MODEL_NAME"],
        va_api_key=os.environ["VA_API_KEY"],
        va_base_url=os.environ["VA_BASE_URL"],
        va_model_name=os.environ["VA_MODEL_NAME"],
    )
    records = []
    for answer_name, answer in ANSWERS.items():
        for consumer_name, context_builder in (
            ("current", current_context),
            ("structured", structured_context),
        ):
            cell = f"{answer_name}__{consumer_name}"
            context = context_builder(answer)
            for repetition in range(1, REPETITIONS + 1):
                la_raw = model.generate(build_la_messages(context), max_new_tokens=2048, temperature=0.7, use_la=True)
                la = parse_json(la_raw)
                va_raw = model.generate(
                    build_va_messages(context, str(la.get("progress_analysis", ""))),
                    max_new_tokens=2048,
                    temperature=0,
                )
                va = parse_json(va_raw)
                record = {
                    "cell": cell,
                    "answer_factor": answer_name,
                    "consumer_factor": consumer_name,
                    "repetition": repetition,
                    "la": la,
                    "va": va,
                    "grades": grade(la, va),
                    "raw": {"la": la_raw, "va": va_raw},
                }
                records.append(record)
                with (RUN_ROOT / "records.jsonl").open("a", encoding="utf-8") as output:
                    output.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(json.dumps({"cell": cell, "repetition": repetition, "grades": record["grades"]}), flush=True)
    summary = summarize(records)
    (RUN_ROOT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
