#!/usr/bin/env python3
"""Aggregate EXP-006 runs and enforce the precommitted protocol."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import statistics
from typing import Any

try:
    from eval_scripts.compare_replay_pair import (
        compare_pair,
        decisions,
        load_trace,
    )
except ModuleNotFoundError:
    from compare_replay_pair import compare_pair, decisions, load_trace


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROTOCOL = (
    REPO_ROOT
    / "experiment_protocols"
    / "exp006_repeated_dialogue_treatment.json"
)


def events(rows: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    return [row for row in rows if row.get("event") == name]


def last_event(
    rows: list[dict[str, Any]],
    name: str,
) -> dict[str, Any] | None:
    matches = events(rows, name)
    return matches[-1] if matches else None


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def trial_record(
    manifest: dict[str, Any],
    source_rows: list[dict[str, Any]],
    treatment_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    comparison = compare_pair(source_rows, treatment_rows)
    boundary = comparison["boundary_step"]
    live_decisions = [
        row for row in decisions(treatment_rows) if row["step"] > boundary
    ]
    selected_action = None
    if live_decisions:
        payload = live_decisions[0].get(
            "decision",
            live_decisions[0].get("bbox", {}),
        )
        selected_action = {
            "event": live_decisions[0]["event"],
            "step": live_decisions[0]["step"],
            "action": payload.get("action"),
            "direction": payload.get("direction"),
            "target": payload.get("target"),
        }
    fact = last_event(treatment_rows, "dialogue_facts_updated") or {}
    validation = last_event(
        treatment_rows,
        "dialogue_execution_validated",
    ) or {}
    metrics = comparison["treatment_metrics"] or {}
    requery_count = len(events(treatment_rows, "dialogue_requery_executed"))
    next_action = validation.get("next_action")
    termination_reason = (
        next_action
        if next_action in {"safe_terminate", "continue", "requery"}
        else "episode_end" if comparison["treatment_complete"] else "incomplete"
    )
    run = manifest.get("run", {})
    return {
        "run_id": manifest.get("run_id", manifest.get("experiment_id")),
        "experiment_id": manifest.get("run", {}).get("protocol_id", "EXP-006"),
        "trial_index": run.get("trial_index"),
        "source_run_id": run.get("source_run_id"),
        "source_trace_sha256": run.get(
            "decision_replay_source_sha256"
        ),
        "complete": comparison["treatment_complete"],
        "prefix_identical": comparison["prefix_identical"],
        "prefix_decisions_compared": comparison[
            "prefix_decisions_compared"
        ],
        "recovery_step": comparison["recovery_step"],
        "first_behavior_divergence": comparison[
            "first_behavior_divergence"
        ],
        "question_count": len(
            events(treatment_rows, "dialogue_help_requested")
        ),
        "query_approved": all(
            event.get("approved") is True
            for event in events(
                treatment_rows,
                "interaction_query_selected",
            )
        ),
        "selected_action": selected_action,
        "patch_status": fact.get("fact_status"),
        "validation_next_action": next_action,
        "requery_count": requery_count,
        "success": float(metrics.get("success", 0)),
        "spl": float(metrics.get("spl", 0)),
        "ndtw": float(metrics.get("ndtw", 0)),
        "distance_to_goal": float(
            metrics.get("distance_to_goal", 0)
        ),
        "termination_reason": termination_reason,
    }


def mean(records: list[dict[str, Any]], key: str) -> float:
    return statistics.fmean(float(record[key]) for record in records)


def summarize(
    records: list[dict[str, Any]],
    source_metrics: dict[str, Any],
    expected_trials: int,
) -> dict[str, Any]:
    valid = [
        record
        for record in records
        if record["complete"] and record["prefix_identical"]
    ]
    lifecycle_valid = [
        record
        for record in valid
        if record["question_count"] >= 1
        and record["query_approved"]
        and record["selected_action"] is not None
        and record["patch_status"] in {"provisional", "confirmed", "rolled_back"}
        and record["validation_next_action"]
        in {"continue", "requery", "safe_terminate"}
    ]
    summary = {
        "expected_trials": expected_trials,
        "discovered_trials": len(records),
        "valid_trials": len(valid),
        "lifecycle_valid_trials": len(lifecycle_valid),
        "lifecycle_verified": (
            len(records) == expected_trials
            and len(lifecycle_valid) == expected_trials
        ),
        "prefix_failures": [
            record["experiment_id"]
            for record in records
            if not record["prefix_identical"]
        ],
    }
    if not valid:
        summary["interpretation"] = "inconclusive_no_valid_trials"
        return summary

    successes = sum(record["success"] for record in valid)
    summary.update(
        {
            "successes": int(successes),
            "success_rate": successes / len(valid),
            "mean_spl": mean(valid, "spl"),
            "mean_ndtw": mean(valid, "ndtw"),
            "mean_distance_to_goal": mean(valid, "distance_to_goal"),
            "std_distance_to_goal": (
                statistics.stdev(
                    record["distance_to_goal"] for record in valid
                )
                if len(valid) > 1
                else 0.0
            ),
            "validation_outcomes": {
                outcome: sum(
                    record["validation_next_action"] == outcome
                    for record in valid
                )
                for outcome in ("continue", "requery", "safe_terminate")
            },
        }
    )
    complete_pilot = len(valid) == expected_trials
    control_distance = float(source_metrics.get("distance_to_goal", 0))
    control_spl = float(source_metrics.get("spl", 0))
    if not complete_pilot:
        interpretation = "inconclusive_incomplete_pilot"
    elif successes >= 3 and summary["mean_distance_to_goal"] < control_distance:
        interpretation = "positive_navigation_signal"
    elif successes == 0 or (
        summary["mean_distance_to_goal"] >= control_distance
        and summary["mean_spl"] <= control_spl
    ):
        interpretation = "navigation_signal_refuted"
    else:
        interpretation = "mixed_or_inconclusive"
    summary["interpretation"] = interpretation
    summary["canonical_control"] = {
        "success": float(source_metrics.get("success", 0)),
        "spl": control_spl,
        "ndtw": float(source_metrics.get("ndtw", 0)),
        "distance_to_goal": control_distance,
    }
    return summary


def markdown(summary: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# EXP-006 Repeated Dialogue Treatment",
            "",
            f"- Interpretation: `{summary['interpretation']}`",
            f"- Valid trials: {summary['valid_trials']}/"
            f"{summary['expected_trials']}",
            f"- Lifecycle verified: {summary['lifecycle_verified']}",
            f"- Success rate: {summary.get('success_rate', 0):.3f}",
            f"- Mean SPL: {summary.get('mean_spl', 0):.4f}",
            f"- Mean nDTW: {summary.get('mean_ndtw', 0):.4f}",
            f"- Mean distance to goal: "
            f"{summary.get('mean_distance_to_goal', 0):.4f}",
            "",
            "This pilot measures a navigation signal under a fixed pre-Ask "
            "prefix. It does not establish general effectiveness.",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", required=True)
    parser.add_argument("--artifacts-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    args = parser.parse_args()

    protocol = json.loads(args.protocol.read_text(encoding="utf-8"))
    runs_root = args.artifacts_dir / "runs"
    source_trace = (
        runs_root
        / args.source_run
        / "traces"
        / "episode_trace.jsonl"
    )
    source_rows = load_trace(source_trace)
    source_trace_sha256 = sha256(source_trace)
    source_ends = events(source_rows, "episode_end")
    if not source_ends:
        raise ValueError("canonical source trace has no episode_end")
    source_metrics = source_ends[-1]["metrics"]

    records = []
    for manifest_path in sorted(runs_root.glob("*/manifest.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        run = manifest.get("run", {})
        if run.get("protocol_id") != protocol["protocol_id"]:
            continue
        if run.get("source_run_id") != args.source_run:
            continue
        if (
            run.get("decision_replay_source_sha256")
            != source_trace_sha256
        ):
            raise ValueError(
                "source trace hash mismatch for "
                f"{manifest['experiment_id']}"
            )
        treatment_trace = (
            manifest_path.parent / "traces" / "episode_trace.jsonl"
        )
        if not treatment_trace.is_file():
            continue
        records.append(
            trial_record(
                manifest,
                source_rows,
                load_trace(treatment_trace),
            )
        )
    records.sort(key=lambda record: record["trial_index"] or 0)
    summary = summarize(
        records,
        source_metrics,
        int(protocol["sample_size"]),
    )

    output_dir = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.protocol, output_dir / "protocol.json")
    (output_dir / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )
    (output_dir / "summary.md").write_text(
        markdown(summary),
        encoding="utf-8",
    )
    print(markdown(summary))


if __name__ == "__main__":
    main()
