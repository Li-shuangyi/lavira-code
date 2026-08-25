#!/usr/bin/env python3
"""Run one frozen STOP-bearing recovery sequence through the integrated runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import (
    execute,
    extract_prefix,
    has_episode_end,
    resolved_condition_overrides,
)
from eval_scripts.run_exp072 import architecture_gates, load_metrics
from eval_scripts.treatment_contract import (
    validate_resolved_config,
    write_run_evaluation,
)


PROTOCOL_PATH = Path(
    os.environ.get(
        "MIS_VLN_PROTOCOL_PATH",
        ROOT / "experiment_protocols/exp116_stop_v2_frozen_live.json",
    )
)


STOP_ONLY_GATE_NAMES = (
    "operational_complete",
    "treatment_contract_valid",
    "authority_safe",
    "terminal_snapshot_bound",
    "stop_v2_bounded_attempts",
    "stop_v2_terminal_disposition",
    "stop_v2_exactly_one_terminal_command",
    "stop_v2_correction_audited",
    "frozen_stop_replayed",
    "evidence_supported_terminal",
    "terminal_stop_transaction_closed",
)


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def write_summary(root: Path, protocol: dict, record: dict, status: str):
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": status,
        "record": record,
        "maximum_claim": protocol["maximum_claim"],
    }
    (root / "trials.jsonl").write_text(
        json.dumps(record) + "\n", encoding="utf-8"
    )
    (root / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def terminal_stop_transaction_closed(events: list[dict]) -> bool:
    commands = [
        event["command"]
        for event in events
        if event.get("event") == "canonical_command_prepared"
        and (event.get("command") or {}).get("action") == 0
    ]
    outcomes = [
        event
        for event in events
        if event.get("event") == "canonical_action_outcome_recorded"
        and (event.get("command") or {}).get("action") == 0
        and (event.get("outcome") or {}).get("status") == "matched"
    ]
    return (
        len(commands) == 1
        and len(outcomes) == 1
        and outcomes[0]["command"]["command_id"]
        == commands[0]["command_id"]
        and outcomes[0]["outcome"]["command_id"]
        == commands[0]["command_id"]
        and outcomes[0]["outcome"].get("terminal_snapshot_digest")
        == commands[0].get("terminal_snapshot_digest")
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP116_CODE_SNAPSHOT_MISMATCH")
    source = ROOT / protocol["frozen_source"]["trace_path"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != protocol[
        "frozen_source"
    ]["trace_sha256"]:
        raise RuntimeError("EXP116_SOURCE_TRACE_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": protocol["protocol_id"], "status": "ready"}))
        return

    experiment_root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    source_root = args.artifacts_dir / "sources" / protocol["protocol_id"]
    run_id = protocol["run_id"]
    run_root = args.artifacts_dir / "runs" / run_id
    if experiment_root.exists() or source_root.exists() or run_root.exists():
        raise RuntimeError("EXP116_ARTIFACT_ALREADY_EXISTS")
    prefix = source_root / "ep1148-through-first-stop.jsonl"
    digest, count = extract_prefix(
        source, prefix, protocol["frozen_source"]["decision_count"]
    )
    if count != protocol["frozen_source"]["decision_count"] or digest != protocol[
        "frozen_source"
    ]["prefix_sha256"]:
        raise RuntimeError("EXP116_PREFIX_MISMATCH")

    experiment_root.mkdir(parents=True)
    (experiment_root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )
    (experiment_root / "source_manifest.json").write_text(
        json.dumps(
            {
                "source_trace_sha256": protocol["frozen_source"]["trace_sha256"],
                "prefix_sha256": digest,
                "decision_count": count,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    overrides = resolved_condition_overrides(protocol, "mechanism", prefix.resolve())
    validate_resolved_config(protocol["treatment_contract"], overrides)
    code = execute(
        protocol=protocol,
        episode_id=protocol["episode_id"],
        condition="mechanism",
        run_id=run_id,
        trial_index=1,
        artifacts=args.artifacts_dir,
        prefix_path=prefix.resolve(),
        resolved_overrides=overrides,
    )
    if code != 0 or not has_episode_end(run_root):
        write_summary(
            experiment_root,
            protocol,
            {"run_id": run_id, "failure": "operational_failure"},
            "failed",
        )
        raise RuntimeError("EXP116_OPERATIONAL_FAILURE")
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP116_RUNTIME_SOURCE_CHANGED")

    treatment = write_run_evaluation(protocol, run_root)
    events = [
        json.loads(line)
        for line in (run_root / "traces/episode_trace.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    gates = architecture_gates(
        events,
        treatment,
        accumulated_evidence=True,
        stop_v2=True,
    )
    final_dispositions = [
        event.get("final_disposition")
        for event in events
        if event.get("final_disposition")
    ]
    gates.update(
        {
            "frozen_stop_replayed": any(
                event.get("event") == "vision_action_decision"
                and (event.get("bbox") or {}).get("action") == "STOP"
                and (event.get("bbox") or {}).get("_decision_replay")
                for event in events
            ),
            "evidence_supported_terminal": (
                final_dispositions == ["evidence_supported"]
            ),
            "terminal_stop_transaction_closed": (
                terminal_stop_transaction_closed(events)
            ),
        }
    )
    gate_scope = protocol.get("gate_scope", "full_recovery_and_stop")
    evaluated_gates = (
        {name: gates[name] for name in STOP_ONLY_GATE_NAMES}
        if gate_scope == "stop_only"
        else gates
    )
    record = {
        "run_id": run_id,
        "episode_id": protocol["episode_id"],
        "gates": gates,
        "gate_scope": gate_scope,
        "evaluated_gates": evaluated_gates,
        "terminal_dispositions": final_dispositions,
        "metrics": load_metrics(run_root, protocol["episode_id"]),
    }
    passed = all(evaluated_gates.values())
    summary = write_summary(
        experiment_root, protocol, record, "passed" if passed else "failed"
    )
    print(json.dumps(summary, indent=2), flush=True)
    if not passed:
        raise RuntimeError("EXP116_LIVE_GATE_FAILED")


if __name__ == "__main__":
    main()
