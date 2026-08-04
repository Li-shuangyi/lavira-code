#!/usr/bin/env python3
"""Aggregate EXP-009 without changing its precommitted interpretation."""

from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import statistics

from eval_scripts.evaluation_contract import materialize_evaluation_summary
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from exp009_common import ROOT, load_protocol, run_plan


def load_jsonl(path: Path) -> list[dict]:
    with path.open() as source:
        return [json.loads(line) for line in source]


def events(rows: list[dict], name: str) -> list[dict]:
    return [row for row in rows if row.get("event") == name]


def usage_for(run_root: Path) -> dict:
    paths = sorted((run_root / "metrics").glob("model_usage_stats_*.json"))
    return json.loads(paths[-1].read_text()) if paths else {}


def query_approval_state(query_events: list[dict]):
    if not query_events:
        return None
    return all(row.get("approved") is True for row in query_events)


def final_patch_status(
    fact_events: list[dict],
    validation_events: list[dict],
):
    if validation_events:
        return validation_events[-1].get("fact_status")
    return fact_events[-1].get("fact_status") if fact_events else None


def record(item: dict, run_root: Path) -> dict:
    manifest = json.loads((run_root / "manifest.json").read_text())
    rows = load_jsonl(run_root / "traces" / "episode_trace.jsonl")
    ends = events(rows, "episode_end")
    metrics = ends[-1].get("metrics", {}) if ends else {}
    starts = events(rows, "episode_start")
    injection = (
        starts[-1].get("instruction_injection", {}) if starts else {}
    )
    facts = events(rows, "dialogue_facts_updated")
    validations = events(rows, "dialogue_execution_validated")
    query_events = events(rows, "interaction_query_selected")
    audits = events(rows, "evidence_selection_audit")
    dispositions = events(rows, "enforced_gate_disposition")
    observations = events(rows, "landmark_observation")
    opportunity = bool(
        events(rows, "landmark_mismatch_opportunity")
        or any(row.get("relevant") is True for row in observations)
    )
    source = manifest.get("source_provenance", {})
    return {
        **item,
        "canonical_run_id": run_root.name,
        "complete": bool(ends),
        "source_state_sha256": source.get("source_state_sha256"),
        "injection_applied": injection.get("applied", False),
        "mismatch_activated": bool(
            events(rows, "landmark_mismatch_recovery_activated")
        ),
        "mismatch_opportunity": opportunity,
        "mismatch_verification_requests": len(
            events(rows, "landmark_mismatch_verification_requested")
        ),
        "question_count": len(events(rows, "dialogue_help_requested")),
        "query_approved": query_approval_state(query_events),
        "patch_status": final_patch_status(facts, validations),
        "validation_count": len(validations),
        "validation_next_action": (
            validations[-1].get("next_action") if validations else None
        ),
        "gate_dispositions": dict(
            Counter(
                row.get("execution", {}).get("disposition", "missing")
                for row in dispositions
            )
        ),
        "evidence_selection_audits": len(audits),
        "evidence_selection_exact": (
            bool(audits)
            and all(row.get("audit", {}).get("exact") is True for row in audits)
        ),
        "provider_calls": int(usage_for(run_root).get("total_calls", 0)),
        **{
            key: float(metrics.get(key, 0))
            for key in (
                "success",
                "oracle_success",
                "spl",
                "ndtw",
                "sdtw",
                "distance_to_goal",
                "path_length",
                "steps_taken",
            )
        },
    }


def mean(records: list[dict], key: str) -> float:
    return statistics.fmean(row[key] for row in records)


def median(records: list[dict], key: str) -> float:
    return statistics.median(row[key] for row in records)


def sign_test_p_value(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2.0 * tail / (2 ** n))


