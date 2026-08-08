#!/usr/bin/env python3
"""Run the bounded ep765 terminal two-cell-cycle repair diagnostic."""

import json

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import run_once, validate_resume_state
from eval_scripts.run_exp040 import resolved_item_overrides
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = ROOT / "experiment_protocols/exp056_terminal_two_cell_cycle.json"


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    artifacts = ROOT / "artifacts"
    item = {
        "trial_index": 1,
        "replicate": 1,
        "episode_id": "765",
        "condition": "mechanism",
        "pilot": False,
        "run_id": "exp056-r1-ep765-mechanism",
    }
    validate_resume_state([item], artifacts)
    prefix = (
        ROOT / "artifacts/experiments/EXP-037/prefixes/r1-ep765.jsonl"
    ).resolve()
    if not prefix.is_file():
        raise RuntimeError(f"missing frozen EXP-037 prefix: {prefix}")
    overrides = resolved_item_overrides(protocol, item, prefix)
    validate_resolved_config(protocol["treatment_contract"], overrides)
    actual_id = run_once(
        protocol=protocol,
        episode_id="765",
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
        raise RuntimeError(
            "EXP056_REQUIRED_LIFECYCLE_FAILED:" + ",".join(evaluation["failures"])
        )
    print(json.dumps(evaluation, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
