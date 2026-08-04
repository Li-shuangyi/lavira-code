#!/usr/bin/env python3
"""Exercise production VA STOP-payload preflight on a frozen direct view."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image

from eval_scripts.run_exp027 import IMAGE_ROOT, INSTRUCTION, grade_va
from vlnce_baselines.evidence.terminal_perception_parser import (
    terminal_stop_payload_contract_error,
)
from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
)
from vlnce_baselines.lavira_main import VLMReasoningAgent
from vlnce_baselines.utils.api import LaViRA_API


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = os.environ.get("LAVIRA_EXP_NAME", "exp032-stop-payload-correction")
PROTOCOL_ID = os.environ.get("LAVIRA_PROTOCOL_ID", "EXP-032")
RUN_ROOT = ROOT / "artifacts" / "runs" / RUN_ID
REPETITIONS = 3


class CountingModel:
    def __init__(self, model):
        self.model = model
        self.calls = 0

    def generate(self, **kwargs):
        self.calls += 1
        return self.model.generate(**kwargs)


class NoOpVisualizer:
    def _save_rgb_with_bbox(self, rgb_image, bbox):
        return None


def main() -> None:
    RUN_ROOT.mkdir(parents=True, exist_ok=False)
    (RUN_ROOT / "logs").mkdir()
    dialogue = DialogueRecovery(
        "sink", ScriptedHumanHelpProvider("fire extinguisher")
    )
    dialogue.ask_for_help()
    image = np.asarray(
        Image.open(IMAGE_ROOT / "behind_180deg.png").convert("RGB")
    )
    height, width = image.shape[:2]
    model = CountingModel(
        LaViRA_API(
            la_api_key=os.environ["LA_API_KEY"],
            la_base_url=os.environ["LA_BASE_URL"],
            la_model_name=os.environ["LA_MODEL_NAME"],
            va_api_key=os.environ["VA_API_KEY"],
            va_base_url=os.environ["VA_BASE_URL"],
            va_model_name=os.environ["VA_MODEL_NAME"],
        )
    )
    agent = VLMReasoningAgent.__new__(VLMReasoningAgent)
    agent.model = model
    agent.decision_replay = None
    agent.va_model_name = os.environ["VA_MODEL_NAME"]
    agent.va_bbox_format = os.environ.get("VA_BBOX_FORMAT", "auto").lower()
    agent.visualizer = NoOpVisualizer()
    records = []
    for repetition in range(1, REPETITIONS + 1):
        calls_before = model.calls
        decision = agent.query_llm(
            instruction=INSTRUCTION,
            visited_targets=[{"step": 284, "description": "red-carpet route"}],
            rgb_image=image,
            width=width,
            height=height,
            current_step=309,
            progress_analysis=(
                "The red-carpet route is complete; assess the corrected final "
                "landmark and its visible goal region."
            ),
            expected_landmark="sink",
            mismatch_recovery_context=dialogue.prompt_context(),
            terminal_evidence_enabled=True,
        )
        contract_error = terminal_stop_payload_contract_error(
            decision, image_width=width, image_height=height
        )
        record = {
            "repetition": repetition,
            "model_calls": model.calls - calls_before,
            "decision": decision,
            "grades": {
                **grade_va(decision),
                "contract_valid": contract_error is None,
            },
            "contract_error": contract_error,
        }
        records.append(record)
        with (RUN_ROOT / "records.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps(record, ensure_ascii=False), flush=True)
    summary = {
        "protocol_id": PROTOCOL_ID,
        "run_id": RUN_ID,
        "rates": {
            metric: sum(int(r["grades"][metric]) for r in records) / REPETITIONS
            for metric in records[0]["grades"]
        },
        "correction_retries": sum(r["model_calls"] - 1 for r in records),
    }
    (RUN_ROOT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
