#!/usr/bin/env python3
"""Run EXP-088 Level-1 feasibility, then its independent-start population."""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts import run_exp072, run_exp087
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = ROOT / "experiment_protocols/exp088_staged_unseen_30x3.json"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def materialize_population_injections(protocol: dict, artifacts: Path) -> Path:
    with gzip.open(
        ROOT / "data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz",
        "rt",
    ) as source:
        episodes = {
            str(item["episode_id"]): item["instruction"]["instruction_text"]
            for item in json.load(source)["episodes"]
        }
    injections = []
    for item in protocol["population_injection_blueprints"]:
        original = episodes[item["episode_id"]]
        phrase = item["original_landmark"]
        if original.count(phrase) != 1:
            raise RuntimeError(f"EXP088_LANDMARK_NOT_UNIQUE:{item['episode_id']}")
        injections.append({
            "injection_id": (
                f"exp088-ep{item['episode_id']}-"
                f"{item['original_landmark'].replace(' ', '-')}-to-{item['injected_landmark']}"
            ),
            "episode_id": item["episode_id"],
            "mismatch_type": "incorrect_landmark",
            "original_instruction": original,
            "modified_instruction": original.replace(
                phrase, item["injected_landmark"], 1
            ),
            "original_landmark": phrase,
            "injected_landmark": item["injected_landmark"],
            "enabled": True,
        })
    payload = {
        "schema_version": 1,
        "selection_seed": protocol["cohort_selection"]["selection_seed"],
        "absence_verification": protocol["absence_verification"],
        "injections": injections,
    }
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    expected = protocol["injection_config"]["sha256"]
    if hashlib.sha256(encoded).hexdigest() != expected:
        raise RuntimeError("EXP088_INJECTION_CONFIG_MISMATCH")
    path = artifacts / "experiments/EXP-088/injection_config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != encoded:
        raise RuntimeError("EXP088_INJECTION_CONFIG_CHANGED_AFTER_START")
    path.write_bytes(encoded)
    return path


def run_level1(protocol: dict, artifacts: Path, *, dry_run: bool) -> dict:
    pilot_protocol = copy.deepcopy(protocol)
    pilot_protocol["injection_config"] = protocol["level1_injection_config"]
    pilot_protocol["treatment_contract"] = protocol["level1_treatment_contract"]
    items = run_exp072.plan(pilot_protocol)
    prefixes = {
        item["run_id"]: run_exp072.checked_prefix(pilot_protocol, artifacts, item)
        for item in items
    }
    if dry_run:
        return {"planned": items, "verdict": "dry_run"}
    records = []
    for item in items:
        prefix = prefixes[item["run_id"]]
        overrides = resolved_condition_overrides(pilot_protocol, "mechanism", prefix)
        validate_resolved_config(pilot_protocol["treatment_contract"], overrides)
        run_root = artifacts / "runs" / item["run_id"]
        if run_root.exists():
            raise RuntimeError(f"EXP088_LEVEL1_RUN_ALREADY_EXISTS:{item['run_id']}")
        code = execute(
            protocol=pilot_protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=artifacts,
            prefix_path=prefix,
            resolved_overrides=overrides,
        )
        if code != 0 or not has_episode_end(run_root):
            raise RuntimeError(f"EXP088_LEVEL1_OPERATIONAL_FAILURE:{item['run_id']}")
        treatment = write_run_evaluation(pilot_protocol, run_root)
        events = [
            json.loads(line)
            for line in (run_root / "traces/episode_trace.jsonl").read_text().splitlines()
            if line.strip()
        ]
        gates = run_exp072.architecture_gates(events, treatment)
        record = {
            "run_id": item["run_id"],
            "episode_id": item["episode_id"],
            "gates": gates,
            "metrics": run_exp072.load_metrics(run_root, item["episode_id"]),
        }
        records.append(record)
        if not all(gates.values()):
            raise RuntimeError(f"EXP088_LEVEL1_CODE_GATE_FAILED:{item['run_id']}")
    successes = sum(item["metrics"]["success"] for item in records)
    result = {
        "planned_runs": 3,
        "completed_runs": len(records),
        "success_threshold": 2,
        "mechanism_successes": successes,
        "records": records,
        "verdict": "level1_passed" if successes >= 2 else "level1_failed",
    }
    output = artifacts / "experiments/EXP-088/level1_summary.json"
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if result["verdict"] != "level1_passed":
        raise RuntimeError("EXP088_LEVEL1_SUCCESS_THRESHOLD_FAILED")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    fingerprint = run_exp072.source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP088_CODE_SNAPSHOT_MISMATCH")
    materialize_population_injections(protocol, args.artifacts_dir)
    level1 = run_level1(protocol, args.artifacts_dir, dry_run=args.dry_run)
    if args.dry_run:
        run_exp087.PROTOCOL_PATH = PROTOCOL_PATH
        population = run_exp087.plan_units(protocol)
        print(json.dumps({"level1": level1, "population": population}, indent=2))
        return
    required_gpu = protocol["execution"]["required_environment"]["CUDA_VISIBLE_DEVICES"]
    if os.environ.get("CUDA_VISIBLE_DEVICES") != required_gpu:
        raise RuntimeError("EXP088_GPU_BINDING_MISMATCH")
    run_exp087.PROTOCOL_PATH = PROTOCOL_PATH
    run_exp087.main()


if __name__ == "__main__":
    main()
