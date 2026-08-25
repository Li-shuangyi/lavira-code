#!/usr/bin/env python3
"""Run EXP-040 after one independent eligibility-stage delivery pilot."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import (
    extract_prefix,
    resolved_condition_overrides,
    run_once,
    validate_resume_state,
)
from eval_scripts.run_exp038 import validate_frozen_sources
from eval_scripts.run_exp039 import write_gate
from eval_scripts.treatment_contract import (
    evaluate_run,
    population_gate,
    validate_resolved_config,
    write_run_evaluation,
)
from vlnce_baselines.injection.landmark_not_observed_detector import (
    landmark_observation_is_relevant,
)


PROTOCOL_PATH = ROOT / "experiment_protocols/exp040_substituted_todo_successor.json"
EXP037 = ROOT / "artifacts/experiments/EXP-037"


def load_protocol(path: Path = PROTOCOL_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def extract_eligibility_prefix(
    source_trace: Path, target: Path, original_landmark: str
) -> str:
    selected = []
    reached = False
    for line in source_trace.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("event") not in {
            "language_action_decision", "vision_action_decision",
        }:
            continue
        selected.append(json.dumps(record, ensure_ascii=False))
        if (
            record.get("event") == "language_action_decision"
            and landmark_observation_is_relevant(
                record.get("todo_list_after"),
                original_landmark,
                require_immediate_predecessor=True,
            )
        ):
            reached = True
            break
    if not reached:
        raise RuntimeError("normal source never reaches landmark eligibility")
    payload = "\n".join(selected) + "\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(payload, encoding="utf-8")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def plan(protocol: dict) -> list[dict]:
    pilot = protocol["integration_pilot"]
    run_prefix = protocol.get("run_prefix", "exp040")
    items = [{
        "replicate": 0,
        "episode_id": pilot["episode_id"],
        "run_id": pilot["run_id"],
        "condition": "mechanism",
        "pilot": True,
    }]
    items.extend({
        "replicate": replicate,
        "episode_id": str(episode_id),
        "run_id": f"{run_prefix}-r{replicate}-ep{episode_id}-mechanism",
        "condition": "mechanism",
        "pilot": False,
    } for replicate in range(1, protocol["design"]["replicates"] + 1)
      for episode_id in protocol["cohort_selection"]["episode_ids"])
    for index, item in enumerate(items, 1):
        item["trial_index"] = index
    return items


def prepare_pilot_prefix(protocol: dict) -> Path:
    pilot = protocol["integration_pilot"]
    source = ROOT / pilot["source_trace"]
    target = ROOT / pilot["prefix_path"]
    if pilot["boundary"] == "replay_exhaustion":
        actual_hash, _ = extract_prefix(
            source, target, pilot["decision_count"]
        )
    else:
        actual_hash = extract_eligibility_prefix(
            source, target, pilot["original_landmark"]
        )
    if actual_hash != pilot["expected_sha256"]:
        raise RuntimeError("EXP-040 integration pilot prefix hash mismatch")
    return target.resolve()


def primary_expansion_gate(protocol: dict, runs_root: Path) -> dict:
    run_ids = protocol["primary_expansion_gate"]["run_ids"]
    evaluations = [evaluate_run(protocol, runs_root / run_id) for run_id in run_ids]
    passed = all(
        item["operational_complete"]
        and item["contract_valid"]
        and (
            not protocol["primary_expansion_gate"].get(
                "require_complete_lifecycle_each", True
            )
            or all(item["lifecycle"].values())
        )
        and item["authority_violations"] == 0
        for item in evaluations
    )
    return {
        "status": "passed" if passed else "failed",
        "runs": evaluations,
    }


def write_primary_gate_failure(protocol: dict, gate: dict) -> None:
    failure_path = os.environ.get("MIS_VLN_TREATMENT_FAILURE")
    if not failure_path:
        return
    target = Path(failure_path)
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps({
        "schema_version": 1,
        "protocol_id": protocol["protocol_id"],
        "status": "failed",
        "gate_reason": "PRIMARY_EXPANSION_GATE_FAILED",
        "failure_classes": ["PRIMARY_EXPANSION_GATE_FAILED"],
        "repairable": True,
        "runs": gate["runs"],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)


def resolved_item_overrides(protocol: dict, item: dict, prefix: Path) -> list[str]:
    overrides = resolved_condition_overrides(protocol, "mechanism", prefix)
    if item["pilot"]:
        resolved = dict(zip(overrides[::2], overrides[1::2]))
        resolved["TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS"] = str(
            protocol["integration_pilot"]["maximum_episode_steps"]
        )
        overrides = [value for pair in resolved.items() for value in pair]
    return overrides


def main(protocol_path: Path = PROTOCOL_PATH, pilot_validator=None) -> None:
    protocol = load_protocol(protocol_path)
    validate_frozen_sources(protocol)
    artifacts = ROOT / "artifacts"
    items = plan(protocol)
    validate_resume_state(items, artifacts)
    pilot_prefix = prepare_pilot_prefix(protocol)
    for item in items:
        if not item["pilot"]:
            gate = population_gate(protocol, artifacts / "runs")
            if gate["status"] != "passed":
                raise RuntimeError(
                    f"TREATMENT_DELIVERY_GATE_{gate['status'].upper()}:"
                    f"{gate['reason']}"
                )
            if pilot_validator is not None:
                pilot_validator(protocol, artifacts / "runs")
        if item["trial_index"] > 4:
            gate = primary_expansion_gate(protocol, artifacts / "runs")
            if gate["status"] != "passed":
                write_primary_gate_failure(protocol, gate)
                raise RuntimeError("PRIMARY_EXPANSION_GATE_FAILED")
        prefix = pilot_prefix if item["pilot"] else (
            EXP037 / "prefixes" /
            f"r{item['replicate']}-ep{item['episode_id']}.jsonl"
        ).resolve()
        overrides = resolved_item_overrides(protocol, item, prefix)
        validate_resolved_config(protocol["treatment_contract"], overrides)
        actual_id = run_once(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=artifacts,
            prefix_path=prefix,
            planned_execution_runs=len(items),
            resolved_overrides=overrides,
        )
        write_run_evaluation(protocol, artifacts / "runs" / actual_id)
        write_gate(protocol, artifacts / "runs", protocol["protocol_id"])
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", protocol.get(
                "aggregate_module", "eval_scripts.aggregate_exp040"
            )],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    main()
