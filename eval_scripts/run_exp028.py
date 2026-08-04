#!/usr/bin/env python3
"""Verify the production panorama label-before-image binding at EXP-027 state."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from eval_scripts.run_exp027 import CONTEXTS, IMAGE_ROOT, grade_la
from vlnce_baselines.lavira_main import VLMReasoningAgent
from vlnce_baselines.utils.api import LaViRA_API


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = os.environ.get("LAVIRA_EXP_NAME", "exp028-panorama-direction-binding")
RUN_ROOT = ROOT / "artifacts" / "runs" / RUN_ID
REPETITIONS = 3


def panorama_frames() -> list[dict]:
    return [
        {"rgb": np.asarray(Image.open(IMAGE_ROOT / filename).convert("RGB"))}
        for filename in (
            "forward_000deg.png",
            "left_090deg.png",
            "behind_180deg.png",
            "right_270deg.png",
        )
    ]


def main() -> None:
    RUN_ROOT.mkdir(parents=True, exist_ok=False)
    (RUN_ROOT / "logs").mkdir()
    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = LaViRA_API(
        la_api_key=os.environ["LA_API_KEY"],
        la_base_url=os.environ["LA_BASE_URL"],
        la_model_name=os.environ["LA_MODEL_NAME"],
    )
    agent.decision_replay = None
    agent.latest_output = {}
    records = []
    for context_name, context in CONTEXTS.items():
        for repetition in range(1, REPETITIONS + 1):
            agent.todo_list = [
                {"content": "Walk forward along the red carpet", "status": "completed", "result": "Traversed the carpet."},
                {"content": "Stop at the sink", "status": "pending", "result": ""},
            ]
            visited = [
                {"step": 284, "description": "red-carpet route before the current corner"},
                {"step": 309, "panorama_frames": panorama_frames()},
            ]
            decision = agent.navigate_or_backtrack(
                "Walk forward along red carpet. Stop at the sink.",
                visited,
                expected_landmark="sink",
                mismatch_recovery_context=context,
            )
            payload = {
                **decision,
                "action": (
                    f"navigate to {decision.get('direction')}"
                    if decision.get("action") == "NAVIGATE"
                    else f"backtrack to {decision.get('waypoint')}"
                ),
            }
            record = {
                "context": context_name,
                "repetition": repetition,
                "decision": decision,
                "grades": grade_la(payload),
            }
            records.append(record)
            with (RUN_ROOT / "records.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(json.dumps(record, ensure_ascii=False), flush=True)
    summary = {
        "protocol_id": "EXP-028",
        "run_id": RUN_ID,
        "contexts": {
            name: {
                metric: sum(int(r["grades"][metric]) for r in records if r["context"] == name) / REPETITIONS
                for metric in records[0]["grades"]
            }
            for name in CONTEXTS
        },
    }
    (RUN_ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
