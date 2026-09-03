#!/usr/bin/env python3
"""Fail-closed aggregate for the two invariant-repair live probes."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp170 import mechanism_audit, trace_events
from eval_scripts.aggregate_exp175 import terminal_spatial_support_audit
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp192 import load_protocol
from eval_scripts.run_exp087 import has_episode_end, validate_state_isolation
from eval_scripts.treatment_contract import write_run_evaluation


def coverage_transaction_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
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
    negative_ids = []
    if ready:
        for belief in ready["belief_set"]["beliefs"]:
            if belief.get("belief_type") == "bounded_visual_verification_complete":
                negative_ids = [
                    evidence_id
                    for evidence_id in belief.get("supporting_evidence_ids", [])
                    if evidence_id in evidence
                ]
    selected = [evidence[evidence_id] for evidence_id in negative_ids]
    coverage_ids = {
        item.get("provenance", {}).get("visual_coverage_id")
        for item in selected
    }
    revisions = {
        item.get("provenance", {}).get("spatial_revision")
        for item in selected
    }
    return {
        "ready_belief": ready is not None,
        "negative_evidence_ids": negative_ids,
        "coverage_ids": sorted(str(value) for value in coverage_ids),
        "spatial_revisions": sorted(int(value) for value in revisions),
        "valid": (
            ready is not None
            and len(selected) >= 2
            and len(coverage_ids) == 1
            and None not in coverage_ids
            and len(revisions) >= 2
            and None not in revisions
        ),
    }


def terminal_closure_audit(run_root: Path) -> dict:
    events = trace_events(run_root)
    final_dispositions = [
        event.get("final_disposition")
        for event in events
        if event.get("final_disposition")
    ]
    spatial = terminal_spatial_support_audit(run_root)
    unsupported_allows = [
        event.get("proposal_id")
        for event in events
        if event.get("event") == "enforced_gate_disposition"
        and event.get("candidate_action") == "STOP"
        and event.get("gate_decision") == "allow"
        and "spatial_terminal_support" in (event.get("missing_evidence") or [])
    ]
    terminal = [
        value for value in final_dispositions
        if value in {
            "evidence_supported",
            "terminal_verification_safe_failure",
            "terminal_verification_contradicted",
        }
    ]
    return {
        "final_dispositions": final_dispositions,
        "unsupported_allowed_proposal_ids": unsupported_allows,
        "spatial_support": spatial,
        "valid": bool(terminal) and not unsupported_allows and spatial["valid"],
    }


def build_summary(
    artifacts: Path,
    protocol: dict | None = None,
    *,
    run_prefix: str = "exp192",
) -> dict:
    protocol = protocol or load_protocol()
    run_roots = {
        episode_id: artifacts / "runs" / (
            f"{run_prefix}-u{index:02d}-ep{episode_id}-mechanism"
        )
        for index, episode_id in enumerate(
            protocol["cohort_selection"]["episode_ids"], 1
        )
    }
    complete = all(has_episode_end(path) for path in run_roots.values())
    records = {}
    for episode_id, run_root in run_roots.items():
        if not has_episode_end(run_root):
            continue
        isolation = validate_state_isolation(run_root, "mechanism")
        treatment = write_run_evaluation(protocol, run_root)
        lifecycle = mechanism_audit(run_root)
        records[episode_id] = {
            "run_id": run_root.name,
            "state_isolation": isolation,
            "treatment": treatment,
            "lifecycle": lifecycle,
            "coverage_transaction": coverage_transaction_audit(run_root),
            "terminal_closure": terminal_closure_audit(run_root),
        }
    lifecycle_valid = all(
        record["lifecycle"]["ready_snapshots"] == 1
        and record["lifecycle"]["questions"] == 1
        and all(
            record["lifecycle"]["lifecycle"][key]
            for key in (
                "activation", "answer_confirmed",
                "objective_replaced", "route_invalidated",
            )
        )
        for record in records.values()
    )
    gates = {
        "two_operational_runs": complete and len(records) == 2,
        "state_isolation": complete and all(
            record["state_isolation"]["valid"] for record in records.values()
        ),
        "treatment_configuration": complete and all(
            record["treatment"]["contract_valid"] for record in records.values()
        ),
        "ready_ask_replacement_lifecycle": complete and lifecycle_valid,
        "ep655_cross_revision_coverage_transaction": (
            complete
            and records.get("655", {}).get("coverage_transaction", {}).get("valid")
            is True
        ),
        "terminal_authority_invariant": complete and all(
            record["terminal_closure"]["valid"] for record in records.values()
        ),
        "zero_authority_violations": complete and all(
            record["lifecycle"]["authority_violations"] == 0
            for record in records.values()
        ),
    }
    return {
        "protocol_id": protocol["protocol_id"],
        "status": "complete" if complete else "partial",
        "passed": complete and all(gates.values()),
        "gates": gates,
        "records": records,
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts, load_protocol())
    output = artifacts / "experiments/EXP-192/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP192_INVARIANT_REPAIR_GATE_FAILED")


if __name__ == "__main__":
    main()
