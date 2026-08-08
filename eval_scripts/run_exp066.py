#!/usr/bin/env python3
"""Run the exact-state EXP-064 terminal geometry replay."""

import json

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import extract_prefix, run_once, validate_resume_state
from eval_scripts.run_exp040 import resolved_item_overrides
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = ROOT / "experiment_protocols/exp066_frozen_terminal_geometry_replay.json"


def prepare_prefix(protocol: dict):
    control = protocol["frozen_control"]
    source = ROOT / control["trace_path"]
    target = ROOT / "artifacts/experiments/EXP-066/prefixes/r1-ep454-through-terminal-deferral.jsonl"
    digest, count = extract_prefix(source, target, control["decision_count"])
    if count != control["decision_count"] or digest != control["prefix_sha256"]:
        raise RuntimeError("EXP066_FROZEN_PREFIX_MISMATCH")
    return target.resolve()


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    artifacts = ROOT / "artifacts"
    item = {
        "trial_index": 1,
        "replicate": 1,
        "episode_id": "454",
        "condition": "mechanism",
        "pilot": False,
        "run_id": "exp066-r1-ep454-cell-area-replay",
    }
    validate_resume_state([item], artifacts)
    prefix = prepare_prefix(protocol)
    overrides = resolved_item_overrides(protocol, item, prefix)
    resolved = dict(zip(overrides[::2], overrides[1::2]))
    resolved["TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS"] = str(
        protocol["design"]["maximum_episode_steps"]
    )
    overrides = [value for pair in resolved.items() for value in pair]
    validate_resolved_config(protocol["treatment_contract"], overrides)
    actual_id = run_once(
        protocol=protocol,
        episode_id="454",
        condition="mechanism",
        run_id=item["run_id"],
        trial_index=1,
        artifacts=artifacts,
        prefix_path=prefix,
        planned_execution_runs=1,
        resolved_overrides=overrides,
    )
    evaluation = write_run_evaluation(protocol, artifacts / "runs" / actual_id)
    if not evaluation["treatment_delivered"]:
        raise RuntimeError("EXP066_REQUIRED_LIFECYCLE_FAILED:" + ",".join(evaluation["failures"]))
    print(json.dumps(evaluation, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