def summarize(records: list[dict], protocol: dict) -> dict:
    complete = len(records) == 30 and all(row["complete"] for row in records)
    by_condition = {
        condition: [row for row in records if row["condition"] == condition]
        for condition in protocol["conditions"]
    }
    source_states = {
        row["source_state_sha256"] for row in records
        if row["source_state_sha256"]
    }
    pairs = {}
    wins = losses = ties = 0
    for episode_id in protocol["cohort_selection"]["episode_ids"]:
        episode = {
            row["condition"]: row
            for row in records if row["episode_id"] == episode_id
        }
        if set(episode) != set(protocol["conditions"]):
            continue
        injected = episode["injected"]["success"]
        mechanism = episode["mechanism"]["success"]
        if mechanism > injected:
            wins += 1
        elif mechanism < injected:
            losses += 1
        else:
            ties += 1
        pairs[episode_id] = {
            condition: {
                key: episode[condition][key]
                for key in ("success", "spl", "ndtw", "distance_to_goal")
            }
            for condition in protocol["conditions"]
        }
    totals = {
        condition: int(sum(row["success"] for row in rows))
        for condition, rows in by_condition.items()
    }
    authority_violations = [
        row["canonical_run_id"]
        for row in by_condition["mechanism"]
        if not row["evidence_selection_exact"]
        or row["question_count"] > protocol["design"]["question_budget"]
    ]
    activated = [
        row for row in by_condition["mechanism"]
        if row["mismatch_activated"]
    ]
    opportunities = [
        row for row in by_condition["mechanism"]
        if row["mismatch_opportunity"]
    ]
    lifecycle_invalid = [
        row["canonical_run_id"]
        for row in activated
        if row["question_count"] != 1
        or row["query_approved"] is not True
        or row["patch_status"] is None
        or row["validation_count"] < 1
        or not row["evidence_selection_exact"]
    ]
    success_delta = totals.get("mechanism", 0) - totals.get("injected", 0)
    injection_harm = totals.get("normal", 0) - totals.get("injected", 0)
    h1 = (
        complete and success_delta >= 2 and wins > losses
        and not authority_violations
    )
    h2 = complete and injection_harm >= 2
    h3 = (
        h1 and h2
        and totals["injected"] < totals["mechanism"] < totals["normal"]
    )
    h4 = complete and bool(activated) and not lifecycle_invalid
    interpretation = (
        "positive_preliminary_signal" if h1
        else "no_positive_signal"
        if complete
        else "inconclusive_missing_runs"
    )
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if complete else "incomplete",
        "interpretation": interpretation,
        "canonical_runs": len(records),
        "source_state_count": len(source_states),
        "condition_summary": {
            condition: {
                "n": len(rows),
                "successes": totals.get(condition, 0),
                **{
                    f"mean_{key}": mean(rows, key) if rows else 0
                    for key in (
                        "spl", "ndtw", "distance_to_goal",
                        "path_length", "steps_taken",
                    )
                },
                **{
                    f"median_{key}": median(rows, key) if rows else 0
                    for key in ("spl", "distance_to_goal")
                },
            }
            for condition, rows in by_condition.items()
        },
        "primary": {
            "success_delta_mechanism_minus_injected": success_delta,
            "paired_wins": wins,
            "paired_losses": losses,
            "paired_ties": ties,
            "descriptive_sign_test_p_two_sided": sign_test_p_value(
                wins, losses
            ),
        },
        "injection_harm_success_delta_normal_minus_injected": injection_harm,
        "mechanism_lifecycle": {
            "opportunity_runs": len(opportunities),
            "activated_runs": len(activated),
            "activation_rate_among_opportunities": (
                len(activated) / len(opportunities)
                if opportunities else 0
            ),
            "invalid_runs": lifecycle_invalid,
            "authority_violations": authority_violations,
        },
        "hypotheses": {
            "H1": h1,
            "H2": h2,
            "H3": h3,
            "H4": h4,
            "H5": complete and not h1,
        },
        "paired_episode_results": pairs,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    protocol = load_protocol()
    runs_root = ROOT / "artifacts" / "runs"
    records = []
    attempts = []
    for item in run_plan(protocol):
        candidates = [
            runs_root / item["run_id"],
            runs_root / f"{item['run_id']}-retry1",
        ]
        canonical = None
        for path in candidates:
            if not (path / "manifest.json").is_file():
                continue
            attempts.append(path.name)
            trace = path / "traces" / "episode_trace.jsonl"
            if trace.is_file() and any(
                json.loads(line).get("event") == "episode_end"
                for line in trace.open()
            ):
                canonical = path
                break
        if canonical:
            records.append(record(item, canonical))
    summary = summarize(records, protocol)
    summary["records"] = records
    materialize_evaluation_summary(protocol, summary, ROOT / "artifacts/experiments")
    summary.pop("records")
    output = ROOT / "artifacts" / "experiments" / protocol["protocol_id"]
    output.mkdir(parents=True, exist_ok=True)
    (output / "trials.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in records)
    )
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True)
    )
    (output / "attempts.json").write_text(
        json.dumps(attempts, indent=2)
    )
    lines = [
        "# EXP-009 Incorrect-Landmark 10-Episode Evaluation",
        "",
        f"- Status: `{summary['status']}`",
        f"- Interpretation: `{summary['interpretation']}`",
        f"- Canonical Runs: {summary['canonical_runs']}/30",
        f"- Mechanism − injected success delta: "
        f"{summary['primary']['success_delta_mechanism_minus_injected']}",
        f"- Paired wins/losses/ties: "
        f"{summary['primary']['paired_wins']}/"
        f"{summary['primary']['paired_losses']}/"
        f"{summary['primary']['paired_ties']}",
        f"- Mismatch opportunities/activations: "
        f"{summary['mechanism_lifecycle']['opportunity_runs']}/"
        f"{summary['mechanism_lifecycle']['activated_runs']}",
        f"- Authority violations: "
        f"{len(summary['mechanism_lifecycle']['authority_violations'])}",
        "",
        "This is a fixed-cohort single-run paired evaluation. It does not "
        "estimate model variance or establish general effectiveness.",
        "",
    ]
    (output / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
