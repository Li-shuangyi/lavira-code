#!/usr/bin/env python3
"""Run the frozen three-sequence EXP-072 Level-1 architecture test."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import execute, has_episode_end, resolved_condition_overrides
from eval_scripts.run_exp070 import level1_gates
from eval_scripts.treatment_contract import validate_resolved_config, write_run_evaluation


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp072_unified_recovery_level1.json",
))


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def source_fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def artifact_path(artifacts: Path, registered_path: str) -> Path:
    path = Path(registered_path)
    if path.parts and path.parts[0] == "artifacts":
        return artifacts.joinpath(*path.parts[1:])
    return ROOT / path


def plan(protocol: dict) -> list[dict]:
    return [
        {
            "trial_index": index,
            "condition": "mechanism",
            "role": "level1_feasibility",
            **unit,
        }
        for index, unit in enumerate(
            protocol["selection_contract"]["selected_units"], 1
        )
    ]


def architecture_gates(
    events: list[dict],
    treatment: dict,
    *,
    accumulated_evidence: bool = False,
    stop_v2: bool = False,
) -> dict[str, bool]:
    gates = level1_gates(events, treatment)
    patch_index = next(
        (
            index
            for index, event in enumerate(events)
            if event.get("event") == "confirmed_instruction_patch_applied"
        ),
        None,
    )
    patch = events[patch_index] if patch_index is not None else {}
    post_patch_events = events[patch_index + 1 :] if patch_index is not None else []
    if accumulated_evidence:
        lifecycle_names = (
            "landmark_mismatch_opportunity",
            "landmark_mismatch_recovery_activated",
            "dialogue_help_requested",
            "confirmed_instruction_patch_applied",
            "dialogue_facts_updated",
            "stale_route_state_invalidated",
        )
        lifecycle_indexes = [
            next(
                (
                    index
                    for index, event in enumerate(events)
                    if event.get("event") == name
                ),
                None,
            )
            for name in lifecycle_names
        ]
        gates.pop("immediate_lifecycle", None)
        gates["ordered_accumulated_lifecycle"] = (
            all(index is not None for index in lifecycle_indexes)
            and lifecycle_indexes == sorted(lifecycle_indexes)
        )
        gates["canonical_state_committed"] = any(
            event.get("event") == "canonical_task_state_committed"
            and event.get("objective_id") == patch.get("objective_id")
            and event.get("route_version") == patch.get("route_version")
            for event in post_patch_events
        )
    outcomes = [
        event
        for event in post_patch_events
        if event.get("event") == "canonical_action_outcome_recorded"
    ]

    def transaction_is_bound(event: dict) -> bool:
        command = event.get("command") or {}
        outcome = event.get("outcome") or {}
        return all(
            (
                command.get("command_id"),
                command.get("command_id") == outcome.get("command_id"),
                command.get("objective_id") == outcome.get("objective_id"),
                command.get("route_version") == outcome.get("route_version"),
                command.get("expected_outcome") == outcome.get("expected_outcome"),
            )
        )

    def terminal_is_bound(event: dict) -> bool:
        command = event.get("command") or {}
        outcome = event.get("outcome") or {}
        if command.get("expected_outcome") != "episode_terminal":
            return True
        return all(
            (
                command.get("terminal_proposal_id"),
                command.get("terminal_snapshot_digest"),
                command.get("terminal_proposal_id")
                == outcome.get("terminal_proposal_id"),
                command.get("terminal_snapshot_digest")
                == outcome.get("terminal_snapshot_digest"),
            )
        )

    gates.update(
        {
            "canonical_action_transaction_closed": bool(outcomes)
            and all(transaction_is_bound(event) for event in outcomes),
            "post_replacement_objective_bound": bool(outcomes)
            and all(
                (event.get("command") or {}).get("objective_id")
                == patch.get("objective_id")
                for event in outcomes
            ),
            "terminal_snapshot_bound": all(
                terminal_is_bound(event) for event in outcomes
            ),
        }
    )
    if stop_v2:
        stop_dispositions = [
            event
            for event in events
            if event.get("event") == "enforced_gate_disposition"
            and event.get("candidate_action") == "STOP"
        ]
        terminal_commands = [
            event
            for event in events
            if event.get("event") == "canonical_action_outcome_recorded"
            and (event.get("command") or {}).get("expected_outcome")
            == "episode_terminal"
        ]
        terminal_dispositions = [
            event.get("final_disposition")
            for event in events
            if event.get("final_disposition")
        ]
        final_disposition = bool(terminal_dispositions) and (
            terminal_dispositions[-1]
            in {
                "evidence_supported",
                "best_effort_residual_uncertainty",
                "terminal_verification_contradicted",
                "terminal_verification_safe_failure",
            }
        )
        gates.update(
            {
                "stop_v2_bounded_attempts": 1 <= len(stop_dispositions) <= 3,
                "stop_v2_terminal_disposition": final_disposition,
                "stop_v2_exactly_one_terminal_command": (
                    len(terminal_commands) == 1
                ),
                "stop_v2_correction_audited": (
                    len(stop_dispositions) == 1
                    or any(
                        event.get("event")
                        in {
                            "terminal_directed_correction_requested",
                            "terminal_geometry_target_selected",
                        }
                        for event in events
                    )
                ),
            }
        )
    return gates


def verdict(records: list[dict], planned: int, threshold: int) -> str:
    if any(not all(record["gates"].values()) for record in records):
        return "code_gate_failed"
    if len(records) < planned:
        return "partial"
    successes = sum(record["metrics"]["success"] for record in records)
    if successes >= threshold:
        return "level1_passed"
    return "limited_existence" if successes else "navigation_feasibility_failed"


def write_summary(
    protocol: dict,
    artifacts: Path,
    records: list[dict],
    failure: str | None = None,
) -> dict:
    planned = protocol["design"]["planned_runs"]
    threshold = protocol["design"]["success_threshold"]
    result = verdict(records, planned, threshold)
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": (
            "passed"
            if result == "level1_passed"
            else "failed"
            if result != "partial" or failure
            else "partial"
        ),
        "verdict": result,
        "planned_runs": planned,
        "completed_runs": len(records),
        "success_threshold": threshold,
        "mechanism_successes": sum(
            record["metrics"]["success"] for record in records
        ),
        "records": records,
        "failure": failure,
        "maximum_claim": protocol["maximum_claim"],
    }
    experiment_root = artifacts / "experiments" / protocol["protocol_id"]
    experiment_root.mkdir(parents=True, exist_ok=True)
    (experiment_root / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    (experiment_root / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def checked_prefix(protocol: dict, artifacts: Path, item: dict) -> Path:
    selection = protocol["selection_contract"]
    summary = artifact_path(artifacts, selection["source_summary"])
    if hashlib.sha256(summary.read_bytes()).hexdigest() != selection[
        "source_summary_sha256"
    ]:
        raise RuntimeError("EXP072_SOURCE_SUMMARY_MISMATCH")
    path = artifact_path(artifacts, item["prefix_path"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item[
        "prefix_sha256"
    ]:
        raise RuntimeError(f"EXP072_PREFIX_MISMATCH:{item['run_id']}")
    if len(path.read_text(encoding="utf-8").splitlines()) != item[
        "prefix_decisions"
    ]:
        raise RuntimeError(f"EXP072_PREFIX_COUNT_MISMATCH:{item['run_id']}")
    return path.resolve()


def load_metrics(run_root: Path, episode_id: str) -> dict:
    path = run_root / "metrics/stats_ep_ckpt_val_unseen_r0_w1.json"
    metrics = json.loads(path.read_text(encoding="utf-8"))[episode_id]
    return {
        key: metrics[key]
        for key in (
            "success",
            "oracle_success",
            "spl",
            "ndtw",
            "distance_to_goal",
            "steps_taken",
        )
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = load_protocol()
    items = plan(protocol)
    fingerprint = source_fingerprint(protocol)
    if fingerprint != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP072_CODE_SNAPSHOT_MISMATCH")
    prefixes = {
        item["run_id"]: checked_prefix(protocol, args.artifacts_dir, item)
        for item in items
    }
    if args.dry_run:
        print(json.dumps(items, indent=2))
        return

    required_gpu = protocol["execution"]["required_environment"][
        "CUDA_VISIBLE_DEVICES"
    ]
    if os.environ.get("CUDA_VISIBLE_DEVICES") != required_gpu:
        raise RuntimeError("EXP072_GPU_BINDING_MISMATCH")
    if any(
        (args.artifacts_dir / "runs" / item["run_id"]).exists()
        for item in items
    ):
        raise RuntimeError("EXP072_RUN_ALREADY_EXISTS")

    experiment_root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if experiment_root.exists():
        raise RuntimeError("EXP072_EXPERIMENT_ALREADY_EXISTS")
    experiment_root.mkdir(parents=True)
    (experiment_root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    (experiment_root / "source_manifest.json").write_text(
        json.dumps(
            {
                "sha256": fingerprint,
                "files": protocol["code_snapshot"]["files"],
                "units": [
                    {
                        "run_id": item["run_id"],
                        "prefix_sha256": item["prefix_sha256"],
                    }
                    for item in items
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    records: list[dict] = []
    for item in items:
        prefix = prefixes[item["run_id"]]
        overrides = resolved_condition_overrides(protocol, "mechanism", prefix)
        validate_resolved_config(protocol["treatment_contract"], overrides)
        run_root = args.artifacts_dir / "runs" / item["run_id"]
        code = execute(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=args.artifacts_dir,
            prefix_path=prefix,
            resolved_overrides=overrides,
        )
        if code != 0 or not has_episode_end(run_root):
            write_summary(
                protocol,
                args.artifacts_dir,
                records,
                f"operational_failure:{item['run_id']}",
            )
            raise RuntimeError(
                "EXP072_OPERATIONAL_FAILURE_PARTIAL_ARTIFACTS_RETAINED"
            )
        if source_fingerprint(protocol) != fingerprint:
            write_summary(
                protocol, args.artifacts_dir, records, "runtime_source_changed"
            )
            raise RuntimeError("EXP072_RUNTIME_SOURCE_CHANGED")

        treatment = write_run_evaluation(protocol, run_root)
        trace = run_root / "traces/episode_trace.jsonl"
        events = [
            json.loads(line)
            for line in trace.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        gates = architecture_gates(
            events,
            treatment,
            accumulated_evidence=(
                protocol["treatment_contract"]["state_semantics"].get(
                    "lifecycle_timing"
                )
                == "ordered_accumulated_evidence"
            ),
            stop_v2=bool(
                protocol["treatment_contract"]["state_semantics"].get(
                    "stop_v2_policy"
                )
            ),
        )
        records.append(
            {
                "run_id": item["run_id"],
                "replicate": item["replicate"],
                "episode_id": item["episode_id"],
                "source_normal_run": item["normal_run"],
                "source_injected_run": item["injected_run"],
                "gates": gates,
                "terminal_dispositions": [
                    event.get("final_disposition")
                    for event in events
                    if event.get("final_disposition")
                ],
                "metrics": load_metrics(run_root, item["episode_id"]),
            }
        )
        summary = write_summary(protocol, args.artifacts_dir, records)
        print(
            json.dumps(
                {
                    "completed_runs": len(records),
                    "latest": records[-1],
                    "verdict": summary["verdict"],
                },
                indent=2,
            ),
            flush=True,
        )
        if not all(gates.values()):
            raise RuntimeError(f"EXP072_CODE_GATE_FAILED:{item['run_id']}")
    print(
        json.dumps(
            write_summary(protocol, args.artifacts_dir, records), indent=2
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
