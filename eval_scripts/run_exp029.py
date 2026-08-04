#!/usr/bin/env python3
"""Verify production structured recovery context at EXP-027 direct terminal view."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.run_exp027 import build_va_messages, grade_va
from eval_scripts.run_exp026 import parse_json
from vlnce_baselines.injection.dialogue_recovery import (
    DialogueRecovery,
    ScriptedHumanHelpProvider,
)
from vlnce_baselines.utils.api import LaViRA_API


ROOT = Path(__file__).resolve().parents[1]
RUN_ID = os.environ.get("LAVIRA_EXP_NAME", "exp029-production-terminal-objective")
PROTOCOL_ID = os.environ.get("LAVIRA_PROTOCOL_ID", "EXP-029")
RUN_ROOT = ROOT / "artifacts" / "runs" / RUN_ID
REPETITIONS = 3


def main() -> None:
    RUN_ROOT.mkdir(parents=True, exist_ok=False)
    (RUN_ROOT / "logs").mkdir()
    dialogue = DialogueRecovery(
        "sink",
        ScriptedHumanHelpProvider("fire extinguisher"),
    )
    dialogue.ask_for_help()
    context = dialogue.prompt_context()
    model = LaViRA_API(
        la_api_key=os.environ["LA_API_KEY"],
        la_base_url=os.environ["LA_BASE_URL"],
        la_model_name=os.environ["LA_MODEL_NAME"],
        va_api_key=os.environ["VA_API_KEY"],
        va_base_url=os.environ["VA_BASE_URL"],
        va_model_name=os.environ["VA_MODEL_NAME"],
    )
    records = []
    for repetition in range(1, REPETITIONS + 1):
        raw = model.generate(build_va_messages(context), max_new_tokens=2048, temperature=0)
        payload = parse_json(raw)
        record = {
            "repetition": repetition,
            "payload": payload,
            "grades": grade_va(payload),
            "raw": raw,
        }
        records.append(record)
        with (RUN_ROOT / "records.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(json.dumps({"repetition": repetition, "grades": record["grades"]}), flush=True)
    summary = {
        "protocol_id": PROTOCOL_ID,
        "run_id": RUN_ID,
        "rates": {
            metric: sum(int(record["grades"][metric]) for record in records) / REPETITIONS
            for metric in records[0]["grades"]
        },
    }
    (RUN_ROOT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
