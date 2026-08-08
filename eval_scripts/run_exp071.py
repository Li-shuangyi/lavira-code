#!/usr/bin/env python3
"""Run the three fixed EXP-071 Level-1 feasibility sequences."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from eval_scripts.run_exp069 import source_fingerprint
from eval_scripts.run_exp070 import level1_gates
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = ROOT / "experiment_protocols/exp071_enriched_level1_feasibility.json"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan(protocol: dict) -> list[dict]:
    return [
        {"trial_index": index, "condition": "mechanism", "role": "level1_feasibility", **unit}
        for index, unit in enumerate(protocol["selection_contract"]["selected_units"], 1)
    ]


def verdict(records: list[dict], planned: int, threshold: int) -> str:
    if any(not all(record["gates"].values()) for record in records):
        return "code_gate_failed"
    if len(records) < planned:
        return "partial"
    successes = sum(record["metrics"]["success"] for record in records)
    if successes >= threshold:
        return "level1_passed"
    return "limited_existence" if successes else "navigation_feasibility_failed"


def write_summary(protocol: dict, records: list[dict], failure: str | None = None) -> dict:
    planned = protocol["design"]["planned_runs"]
    threshold = protocol["design"]["success_threshold"]
    result = verdict(records, planned, threshold)
    summary = {
        "protocol_id": "EXP-071",
        "status": "passed" if result == "level1_passed" else "failed" if result != "partial" or failure else "partial",
        "verdict": result,
        "planned_runs": planned,
        "completed_runs": len(records),
        "success_threshold": threshold,
        "mechanism_successes": sum(record["metrics"]["success"] for record in records),
        "records": records,
        "failure": failure,
        "maximum_claim": protocol["maximum_claim"],
    }
    target = ROOT / "artifacts/experiments/EXP-071/summary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def checked_prefix(protocol: dict, item: dict) -> Path:
    summary = ROOT / protocol["selection_contract"]["source_summary"]
    if hashlib.sha256(summary.read_bytes()).hexdigest() != protocol["selection_contract"]["source_summary_sha256"]:
        raise RuntimeError("EXP071_SOURCE_SUMMARY_MISMATCH")
    path = ROOT / item["prefix_path"]
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item["prefix_sha256"]:
        raise RuntimeError(f"EXP071_PREFIX_MISMATCH:{item['run_id']}")
    if len(path.read_text(encoding="utf-8").splitlines()) != item["prefix_decisions"]:
        raise RuntimeError(f"EXP071_PREFIX_COUNT_MISMATCH:{item['run_id']}")
    return path.resolve()


def load_metrics(run_root: Path, episode_id: str) -> dict:
    path = run_root / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    metrics = json.loads(path.read_text(encoding="utf-8"))[episode_id]
    return {key: metrics[key] for key in ("success", "oracle_success", "spl", "ndtw", "distance_to_goal", "steps_taken")}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    fingerprint = source_fingerprint()
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP071_CODE_SNAPSHOT_MISMATCH")
    prefixes = {item["run_id"]: checked_prefix(protocol, item) for item in items}
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return
    if any((ROOT / "artifacts/runs" / item["run_id"]).exists() for item in items):
        raise RuntimeError("EXP071_RUN_ALREADY_EXISTS")

    experiment_root = ROOT / "artifacts/experiments/EXP-071"
    experiment_root.mkdir(parents=True, exist_ok=True)
    (experiment_root / "source_manifest.json").write_text(json.dumps({"sha256": fingerprint, "files": protocol["code_snapshot"]["files"], "units": [{"run_id": item["run_id"], "prefix_sha256": item["prefix_sha256"]} for item in items]}, indent=2) + "\n", encoding="utf-8")
    records: list[dict] = []
    for item in items:
        prefix = prefixes[item["run_id"]]
        overrides = resolved_condition_overrides(protocol, "mechanism", prefix)
        validate_resolved_config(protocol["treatment_contract"], overrides)
        run_root = ROOT / "artifacts/runs" / item["run_id"]
        code = execute(protocol=protocol, episode_id=item["episode_id"], condition="mechanism", run_id=item["run_id"], trial_index=item["trial_index"], artifacts=ROOT / "artifacts", prefix_path=prefix, resolved_overrides=overrides)
        if code != 0 or not has_episode_end(run_root):
            write_summary(protocol, records, f"operational_failure:{item['run_id']}")
            raise RuntimeError("EXP071_OPERATIONAL_FAILURE_PARTIAL_ARTIFACTS_RETAINED")
        if source_fingerprint() != fingerprint:
            write_summary(protocol, records, "runtime_source_changed")
            raise RuntimeError("EXP071_RUNTIME_SOURCE_CHANGED")
        treatment = write_run_evaluation(protocol, run_root)
        trace = run_root / "traces/episode_trace.jsonl"
        events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines() if line.strip()]
        gates = level1_gates(events, treatment)
        records.append({"run_id": item["run_id"], "replicate": item["replicate"], "episode_id": item["episode_id"], "source_normal_run": item["normal_run"], "source_injected_run": item["injected_run"], "gates": gates, "metrics": load_metrics(run_root, item["episode_id"])})
        summary = write_summary(protocol, records)
        print(json.dumps({"completed_runs": len(records), "latest": records[-1], "verdict": summary["verdict"]}, indent=2), flush=True)
        if not all(gates.values()):
            raise RuntimeError(f"EXP071_CODE_GATE_FAILED:{item['run_id']}")
    print(json.dumps(write_summary(protocol, records), indent=2), flush=True)


if __name__ == "__main__":
    main()
