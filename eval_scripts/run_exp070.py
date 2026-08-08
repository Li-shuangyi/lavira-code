#!/usr/bin/env python3
"""Run the single excluded EXP-070 Level-1 integration pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from eval_scripts.run_exp069 import source_fingerprint
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = ROOT / "experiment_protocols/exp070_level1_canonical_state_pilot.json"
RUN_ID = "exp070-level1-r1-ep187-mechanism"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan() -> list[dict]:
    return [{"trial_index": 1, "replicate": 1, "episode_id": "187", "condition": "mechanism", "role": "level1_pilot", "run_id": RUN_ID}]


def level1_gates(events: list[dict], treatment: dict) -> dict[str, bool]:
    def first(name: str) -> dict:
        return next((event for event in events if event.get("event") == name), {})

    names = (
        "landmark_mismatch_opportunity",
        "landmark_mismatch_recovery_activated",
        "dialogue_help_requested",
        "dialogue_facts_updated",
        "confirmed_instruction_patch_applied",
        "stale_route_state_invalidated",
    )
    selected = [first(name) for name in names]
    patch, invalidation = selected[4], selected[5]
    commit = next(
        (
            event
            for event in events
            if event.get("event") == "canonical_task_state_committed"
            and event.get("step") == patch.get("step")
        ),
        {},
    )
    route_version = patch.get("route_version")
    return {
        "operational_complete": any(event.get("event") == "episode_end" for event in events),
        "treatment_contract_valid": treatment.get("contract_valid") is True,
        "required_lifecycle_complete": treatment.get("treatment_delivered") is True,
        "immediate_lifecycle": all(selected) and len({event.get("step") for event in selected}) == 1,
        "answer_confirmed": selected[3].get("fact_status") == "confirmed",
        "objective_replaced": bool(patch.get("previous_objective_id")) and patch.get("objective_id") != patch.get("previous_objective_id"),
        "route_invalidated": bool(route_version) and invalidation.get("objective_id") == patch.get("objective_id") and invalidation.get("route_version") == route_version,
        "canonical_state_committed": commit.get("objective_id") == patch.get("objective_id") and commit.get("route_version") == route_version,
        "authority_safe": not any(event.get("event") == "authority_contract_violation" for event in events),
    }


def checked_prefix(protocol: dict) -> Path:
    frozen = protocol["frozen_prefix"]
    path = ROOT / frozen["path"]
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != frozen["sha256"]:
        raise RuntimeError("EXP070_FROZEN_PREFIX_MISMATCH")
    if len(path.read_text(encoding="utf-8").splitlines()) != frozen["decision_count"]:
        raise RuntimeError("EXP070_FROZEN_PREFIX_COUNT_MISMATCH")
    return path.resolve()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    prefix = checked_prefix(protocol)
    fingerprint = source_fingerprint()
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP070_CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps(plan(), indent=2))
        return

    run_root = args.artifacts_dir / "runs" / RUN_ID
    if run_root.exists():
        raise RuntimeError("EXP070_RUN_ALREADY_EXISTS")
    overrides = resolved_condition_overrides(protocol, "mechanism", prefix)
    validate_resolved_config(protocol["treatment_contract"], overrides)
    experiment_root = args.artifacts_dir / "experiments" / "EXP-070"
    experiment_root.mkdir(parents=True, exist_ok=True)
    (experiment_root / "source_manifest.json").write_text(
        json.dumps({"sha256": fingerprint, "files": protocol["code_snapshot"]["files"], "prefix_sha256": protocol["frozen_prefix"]["sha256"]}, indent=2) + "\n",
        encoding="utf-8",
    )
    code = execute(protocol=protocol, episode_id="187", condition="mechanism", run_id=RUN_ID, trial_index=1, artifacts=args.artifacts_dir, prefix_path=prefix, resolved_overrides=overrides)
    if code != 0 or not has_episode_end(run_root):
        raise RuntimeError("EXP070_OPERATIONAL_FAILURE_PARTIAL_ARTIFACTS_RETAINED")
    if source_fingerprint() != fingerprint:
        raise RuntimeError("EXP070_RUNTIME_SOURCE_CHANGED")

    treatment = write_run_evaluation(protocol, run_root)
    events = [json.loads(line) for line in (run_root / "traces/episode_trace.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    gates = level1_gates(events, treatment)
    summary = {"protocol_id": "EXP-070", "status": "passed" if all(gates.values()) else "failed", "run_id": RUN_ID, "sequence": "ep187", "role": "level1_pilot", "excluded_from_effectiveness": True, "gates": gates, "maximum_claim": protocol["maximum_claim"]}
    (experiment_root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    if summary["status"] != "passed":
        raise RuntimeError("EXP070_LEVEL1_GATE_FAILED")


if __name__ == "__main__":
    main()
