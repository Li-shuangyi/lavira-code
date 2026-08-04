#!/usr/bin/env python3
"""Run the precommitted fixed-image R4 VA payload conformance probe."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import sys

from openai import OpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from eval_scripts.run_r3_va_terminal_ablation import (
    load_jsonl,
    original_prompt,
    reconstructed_context,
    source_rgb_png,
)
from vlnce_baselines.evidence.terminal_perception_parser import (
    TerminalPerceptionParser,
)
from vlnce_baselines.utils.prompts import terminal_evidence_va_suffix

PROTOCOL_PATH = Path(
    "experiment_protocols/reconstruction_r4_va_payload_conformance.json"
)
OUTPUT_DIR = Path(
    "artifacts/experiments/RECONSTRUCTION-R4-VA-PAYLOAD-CONFORMANCE"
)
RESULTS_PATH = OUTPUT_DIR / "results.jsonl"
SUMMARY_PATH = OUTPUT_DIR / "summary.json"
TRACE_PATH = Path(
    "artifacts/runs/reconstruction-r3-live-smoke-02/"
    "traces/episode_trace.jsonl"
)


def parse_json_object(raw: str) -> dict:
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("response contains no JSON object")
    return json.loads(raw[start : end + 1])


def request_content(prompt: str, image_png: bytes) -> list:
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


def evaluate_contract(parsed: dict, image_sha256: str) -> dict:
    action = str(parsed.get("action", "")).upper()
    if action == "NAVIGATE":
        conforms = parsed.get("terminal_evidence") is None
        return {
            "action": action,
            "conforms": conforms,
            "parser_valid": None,
            "target_matches_region": None,
            "reason": (
                "navigate_omits_terminal_evidence"
                if conforms
                else "navigate_included_terminal_evidence"
            ),
        }
    if action != "STOP":
        return {
            "action": action,
            "conforms": False,
            "parser_valid": False,
            "target_matches_region": False,
            "reason": "unknown_action",
        }
    try:
        terminal = parsed.get("terminal_evidence")
        TerminalPerceptionParser().parse(
            payload=terminal,
            image_width=640,
            image_height=480,
            source_image_sha256=image_sha256,
        )
        parser_valid = True
    except (TypeError, ValueError):
        terminal = parsed.get("terminal_evidence")
        parser_valid = False
    region = (
        terminal.get("goal_region_label")
        if isinstance(terminal, dict)
        else None
    )
    target_matches = parsed.get("target") == region
    return {
        "action": action,
        "conforms": parser_valid and target_matches,
        "parser_valid": parser_valid,
        "target_matches_region": target_matches,
        "reason": (
            "stop_contract_valid"
            if parser_valid and target_matches
            else "stop_contract_invalid"
        ),
    }


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    image_png = source_rgb_png()
    image_sha256 = hashlib.sha256(image_png).hexdigest()
    context = reconstructed_context(load_jsonl(TRACE_PATH))
    prompt = (
        original_prompt(context)
        + terminal_evidence_va_suffix(True)
    )
    audit = {
        "protocol_sha256": hashlib.sha256(
            PROTOCOL_PATH.read_bytes()
        ).hexdigest(),
        "image_sha256": image_sha256,
        "prompt_sha256": hashlib.sha256(
            prompt.encode("utf-8")
        ).hexdigest(),
        "call_budget": protocol["call_budget"],
    }
    if "--execute" not in sys.argv:
        print(json.dumps(audit, indent=2, sort_keys=True))
        return
    required = ("VA_API_KEY", "VA_BASE_URL", "VA_MODEL_NAME")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"missing required environment: {missing}")
    if os.environ["VA_MODEL_NAME"] != protocol["model"]:
        raise RuntimeError("VA_MODEL_NAME does not match protocol")
    if RESULTS_PATH.exists() or SUMMARY_PATH.exists():
        raise RuntimeError("result artifacts already exist")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    client = OpenAI(
        api_key=os.environ["VA_API_KEY"],
        base_url=os.environ["VA_BASE_URL"],
        timeout=120.0,
        max_retries=0,
    )
    results = []
    for replicate in range(1, protocol["replicates"] + 1):
        response = client.chat.completions.create(
            model=protocol["model"],
            messages=[
                {
                    "role": "user",
                    "content": request_content(prompt, image_png),
                }
            ],
            max_tokens=4096,
            temperature=protocol["temperature"],
        )
        raw = response.choices[0].message.content or ""
        parsed = parse_json_object(raw)
        contract = evaluate_contract(parsed, image_sha256)
        usage = response.usage
        item = {
            "replicate": replicate,
            "model": response.model,
            "raw_response": raw,
            "parsed": parsed,
            "contract": contract,
            "usage": {
                "prompt_tokens": int(usage.prompt_tokens or 0),
                "completion_tokens": int(usage.completion_tokens or 0),
                "total_tokens": int(usage.total_tokens or 0),
            },
        }
        results.append(item)
        with RESULTS_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, sort_keys=True) + "\n")
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": "complete",
        "model": protocol["model"],
        "temperature": protocol["temperature"],
        "call_count": len(results),
        "json_parse_successes": len(results),
        "contract_conformant_responses": sum(
            item["contract"]["conforms"] for item in results
        ),
        "actions": [
            item["contract"]["action"] for item in results
        ],
        "contracts": [
            item["contract"] for item in results
        ],
        "accepted": all(
            item["contract"]["conforms"] for item in results
        ),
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
        "audit": audit,
    }
    SUMMARY_PATH.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
