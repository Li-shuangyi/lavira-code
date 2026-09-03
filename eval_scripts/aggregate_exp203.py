#!/usr/bin/env python3
"""Condition evidence delivery on an audited Canonical visual frontier."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp202 import build_summary as build_exp202_summary
from eval_scripts.exp009_common import ROOT


PROTOCOL_PATH = (
    ROOT / "experiment_protocols/exp203_conditional_evidence_delivery_audit.json"
)
SOURCE_SUMMARY = ROOT / "artifacts/experiments/EXP-202/summary.json"


def trace_events(run_root: Path) -> list[dict]:
    trace = run_root / "traces/episode_trace.jsonl"
    if not trace.is_file():
        return []
    return [
        json.loads(line)
        for line in trace.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def conditional_evidence_delivery(
    audit: dict, frontier_checks: list[dict]
) -> dict:
    """Accept complete delivery or an explicitly audited no-frontier branch."""
    atomic = int(audit.get("atomic_observations", 0))
    beliefs = int(audit.get("belief_snapshots", 0))
    ready = int(audit.get("ready_snapshots", 0))
    questions = int(audit.get("questions", 0))
    lifecycle = audit.get("lifecycle") or {}
    delivered = atomic >= 1 and beliefs >= 1
    no_frontier = bool(
        frontier_checks
        and atomic == 0
        and beliefs == 0
        and ready == 0
        and questions == 0
        and not lifecycle.get("activation", False)
        and all(
            check.get("enabled") is True
            and check.get("visual_search_active") is False
            and check.get("coverage_disposition") == "inactive"
            for check in frontier_checks
        )
    )
    return {
        "valid": delivered or no_frontier,
        "branch": (
            "evidence_delivered"
            if delivered
            else "canonical_frontier_not_reached"
            if no_frontier
            else "invalid"
        ),
        "atomic_observations": atomic,
        "belief_snapshots": beliefs,
        "ready_snapshots": ready,
        "questions": questions,
        "frontier_check_count": len(frontier_checks),
        "frontier_checks": frontier_checks,
    }


def build_summary(artifacts: Path) -> dict:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    source_bytes = SOURCE_SUMMARY.read_bytes() if SOURCE_SUMMARY.is_file() else b""
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    source_hash_valid = (
        bool(source_bytes)
        and source_hash == protocol["source_summary_sha256"]
    )
    source = build_exp202_summary(artifacts)
    source_map = source.get("run_source_map", {})
    audits = {}
    for record in source.get("records", []):
        if record.get("condition") != "mechanism":
            continue
        alias = record["run_id"]
        physical_run_id = source_map.get(alias, alias)
        checks = [
            event
            for event in trace_events(artifacts / "runs" / physical_run_id)
            if event.get("event") == "atomic_target_selection_skipped"
        ]
        audits[alias] = conditional_evidence_delivery(
            source["mechanism_audits"][alias], checks
        )

    inherited_gates = dict(source.get("gates", {}))
    inherited_gates.pop("mechanism_evidence_delivery", None)
    gates = {
        "source_summary_hash_valid": source_hash_valid,
        "source_complete_nine_runs": (
            source.get("status") == "complete"
            and source.get("gates", {}).get("nine_operational_runs") is True
        ),
        "conditional_mechanism_evidence_delivery": (
            len(audits) == 3 and all(audit["valid"] for audit in audits.values())
        ),
        "all_other_exp202_admission_gates": bool(
            inherited_gates and all(inherited_gates.values())
        ),
    }
    return {
        "protocol_id": "EXP-203",
        "source_protocol_id": "EXP-202",
        "status": "complete" if source.get("status") == "complete" else "incomplete",
        "passed": all(gates.values()),
        "source_summary_sha256": source_hash,
        "gates": gates,
        "conditional_evidence_delivery_audits": audits,
        "condition_summary": source.get("condition_summary"),
        "paired": source.get("paired"),
        "maximum_claim": protocol["maximum_claim"],
    }


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-203/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not summary["passed"]:
        raise RuntimeError("EXP203_CONDITIONAL_EVIDENCE_DELIVERY_GATE_FAILED")


if __name__ == "__main__":
    main()
