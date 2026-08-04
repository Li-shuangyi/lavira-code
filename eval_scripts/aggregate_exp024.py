#!/usr/bin/env python3
"""Aggregate EXP-024 against the frozen EXP-009 paired controls."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import statistics

from eval_scripts.aggregate_exp009 import load_jsonl
from eval_scripts.evaluation_contract import materialize_evaluation_summary


ROOT = Path(__file__).resolve().parents[1]
EPISODES = ("454", "705", "765")
METRICS = ("success", "spl", "ndtw", "distance_to_goal", "path_length", "steps_taken")


def current_record(episode_id: str) -> dict:
    run_id = f"exp024-ep{episode_id}-repaired-mechanism"
    rows = load_jsonl(ROOT / "artifacts" / "runs" / run_id / "traces" / "episode_trace.jsonl")
    metrics = [row["metrics"] for row in rows if row.get("event") == "episode_end"][-1]
    audits = [row for row in rows if row.get("event") == "evidence_selection_audit"]
    events = Counter(row.get("event") for row in rows)
    return {
        "episode_id": episode_id,
        "condition": "mechanism",
        "run_id": run_id,
        "canonical_run_id": run_id,
        "complete": True,
        "mismatch_opportunity": bool(events["landmark_mismatch_opportunity"]),
        "mismatch_activated": bool(events["landmark_mismatch_recovery_activated"]),
        "question_count": events["dialogue_help_requested"],
        "evidence_selection_exact": bool(audits) and all(row["audit"].get("exact") is True for row in audits),
        **{key: float(metrics[key]) for key in METRICS},
    }


def condition_summary(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "successes": int(sum(row["success"] for row in rows)),
        **{f"mean_{key}": statistics.fmean(row[key] for row in rows) for key in METRICS[1:]},
    }


def summarize(frozen: list[dict], current: list[dict]) -> dict:
    frozen_index = {(row["episode_id"], row["condition"]): row for row in frozen}
    current_index = {row["episode_id"]: row for row in current}
    pairs = {}
    wins = losses = ties = 0
    injected_failures = recovered = attributable = 0
    for episode_id in EPISODES:
        normal = frozen_index[(episode_id, "normal")]
        injected = frozen_index[(episode_id, "injected")]
        legacy = frozen_index[(episode_id, "mechanism")]
        mechanism = current_index[episode_id]
        delta = mechanism["success"] - injected["success"]
        wins += delta > 0
        losses += delta < 0
        ties += delta == 0
        if not injected["success"]:
            injected_failures += 1
            if mechanism["success"]:
                recovered += 1
                attributable += bool(mechanism["mismatch_activated"])
        pairs[episode_id] = {
            name: {key: row[key] for key in ("success", "spl", "ndtw", "distance_to_goal")}
            for name, row in {
                "normal": normal,
                "injected": injected,
                "legacy_mechanism": legacy,
                "mechanism": mechanism,
            }.items()
        }
    conditions = {
        condition: [
            frozen_index[(episode_id, condition)] for episode_id in EPISODES
        ]
        for condition in ("normal", "injected")
    }
    conditions["legacy_mechanism"] = [
        frozen_index[(episode_id, "mechanism")] for episode_id in EPISODES
    ]
    conditions["mechanism"] = current
    authority_violations = [
        row["run_id"] for row in current if not row["evidence_selection_exact"]
    ]
    return {
        "protocol_id": "EXP-024",
        "status": "complete",
        "interpretation": "descriptive_recovery_not_mechanism_attributable",
        "canonical_runs": len(frozen) + len(current),
        "condition_summary": {key: condition_summary(rows) for key, rows in conditions.items()},
        "primary": {
            "success_delta_mechanism_minus_injected": recovered,
            "paired_wins": wins,
            "paired_losses": losses,
            "paired_ties": ties,
            "injected_failure_episodes": injected_failures,
            "recovered_injected_failures": recovered,
            "descriptive_recovery_rate": recovered / injected_failures,
            "mechanism_attributable_recoveries": attributable,
            "mechanism_attributable_recovery_rate": attributable / injected_failures,
        },
        "mechanism_lifecycle": {
            "opportunity_runs": sum(row["mismatch_opportunity"] for row in current),
            "activated_runs": sum(row["mismatch_activated"] for row in current),
            "authority_violations": authority_violations,
        },
        "paired_episode_results": pairs,
        "maximum_claim": (
            "On the two frozen EXP-009 injected failures, EXP-024 produced one success, "
            "but that episode had no mismatch opportunity or recovery activation. The "
            "single-run cohort therefore shows a 1/2 descriptive recovery rate and 0/2 "
            "mechanism-attributable recovery rate; it does not establish mechanism effectiveness."
        ),
    }


def main() -> None:
    frozen = [
        row for row in load_jsonl(ROOT / "artifacts" / "experiments" / "EXP-009" / "trials.jsonl")
        if row["episode_id"] in EPISODES
    ]
    current = [current_record(episode_id) for episode_id in EPISODES]
    summary = summarize(frozen, current)
    protocol = json.loads((ROOT / "experiment_protocols/exp024_stop_executor_isolation.json").read_text())
    summary["records"] = current
    materialize_evaluation_summary(protocol, summary, ROOT / "artifacts/experiments")
    summary.pop("records")
    output = ROOT / "artifacts" / "experiments" / "EXP-024"
    output.mkdir(parents=True, exist_ok=True)
    trials = frozen + current
    (output / "trials.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in trials))
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    (output / "summary.md").write_text(
        "# EXP-024 paired recovery comparison\n\n"
        f"- Injected failures recovered: {summary['primary']['recovered_injected_failures']}/"
        f"{summary['primary']['injected_failure_episodes']}\n"
        f"- Mechanism-attributable recoveries: {summary['primary']['mechanism_attributable_recoveries']}/"
        f"{summary['primary']['injected_failure_episodes']}\n\n"
        f"{summary['maximum_claim']}\n"
    )
    print(json.dumps(summary["primary"], indent=2))


if __name__ == "__main__":
    main()
