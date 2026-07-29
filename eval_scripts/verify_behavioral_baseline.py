#!/usr/bin/env python3
"""Verify a frozen high-level decision signature against a trace."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List


DECISION_EVENTS = {
    "language_action_decision",
    "vision_action_decision",
}


def extract_behavior_records(
    trace_records: Iterable[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    behavior = []
    for record in trace_records:
        event = record.get("event")
        if event == "language_action_decision":
            decision = record["decision"]
            behavior.append(
                {
                    "event": event,
                    "step": record["step"],
                    "action": decision.get("action"),
                    "direction": decision.get("direction"),
                }
            )
        elif event == "vision_action_decision":
            decision = record["bbox"]
            behavior.append(
                {
                    "event": event,
                    "step": record["step"],
                    "action": decision.get("action"),
                    "target": decision.get("target"),
                }
            )
    return behavior


def behavior_sha256(records: Iterable[Dict[str, Any]]) -> str:
    canonical = json.dumps(
        list(records),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def verify_baseline(
    baseline_path: Path,
    project_root: Path,
    trace_path: Path = None,
) -> None:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    trace_path = trace_path or project_root / baseline["source_trace"]
    if not trace_path.is_file():
        raise FileNotFoundError(f"Baseline trace not found: {trace_path}")

    records = extract_behavior_records(load_jsonl(trace_path))
    expected = baseline["behavior_signature"]
    actual_hash = behavior_sha256(records)
    if len(records) != expected["decision_count"]:
        raise RuntimeError(
            "Behavior decision count changed: "
            f"expected {expected['decision_count']}, got {len(records)}"
        )
    if actual_hash != expected["sha256"]:
        raise RuntimeError(
            "Behavior signature changed: "
            f"expected {expected['sha256']}, got {actual_hash}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--baseline",
        type=Path,
        default=Path(
            "docs/reconstruction/exp008_behavioral_baseline.json"
        ),
    )
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument(
        "--trace",
        type=Path,
        help="Verify another trace against the frozen baseline signature.",
    )
    args = parser.parse_args()
    verify_baseline(args.baseline, args.project_root, args.trace)
    print(f"Behavioral baseline verified: {args.baseline}")


if __name__ == "__main__":
    main()
