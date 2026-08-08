#!/usr/bin/env python3
"""Run five bounded confirmed-patch execution diagnostics."""

import json

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import run_once, validate_resume_state
from eval_scripts.run_exp040 import resolved_item_overrides
from eval_scripts.treatment_contract import (
    evaluate_run,
    validate_resolved_config,
    write_run_evaluation,
)


PROTOCOL_PATH = ROOT / "experiment_protocols/exp051_confirmed_patch_execution.json"


def main() -> None:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    artifacts = ROOT / "artifacts"
    items = [
        {
            "trial_index": index,
            "replicate": 1,
            "episode_id": episode_id,
            "condition": "mechanism",
            "pilot": False,
            "run_id": f"exp051-r1-ep{episode_id}-mechanism",
        }
        for index, episode_id in enumerate(
            protocol["cohort_selection"]["episode_ids"], start=1
        )
    ]
    validate_resume_state(items, artifacts)
    for item in items:
        prefix = (
            ROOT / "artifacts/experiments/EXP-037/prefixes"
            / f"r1-ep{item['episode_id']}.jsonl"
        ).resolve()
        if not prefix.is_file():
            raise RuntimeError(f"missing frozen EXP-037 prefix: {prefix}")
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
        evaluation = write_run_evaluation(
            protocol, artifacts / "runs" / actual_id
        )
        if not evaluation["treatment_delivered"]:
            raise RuntimeError(
                "EXP051_REQUIRED_LIFECYCLE_FAILED:"
                + ",".join(evaluation["failures"])
            )
        print(json.dumps(evaluate_run(
            protocol, artifacts / "runs" / actual_id
        ), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
