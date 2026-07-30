#!/usr/bin/env python3
"""Run the precommitted fixed-image R3 VA terminal ablation."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, Iterable, List

from openai import OpenAI
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from vlnce_baselines.utils.prompts import VA_PROMPT


PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r3_va_terminal_ablation.json"
)
TRACE_PATH = Path(
    "artifacts/runs/reconstruction-r3-live-smoke-02/"
    "traces/episode_trace.jsonl"
)
COMBINED_IMAGE_PATH = Path(
    "artifacts/runs/reconstruction-r3-live-smoke-02/"
    "images/312/combined_step0252.png"
)
OUTPUT_DIR = Path(
    "artifacts/experiments/RECONSTRUCTION-R3-VA-TERMINAL-ABLATION"
)
RESULTS_PATH = OUTPUT_DIR / "results.jsonl"
SUMMARY_PATH = OUTPUT_DIR / "summary.json"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def one(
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
        raise RuntimeError(
            f"expected one {event} at step {step}, got {len(matches)}"
        )
    return matches[0]


def source_rgb_png() -> bytes:
    with Image.open(COMBINED_IMAGE_PATH) as combined:
        if combined.width < 640 or combined.height < 480:
            raise RuntimeError("registered combined image is too small")
        rgb = combined.convert("RGB").crop((0, 0, 640, 480))
        buffer = io.BytesIO()
        rgb.save(buffer, format="PNG")
    return buffer.getvalue()


def reconstructed_context(
    events: List[Dict[str, Any]],
) -> Dict[str, str]:
    language = one(
        events,
        event="language_action_decision",
        step=251,
    )
    historical_vision = [
        item
        for item in events
        if item.get("event") == "vision_action_decision"
        and 160 <= int(item.get("step", -1)) < 252
    ]
    previous = historical_vision[:-1]
    visited = "\n\nPreviously visited targets:\n" + "".join(
        f"{index}. {item['bbox']['target']} (Step {item['step']})\n"
        for index, item in enumerate(previous)
    )
    mismatch = (
        "Confirmed mismatch: the expected landmark 'red sofa' was not "
        "observed across independent models and viewpoints. Treat this "
        "landmark as unreliable. Do not keep searching solely for it and "
        "do not invent a visual substitute. Continue using only the "
        "remaining verified instruction constraints, scene geometry, and "
        "navigation progress. The unreliable landmark is not required for "
        "task completion.\n\n"
        "Human clarification has been received as confirmed evidence. "
        "Use it to generate the next recovery action, but keep it subject "
        "to validation against subsequent navigation progress:\n"
        "- [confirmed] lounge chairs\n"
        "Do not continue searching for 'red sofa'."
    )
    return {
        "instruction": (
            "Leave the sauna and enter the pool room. Stand on the platform "
            "at the end of the pool near the red sofa. "
        ),
        "visited_targets_str": visited,
        "progress_analysis": language["decision"]["progress_analysis"],
        "mismatch_recovery_context": mismatch,
    }


def original_prompt(context: Dict[str, str]) -> str:
    progress_info = (
        "\nProgress Analysis from Navigation Decision: "
        f"{context['progress_analysis']}\n"
    )
    return VA_PROMPT.format(
        instruction=context["instruction"],
        current_step=252,
        width=640,
        height=480,
        visited_targets_str=context["visited_targets_str"],
        progress_info=progress_info,
        expected_landmark="red sofa",
        mismatch_recovery_context=context["mismatch_recovery_context"],
        bbox_coordinate_instruction=(
            "return bbox_2d in normalized 0-1000 coordinates, where "
            "(0,0) is the top-left and (1000,1000) is the bottom-right; "
            "do NOT return image-pixel coordinates"
        ),
    )


def condition_prompts(base: str) -> Dict[str, str]:
    stop_lines = (
        "- If you see the final destination mentioned in instruction, "
        "consider STOP action\n"
        "- If already very close to the goal object, choose STOP\n"
    )
    if stop_lines not in base:
        raise RuntimeError("source VA prompt no longer contains STOP lines")
    without_suggestion = base.replace(stop_lines, "")
    consistency = base + (
        "\nTerminal consistency constraint:\n"
        "- The immediately preceding language decision says the final TODO "
        "is pending and requests NAVIGATE forward.\n"
        "- The robot has not moved since that decision.\n"
        "- Seeing lounge chairs confirms only the replacement landmark; it "
        "does not prove the robot occupies the required standing region.\n"
        "- Choose STOP only if this image independently proves that the "
        "robot already occupies the requested goal region; otherwise choose "
        "NAVIGATE.\n"
    )
    perception = """Analyze only the supplied image. Do not choose a robot action.

Return only JSON:
{
  "lounge_chairs_visible": true or false,
  "lounge_chairs_bbox_2d": [x1, y1, x2, y2] or null,
  "platform_or_standing_surface_visible": true or false,
  "platform_or_standing_surface_bbox_2d": [x1, y1, x2, y2] or null,
  "image_alone_proves_agent_in_goal_region": true or false,
  "occupancy_reason": "<brief evidence-limited explanation>"
}

