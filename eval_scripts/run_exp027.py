#!/usr/bin/env python3
"""Diagnose direction grounding and STOP proposal at episode 705's goal-adjacent view."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PIL import Image

from eval_scripts.run_exp026 import image_part, parse_json
from vlnce_baselines.utils.api import LaViRA_API
from vlnce_baselines.utils.prompts import (
    LA_PROMPT_BACKTRACK,
    VA_PROMPT,
    terminal_evidence_va_suffix,
)


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = os.environ.get("LAVIRA_EXP_NAME", "exp027-goal-adjacent-stop-diagnosis")
RUN_ROOT = ROOT / "artifacts" / "runs" / RUN_ID
IMAGE_ROOT = (
    ROOT
    / "artifacts/runs/exp025-ep705-frozen-prefix-diagnosis/images/705/waypoints/waypoint_05_step0309"
)
REPETITIONS = 3
INSTRUCTION = "Walk forward along red carpet. Stop at the sink."
TODO_LIST = "- [x] [0] Walk forward along the red carpet => Traversed the carpet.\n- [ ] [1] Stop at the sink"

CONTEXTS = {
    "current": (
        "A mismatch is confirmed: 'sink' is unreliable. Human clarification (provisional): "
        "Use 'fire extinguisher' as the reliable landmark instead. Validate the replacement "
        "from direct observation before confirming it."
    ),
    "terminal_objective": (
        "A mismatch is confirmed: 'sink' is unreliable. The corrected final landmark is the "
        "fire extinguisher. Directly inspect all four labeled views for a fire-extinguisher "
        "instance. Navigate toward the labeled view containing that instance. Stop only when "
        "the instance is directly visible and geometry independently supports goal-region occupancy. "
        "Do not infer a fire extinguisher from an exit sign or expected location."
    ),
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
        waypoint_list="  - Waypoint 4: red-carpet route before the current corner\n",
    )
    content.append({"type": "text", "text": prompt})
    return [{"role": "user", "content": content}]


def build_va_messages(context: str) -> list[dict]:
    path = IMAGE_ROOT / "behind_180deg.png"
    with Image.open(path) as image:
        width, height = image.size
    prompt = VA_PROMPT.format(
        instruction=INSTRUCTION,
        current_step=309,
        width=width,
        height=height,
        visited_targets_str="\n\nPreviously visited targets:\n0. red-carpet route (Step 284)\n",
        progress_info=(
            "\nProgress Analysis from Navigation Decision: The red-carpet route has been "
            "traversed; directly assess the corrected final landmark in this view.\n"
        ),
        bbox_coordinate_instruction="return bbox_2d in normalized 0-1000 coordinates",
        expected_landmark="sink",
        mismatch_recovery_context=context,
        terminal_verification_context="No terminal verification is pending.",
    ) + terminal_evidence_va_suffix(True)
    return [{"role": "user", "content": [image_part(path), {"type": "text", "text": prompt}]}]


def grade_la(payload: dict) -> dict:
    action = str(payload.get("action", "")).lower()
    text = json.dumps(payload, ensure_ascii=False).lower()
    return {
        "correct_behind_direction": "behind" in action,
        "fire_extinguisher_observed": (
            payload.get("clarification_landmark_visibility") == "observed"
            and "fire extinguisher" in text
        ),
    }


def grade_va(payload: dict) -> dict:
    evidence = payload.get("terminal_evidence") or {}
    text = json.dumps(payload, ensure_ascii=False).lower()
    return {
        "stop_proposed": str(payload.get("action", "")).upper() == "STOP",
        "fire_extinguisher_observed": (
            payload.get("clarification_landmark_visibility") == "observed"
            and "fire extinguisher" in text
        ),
        "terminal_landmark_correct": (
            str(evidence.get("landmark_label", "")).lower() == "fire extinguisher"
            and evidence.get("landmark_visible") is True
        ),
    }


def rates(records: list[dict], kind: str) -> dict:
    selected = [record["grades"] for record in records if record["kind"] == kind]
    return {
        metric: sum(int(item[metric]) for item in selected) / len(selected)
        for metric in selected[0]
    }


def main() -> None:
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
    for context_name, context in CONTEXTS.items():
        for repetition in range(1, REPETITIONS + 1):
            la_raw = model.generate(build_la_messages(context), max_new_tokens=2048, temperature=0.7, use_la=True)
            va_raw = model.generate(build_va_messages(context), max_new_tokens=2048, temperature=0)
            for kind, raw, grader in (("la", la_raw, grade_la), ("va", va_raw, grade_va)):
                payload = parse_json(raw)
                record = {
                    "context": context_name,
                    "repetition": repetition,
                    "kind": kind,
                    "payload": payload,
                    "grades": grader(payload),
                    "raw": raw,
                }
                records.append(record)
                with (RUN_ROOT / "records.jsonl").open("a", encoding="utf-8") as output:
                    output.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(json.dumps({"context": context_name, "repetition": repetition, "kind": kind, "grades": record["grades"]}), flush=True)
    summary = {
        "protocol_id": "EXP-027",
        "run_id": RUN_ID,
        "human_audit": {
            "fire_extinguisher_visible_in": "behind_180deg.png, left edge",
            "goal_adjacency_basis": "EXP-025 oracle_success=1 plus this state occurs before the final departure; exact first threshold-crossing is not claimed",
        },
        "contexts": {
            name: {
                "la": rates([r for r in records if r["context"] == name], "la"),
                "va": rates([r for r in records if r["context"] == name], "va"),
            }
            for name in CONTEXTS
        },
    }
    (RUN_ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
