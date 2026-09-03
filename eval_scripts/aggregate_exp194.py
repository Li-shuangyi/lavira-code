#!/usr/bin/env python3
"""Evaluate the replay-isolated NBV and invariant successor."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp170 import mechanism_audit, trace_events
from eval_scripts.aggregate_exp192 import terminal_closure_audit
from eval_scripts.aggregate_exp193 import nbv_bucket_arrival_audit
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp087 import has_episode_end
from eval_scripts.run_exp194 import load_protocol


RUN_ID = "exp194-u01-ep1301-mechanism"


def replay_audit(run_root: Path, protocol: dict) -> dict:
    events = trace_events(run_root)
    contract = protocol["replay_contract"]
    replayed = []
    indexes = []
    live = []
    for event in events:
        if event.get("event") not in {
            "language_action_decision", "vision_action_decision"
        }:
            continue
        output = event.get("decision") or event.get("bbox") or {}
        metadata = output.get("_decision_replay")
        if metadata is None:
            live.append(event)
        else:
            replayed.append(event)
            indexes.append(metadata.get("index"))
    first_live = live[0] if live else {}
    atomic = next((
        event for event in events
        if event.get("event") == "atomic_landmark_observation"
    ), {})
    prefix = ROOT / contract["prefix_path"]
    expected_indexes = list(range(contract["decision_count"]))
    valid = (
        prefix.is_file()
        and hashlib.sha256(prefix.read_bytes()).hexdigest()
        == contract["prefix_sha256"]
        and sorted(set(indexes)) == expected_indexes
        and first_live.get("event") == contract["first_live_kind"]
        and first_live.get("step") == contract["first_live_step"]
        and atomic.get("step") == contract["atomic_entry_step"]
    )
    return {
        "replay_events": len(replayed),
        "replayed_decisions": len(set(indexes)),
        "replay_count_exact": sorted(set(indexes)) == expected_indexes,
        "first_live_kind": first_live.get("event"),
        "first_live_step": first_live.get("step"),
        "atomic_entry_step": atomic.get("step"),
        "atomic_workflow_live_after_replayed_trigger": bool(atomic),
        "valid": valid,
    }


def conditional_coverage_audit(run_root: Path, expected_sha256: str) -> dict:
    trace = run_root / "traces/episode_trace.jsonl"
    digest_exact = (
        trace.is_file()
        and hashlib.sha256(trace.read_bytes()).hexdigest() == expected_sha256
    )
    events = trace_events(run_root) if trace.is_file() else []
    evidence = {}
    for event in events:
        item = event.get("evidence_item") or {}
        if item.get("producer") == "legacy_landmark_observation_adapter":
            evidence[item["evidence_id"]] = item
    ready = next((
        event for event in events
        if event.get("event") == "landmark_belief_snapshot_committed"
        and event.get("ask_ready") is True
    ), None)
    selected_ids = []
    if ready:
        for belief in ready["belief_set"]["beliefs"]:
            if belief.get("belief_type") == "bounded_visual_verification_complete":
                selected_ids = [
                    evidence_id
                    for evidence_id in belief.get("supporting_evidence_ids", [])
                    if evidence_id in evidence
                ]
    selected = [evidence[evidence_id] for evidence_id in selected_ids]
    coverage_ids = {
        item.get("provenance", {}).get("visual_coverage_id") for item in selected
    }
    location_ids = {
        item.get("provenance", {}).get("location_id") for item in selected
    }
    revisions = {
        item.get("provenance", {}).get("spatial_revision") for item in selected
    }
    revision_opportunity = len(revisions) > 1
    valid = (
        digest_exact
        and ready is not None
        and len(selected) >= 2
        and len(coverage_ids) == 1
        and None not in coverage_ids
        and len(location_ids) >= 2
        and None not in location_ids
        and None not in revisions
    )
    return {
        "source_trace_digest_exact": digest_exact,
        "ready_belief": ready is not None,
        "negative_evidence_ids": selected_ids,
        "coverage_ids": sorted(str(value) for value in coverage_ids),
        "location_ids": sorted(str(value) for value in location_ids),
        "spatial_revisions": sorted(int(value) for value in revisions),
        "cross_revision_opportunity": revision_opportunity,
        "cross_revision_result": "pass" if revision_opportunity else "not_applicable",
        "valid": valid,
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    run_root = artifacts / "runs" / RUN_ID
    operational = has_episode_end(run_root)
    state_path = run_root / "state_isolation.json"
    treatment_path = run_root / "treatment_delivery.json"
    state_valid = state_path.is_file() and json.loads(
        state_path.read_text()
    ).get("valid") is True
    treatment_valid = treatment_path.is_file() and json.loads(
        treatment_path.read_text()
    ).get("contract_valid") is True
    replay = replay_audit(run_root, protocol) if run_root.exists() else {"valid": False}
    nbv = nbv_bucket_arrival_audit(run_root) if run_root.exists() else {"valid": False}
    lifecycle = mechanism_audit(run_root) if run_root.exists() else {}
    terminal = terminal_closure_audit(run_root) if run_root.exists() else {"valid": False}
    immutable = protocol["immutable_exp193_ep655"]
    coverage = conditional_coverage_audit(
        artifacts / "runs" / immutable["run_id"], immutable["trace_sha256"]
    )
    lifecycle_valid = bool(
        lifecycle
        and lifecycle["ready_snapshots"] == 1
        and lifecycle["questions"] == 1
        and all(lifecycle["lifecycle"][key] for key in (
            "activation", "answer_confirmed", "objective_replaced", "route_invalidated",
        ))
        and lifecycle["authority_violations"] == 0
    )
    gates = {
        "one_operational_run": operational,
        "state_isolation": state_valid,
        "treatment_configuration": treatment_valid,
        "replay_boundary": replay["valid"],
        "nbv_bucket_arrival": nbv["valid"],
        "ready_ask_replacement_lifecycle": lifecycle_valid,
        "terminal_authority_invariant": terminal["valid"],
        "ep655_conditional_coverage_transaction": coverage["valid"],
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if operational else "partial",
        "passed": operational and all(gates.values()),
        "run_id": RUN_ID,
        "gates": gates,
        "replay_audit": replay,
        "nbv_bucket_arrival": nbv,
        "lifecycle": lifecycle,
        "terminal_closure": terminal,
        "immutable_ep655_coverage": coverage,
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-194/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP194_REPLAYED_NBV_INVARIANT_GATE_FAILED")


if __name__ == "__main__":
    main()
