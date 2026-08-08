#!/usr/bin/env python3
"""Run the first precommitted EXP-050 failure-localization diagnostic."""

import json

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import run_once
from eval_scripts.run_exp040 import resolved_item_overrides
from eval_scripts.treatment_contract import validate_resolved_config


PROTOCOL_PATH = ROOT / "experiment_protocols/exp050_recovery_failure_localization.json"


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    item = protocol["design"]["initial_runs"][0]
    prefix = (
        ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep670.jsonl"
    ).resolve()
    if not prefix.is_file():
        raise RuntimeError(f"missing frozen EXP-037 prefix: {prefix}")
    overrides = resolved_item_overrides(protocol, {"pilot": False}, prefix)
    overrides += [
        "RECOVERY_DIAGNOSTIC.MODE", item["intervention"],
        "TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS",
        str(protocol["design"]["maximum_episode_steps"]),
    ]
    validate_resolved_config(protocol["treatment_contract"], overrides)
    run_once(
        protocol=protocol,
        episode_id=item["episode_id"],
        condition="mechanism",
        run_id=item["run_id"],
        trial_index=1,
        artifacts=ROOT / "artifacts",
        prefix_path=prefix,
        planned_execution_runs=1,
        resolved_overrides=overrides,
    )


if __name__ == "__main__":
    main()
