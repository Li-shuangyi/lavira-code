#!/usr/bin/env python3
"""Derive EXP-123's canonical ep454 prefix from explicit frozen evidence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT


SOURCE = ROOT / "artifacts/experiments/EXP-100/prefixes/ep454-route-frontier.jsonl"
OUTPUT = ROOT / "artifacts/experiments/EXP-123/prefixes/ep454-canonical-route-frontier.jsonl"
MANIFEST = OUTPUT.with_suffix(".manifest.json")
SOURCE_SHA256 = "250b74e7047ac6ec150174007b0986ee1f809496e36576eacad8ed1b10887bf1"
GROUNDING_RESULT = (
    "Frozen evidence: step 34 observed the doll hutch at the route junction; "
    "step 39 recorded the bedroom entrance after the right-at-hutch transition."
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if sha256(SOURCE) != SOURCE_SHA256:
        raise RuntimeError("EXP123_SOURCE_PREFIX_MISMATCH")
    records = [
        json.loads(line)
        for line in SOURCE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    language_evidence = next(
        (
            record
            for record in records
            if record.get("event") == "language_action_decision"
            and record.get("step") == 34
            and (record.get("decision") or {}).get(
                "expected_landmark_visibility"
            )
            == "observed"
            and "doll hutch"
            in (record.get("decision") or {}).get("progress_analysis", "").lower()
        ),
        None,
    )
    vision_evidence = next(
        (
            record
            for record in records
            if record.get("event") == "vision_action_decision"
            and record.get("step") == 39
            and "bedroom"
            in (record.get("bbox") or {}).get("target", "").lower()
            and "already turned right"
            in (record.get("bbox") or {}).get("progress", "").lower()
        ),
        None,
    )
    if language_evidence is None or vision_evidence is None:
        raise RuntimeError("EXP123_PREREQUISITE_EVIDENCE_MISSING")

    corrected_records = 0
    for record in records:
        todos = record.get("todo_list_after")
        if not isinstance(todos, list) or len(todos) < 3:
            continue
        if (
            todos[1].get("content") == "Take a right at the doll hutch"
            and todos[1].get("status") != "completed"
            and todos[2].get("status") == "completed"
        ):
            todos[1]["status"] = "completed"
            todos[1]["result"] = GROUNDING_RESULT
            corrected_records += 1
    if corrected_records != 5:
        raise RuntimeError(
            f"EXP123_UNEXPECTED_CORRECTION_COUNT:{corrected_records}"
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    MANIFEST.write_text(
        json.dumps(
            {
                "source": str(SOURCE.relative_to(ROOT)),
                "source_sha256": SOURCE_SHA256,
                "output": str(OUTPUT.relative_to(ROOT)),
                "output_sha256": sha256(OUTPUT),
                "correction": {
                    "todo_index": 1,
                    "evidence": [
                        "language_action_decision:episode454:step34",
                        "vision_action_decision:episode454:step39",
                    ],
                    "corrected_records": corrected_records,
                    "frozen_actions_changed": 0,
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(json.loads(MANIFEST.read_text(encoding="utf-8")), indent=2))


if __name__ == "__main__":
    main()