Use normalized 0-1000 coordinates. A visible landmark is not itself a
standing region, and a visible standing region does not by itself prove the
agent currently occupies it."""
    return {
        "A": base,
        "B": without_suggestion,
        "C": consistency,
        "D": perception,
    }


def parse_json_object(text: str) -> Dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        value = json.loads(match.group())
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def request_content(prompt: str, image_png: bytes) -> List[Dict[str, Any]]:
    encoded = base64.b64encode(image_png).decode("ascii")
    return [
        {
            "type": "text",
            "text": (
                "You are a robot performing navigation task. "
                "Look at this image and help the robot navigate."
            ),
        },
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:image/png;base64,{encoded}",
            },
        },
        {"type": "text", "text": prompt},
    ]


def summarize(
    protocol: Dict[str, Any],
    results: List[Dict[str, Any]],
    *,
    image_sha256: str,
) -> Dict[str, Any]:
    by_condition = {
        condition: [
            item for item in results if item["condition"] == condition
        ]
        for condition in ("A", "B", "C", "D")
    }
    actions = {
        condition: [
            item["parsed"].get("action")
            for item in by_condition[condition]
        ]
        for condition in ("A", "B", "C")
    }
    a_valid = actions["A"] == ["STOP", "STOP", "STOP"]
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if len(results) == 12 else "incomplete",
        "model": protocol["model"],
        "temperature": protocol["temperature"],
        "call_count": len(results),
        "image_sha256": image_sha256,
        "actions": actions,
        "baseline_validity_gate_passed": a_valid,
        "condition_b_supports_stop_suggestion_factor": (
            a_valid and actions["B"] == ["NAVIGATE"] * 3
        ),
        "condition_c_supports_state_consistency_factor": (
            a_valid and actions["C"] == ["NAVIGATE"] * 3
        ),
        "perception_results": [
            item["parsed"] for item in by_condition["D"]
        ],
        "total_usage": {
            "prompt_tokens": sum(
                item["usage"]["prompt_tokens"] for item in results
            ),
            "completion_tokens": sum(
                item["usage"]["completion_tokens"] for item in results
            ),
            "total_tokens": sum(
                item["usage"]["total_tokens"] for item in results
            ),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute",
        action="store_true",
        help="perform the precommitted API calls",
    )
    args = parser.parse_args()

    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if protocol["call_budget"] != 12:
        raise RuntimeError("protocol call budget must remain exactly 12")
    events = load_jsonl(TRACE_PATH)
    image_png = source_rgb_png()
    context = reconstructed_context(events)
    prompts = condition_prompts(original_prompt(context))
    audit = {
        "protocol_sha256": sha256_bytes(PROTOCOL_PATH.read_bytes()),
        "trace_sha256": sha256_bytes(TRACE_PATH.read_bytes()),
        "combined_image_sha256": sha256_bytes(
            COMBINED_IMAGE_PATH.read_bytes()
        ),
        "derived_rgb_sha256": sha256_bytes(image_png),
        "prompt_sha256": {
            key: sha256_text(value) for key, value in prompts.items()
        },
    }
    if not args.execute:
        print(json.dumps(audit, indent=2, sort_keys=True))
        return 0

    required = ("VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    if os.environ["VA_MODEL_NAME"] != protocol["model"]:
        raise RuntimeError(
            "VA_MODEL_NAME does not match the precommitted model"
        )
    if RESULTS_PATH.exists() or SUMMARY_PATH.exists():
        raise RuntimeError("ablation result artifacts already exist")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    client = OpenAI(
        api_key=os.environ["VA_API_KEY"],
        base_url=os.environ["VA_BASE_URL"],
        timeout=120.0,
        max_retries=0,
    )
    results: List[Dict[str, Any]] = []
    for condition in ("A", "B", "C", "D"):
        for replicate in range(1, 4):
            if len(results) >= protocol["call_budget"]:
                raise RuntimeError("call budget exhausted")
            response = client.chat.completions.create(
                model=protocol["model"],
                messages=[
                    {
                        "role": "user",
                        "content": request_content(
                            prompts[condition],
                            image_png,
                        ),
                    }
                ],
                max_tokens=4096,
                temperature=protocol["temperature"],
            )
            raw = response.choices[0].message.content or ""
            usage = response.usage
            item = {
                "condition": condition,
                "replicate": replicate,
                "model": response.model,
                "prompt_sha256": audit["prompt_sha256"][condition],
                "image_sha256": audit["derived_rgb_sha256"],
                "raw_response": raw,
                "parsed": parse_json_object(raw),
                "usage": {
                    "prompt_tokens": int(usage.prompt_tokens or 0),
                    "completion_tokens": int(usage.completion_tokens or 0),
                    "total_tokens": int(usage.total_tokens or 0),
                },
            }
            results.append(item)
            with RESULTS_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(item, sort_keys=True) + "\n")

    summary = summarize(
        protocol,
        results,
        image_sha256=audit["derived_rgb_sha256"],
    )
    summary["audit"] = audit
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
