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


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_terminal_metrics(
    trace_records: Iterable[Dict[str, Any]],
) -> Dict[str, Any]:
    episode_ends = [
        record
        for record in trace_records
        if record.get("event") == "episode_end"
    ]
    if len(episode_ends) != 1:
        raise RuntimeError(
            "Expected exactly one episode_end record, got "
            f"{len(episode_ends)}"
        )
    return dict(episode_ends[0]["metrics"])


def verify_required_boundaries(
    trace_records: Iterable[Dict[str, Any]],
    required: Dict[str, Any],
) -> None:
    records = list(trace_records)
    episode_id = str(required["episode_id"])
    decision_records = [
        record
        for record in records
        if record.get("event") in DECISION_EVENTS
    ]
    if not decision_records or any(
        str(record.get("episode_id")) != episode_id
        for record in decision_records
    ):
        raise RuntimeError(
            "Behavior decisions do not belong to the required episode"
        )

    ask_records = [
        record
        for record in records
        if record.get("event") == "dialogue_help_requested"
        and record.get("trigger") == "mismatch_quorum"
    ]
    if (
        len(ask_records) != 1
        or ask_records[0].get("step") != required["ask_step"]
        or str(ask_records[0].get("episode_id")) != episode_id
    ):
        raise RuntimeError(
            "Required mismatch-quorum Ask boundary changed"
        )

    confirmation_records = [
        record
        for record in records
        if record.get("event") == "dialogue_execution_validated"
        and record.get("boundary") == "replacement_observation"
        and record.get("success") is True
        and record.get("fact_status") == "confirmed"
    ]
    if (
        len(confirmation_records) != 1
        or confirmation_records[0].get("step")
        != required["patch_confirmed_step"]
        or str(confirmation_records[0].get("episode_id"))
        != episode_id
    ):
        raise RuntimeError(
            "Required instruction-patch confirmation boundary changed"
        )

    stop_records = [
        record
        for record in records
        if record.get("event") == "vision_action_decision"
        and record.get("bbox", {}).get("action") == "STOP"
    ]
    if (
        len(stop_records) != 1
        or stop_records[0].get("step") != required["stop_step"]
        or str(stop_records[0].get("episode_id")) != episode_id
    ):
        raise RuntimeError("Required STOP boundary changed")

    episode_ends = [
        record
        for record in records
        if record.get("event") == "episode_end"
    ]
    if (
        len(episode_ends) != 1
        or episode_ends[0].get("step")
        != required["episode_end_step"]
        or str(episode_ends[0].get("episode_id")) != episode_id
    ):
        raise RuntimeError("Required episode-end boundary changed")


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
    project_root = project_root.resolve()
    baseline_path = (
        baseline_path
        if baseline_path.is_absolute()
        else project_root / baseline_path
    )
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    superseded_path = baseline.get("supersedes")
    if superseded_path is not None:
        prior_path = project_root / superseded_path
        if not prior_path.is_file():
            raise FileNotFoundError(
                f"Superseded baseline not found: {prior_path}"
            )
        correction = baseline.get("correction_provenance", {})
        expected_prior_sha256 = correction.get(
            "prior_artifact_sha256"
        )
        actual_prior_sha256 = file_sha256(prior_path)
        if actual_prior_sha256 != expected_prior_sha256:
            raise RuntimeError(
                "Superseded baseline hash changed: "
                f"expected {expected_prior_sha256}, "
                f"got {actual_prior_sha256}"
            )
    source_trace_path = project_root / baseline["source_trace"]
    if not source_trace_path.is_file():
        raise FileNotFoundError(
            f"Baseline source trace not found: {source_trace_path}"
        )
    actual_source_sha256 = file_sha256(source_trace_path)
    expected_source_sha256 = baseline["source_trace_sha256"]
    if actual_source_sha256 != expected_source_sha256:
        raise RuntimeError(
            "Baseline source trace hash changed: "
            f"expected {expected_source_sha256}, "
            f"got {actual_source_sha256}"
        )

    trace_path = trace_path or source_trace_path
    if not trace_path.is_absolute():
        trace_path = project_root / trace_path
    if not trace_path.is_file():
        raise FileNotFoundError(f"Baseline trace not found: {trace_path}")

    trace_records = load_jsonl(trace_path)
    records = extract_behavior_records(trace_records)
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
    verify_required_boundaries(
        trace_records,
        baseline["required_boundaries"],
    )
    actual_metrics = extract_terminal_metrics(trace_records)
    expected_metrics = baseline["terminal_metrics"]
    if actual_metrics != expected_metrics:
        raise RuntimeError(
            "Terminal metrics changed: "
            f"expected {expected_metrics}, got {actual_metrics}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--baseline",
        type=Path,
        default=Path(
            "docs/reconstruction/exp008_behavioral_baseline_v2.json"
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
