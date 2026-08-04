#!/usr/bin/env python3
"""Run EXP-039 behind a machine-checked treatment-delivery gate."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import (
    resolved_condition_overrides,
    run_once,
    validate_resume_state,
)
from eval_scripts.run_exp038 import validate_frozen_sources
from eval_scripts.treatment_contract import (
    population_gate,
    validate_resolved_config,
    write_run_evaluation,
)


PROTOCOL_PATH = ROOT / "experiment_protocols/exp039_unified_treatment_contract.json"
EXP037 = ROOT / "artifacts/experiments/EXP-037"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan(protocol: dict) -> list[dict]:
    pilots = set(protocol["design"]["pilot_units"])
    units = [
        {
            "replicate": replicate,
            "episode_id": str(episode_id),
            "run_id": f"exp039-r{replicate}-ep{episode_id}-mechanism",
            "condition": "mechanism",
        }
        for replicate in range(1, protocol["design"]["replicates"] + 1)
        for episode_id in protocol["cohort_selection"]["episode_ids"]
    ]
    units.sort(key=lambda item: (
        f"r{item['replicate']}-ep{item['episode_id']}" not in pilots,
        item["replicate"], int(item["episode_id"]),
    ))
    for index, item in enumerate(units, 1):
        item["trial_index"] = index
    return units


def write_gate(
    protocol: dict, runs_root: Path, experiment_id: str = "EXP-039"
) -> dict:
    gate = population_gate(protocol, runs_root)
    target = ROOT / f"artifacts/experiments/{experiment_id}/treatment_gate.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(gate, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)
    failure_path = os.environ.get("MIS_VLN_TREATMENT_FAILURE")
    if failure_path:
        failures = sorted({
            failure
            for pilot in gate["pilots"]
            for failure in pilot["failures"]
        })
        automatic = set(protocol["repair_policy"]["automatic_failure_classes"])
        failure = {
            "schema_version": 1,
            "protocol_id": protocol["protocol_id"],
            "status": gate["status"],
            "gate_reason": gate["reason"],
            "failure_classes": failures,
            "repairable": bool(failures) and set(failures) <= automatic,
        }
        failure_target = Path(failure_path)
        failure_temporary = failure_target.with_suffix(".json.tmp")
        failure_temporary.write_text(
            json.dumps(failure, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        failure_temporary.replace(failure_target)
    return gate


def main() -> None:
    protocol = load_protocol()
    validate_frozen_sources(protocol)
    items = plan(protocol)
    artifacts = ROOT / "artifacts"
    validate_resume_state(items, artifacts)
    for index, item in enumerate(items):
        if index >= 3:
            gate = write_gate(protocol, artifacts / "runs")
            if gate["status"] != "passed":
                raise RuntimeError(
                    f"TREATMENT_DELIVERY_GATE_{gate['status'].upper()}:"
                    f"{gate['reason']}"
                )
        prefix = (
            EXP037 / "prefixes" /
            f"r{item['replicate']}-ep{item['episode_id']}.jsonl"
        ).resolve()
        validate_resolved_config(
            protocol["treatment_contract"],
            resolved_condition_overrides(protocol, "mechanism", prefix),
        )
        actual_id = run_once(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=artifacts,
            prefix_path=prefix,
        )
        write_run_evaluation(protocol, artifacts / "runs" / actual_id)
        write_gate(protocol, artifacts / "runs")
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", "eval_scripts.aggregate_exp039"],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    main()
