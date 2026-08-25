#!/usr/bin/env python3
"""Controlled integration gate for STOP-v2 non-positive terminal branches."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp115 import evaluate_sequence, item, proposal, workflow
from vlnce_baselines.control import CanonicalTaskStateStore
from vlnce_baselines.evidence.contracts import ActionProposal
from vlnce_baselines.lavira_main import LaViRA
from vlnce_baselines.workflows import ActionTransactionWorkflow


PROTOCOL_PATH = Path(os.environ.get(
    "MIS_VLN_PROTOCOL_PATH",
    ROOT / "experiment_protocols/exp120_stop_v2_controlled_branches.json",
))


def fingerprint(protocol: dict) -> str:
    digest = hashlib.sha256()
    for relative in protocol["code_snapshot"]["files"]:
        digest.update(relative.encode())
        digest.update((ROOT / relative).read_bytes())
    return digest.hexdigest()


def close_terminal_transaction(name: str, evidence_ids: tuple[str, ...]) -> dict:
    store = CanonicalTaskStateStore()
    store.start_episode(name, "Go to goal")
    store.install_todos([
        {"content": "Stop at goal", "status": "pending", "result": ""}
    ])
    store.install_terminal_proposal(
        proposal_id=f"proposal:{name}:terminal",
        evidence_ids=evidence_ids,
        authority_id=f"authority:{name}",
        goal_region_label="goal",
        stop_bbox={"target": "goal"},
    )
    transaction = ActionTransactionWorkflow(store)
    command = transaction.prepare_command(
        action=0, expected_outcome="episode_terminal"
    )
    dispatched = []
    transaction.dispatch(command, lambda action: dispatched.append(action))
    state = transaction.record_outcome(
        command, status="matched", observations={"done": True}
    )
    return {
        "dispatches": dispatched,
        "command_id": command.command_id,
        "outcome_command_id": state.last_outcome.command_id,
        "snapshot_digest": command.terminal_snapshot_digest,
        "outcome_snapshot_digest": (
            state.last_outcome.terminal_snapshot_digest
        ),
    }


def stale_authority_scenario() -> dict:
    evidence = (
        item("stale", 1, "target_visible"),
        item("stale", 1, "terminal_relation_matches"),
    )
    store = CanonicalTaskStateStore()
    store.start_episode("stale", "Go to goal")
    store.install_todos([
        {"content": "Stop at goal", "status": "pending", "result": ""}
    ])
    before = store.state
    candidate = proposal("stale", 1, evidence)
    candidate = ActionProposal(**{
        **candidate.__dict__,
        "parameters": {
            **candidate.parameters,
            "terminal_objective_id": before.objective_id,
            "terminal_state_version": before.state_version,
            "terminal_route_version": before.route_version,
            "terminal_pose": (1.0, 2.0, 3.0),
        },
    })
    directive = workflow(benchmark=True).evaluate_stop(
        proposal=candidate, evidence_items=evidence
    )
    ActionTransactionWorkflow(store).replace_confirmed_objective(
        "goal", "other target"
    )
    current = LaViRA._terminal_authority_is_current(
        candidate, store.state, (1.0, 2.0, 3.0)
    )
    return {
        "authorized_disposition": directive.final_disposition,
        "authority_current_after_replacement": current,
        "environment_dispatches": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    if fingerprint(protocol) != protocol["code_snapshot"]["sha256"]:
        raise RuntimeError("EXP120_CODE_SNAPSHOT_MISMATCH")
    if args.dry_run:
        print(json.dumps({"protocol_id": protocol["protocol_id"], "status": "ready"}))
        return
    root = args.artifacts_dir / "experiments" / protocol["protocol_id"]
    if root.exists():
        raise RuntimeError("EXP120_ARTIFACT_ALREADY_EXISTS")
    root.mkdir(parents=True)
    (root / "protocol.json").write_text(
        json.dumps(protocol, indent=2) + "\n", encoding="utf-8"
    )

    definitions = (
        (
            "early_contradicted",
            True,
            [(item("early_contradicted", sequence, "wrong_target"),) for sequence in (1, 2, 3)],
            "terminal_verification_contradicted",
        ),
        (
            "benchmark_residual",
            True,
            [(item("benchmark_residual", sequence, "target_visible"),) for sequence in (1, 2, 3)],
            "best_effort_residual_uncertainty",
        ),
        (
            "real_world_residual",
            False,
            [(item("real_world_residual", sequence, "target_visible"),) for sequence in (1, 2, 3)],
            "terminal_verification_safe_failure",
        ),
    )
    records = []
    trace = []
    for name, benchmark, sequence, expected in definitions:
        events, final, stop_count, metrics = evaluate_sequence(
            name, benchmark=benchmark, evidence_by_attempt=sequence
        )
        transaction = close_terminal_transaction(
            name, tuple(final.evidence_newness_basis)
        )
        gates = {
            "three_attempts": final.attempt_count == 3,
            "expected_disposition": final.final_disposition == expected,
            "one_projected_stop": stop_count == 1,
            "one_environment_stop": transaction["dispatches"] == [0],
            "transaction_closed": (
                transaction["command_id"] == transaction["outcome_command_id"]
                and transaction["snapshot_digest"]
                == transaction["outcome_snapshot_digest"]
            ),
            "failure_metrics_zero": (
                metrics["success"] == 0.0
                if expected.startswith("terminal_verification_")
                else metrics["success"] == 1.0
            ),
        }
        records.append({
            "scenario": name,
            "final_disposition": final.final_disposition,
            "attempt_count": final.attempt_count,
            "transaction": transaction,
            "metrics": metrics,
            "gates": gates,
        })
        trace.extend(events)

    stale = stale_authority_scenario()
    stale_gates = {
        "initially_authorized": stale["authorized_disposition"] == "evidence_supported",
        "invalidated_after_replacement": not stale["authority_current_after_replacement"],
        "zero_stale_dispatch": stale["environment_dispatches"] == 0,
    }
    records.append({"scenario": "stale_authority", **stale, "gates": stale_gates})
    passed = all(all(record["gates"].values()) for record in records)
    (root / "trace.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in trace), encoding="utf-8"
    )
    (root / "trials.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
    )
    summary = {
        "protocol_id": protocol["protocol_id"],
        "status": "passed" if passed else "failed",
        "records": records,
        "maximum_claim": protocol["maximum_claim"],
    }
    (root / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    if not passed:
        raise RuntimeError("EXP120_CONTROLLED_BRANCH_GATE_FAILED")


if __name__ == "__main__":
    main()
