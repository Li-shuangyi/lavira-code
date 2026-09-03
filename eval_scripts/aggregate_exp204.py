#!/usr/bin/env python3
"""Aggregate EXP-204 effect while auditing current mechanism authority."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts import aggregate_exp087
from eval_scripts.aggregate_exp170 import mechanism_audit, trace_events
from eval_scripts.aggregate_exp173 import nbv_authority_audit
from eval_scripts.aggregate_exp174 import nbv_locality_audit
from eval_scripts.aggregate_exp175 import terminal_spatial_support_audit
from eval_scripts.aggregate_exp198 import map_domain_audit
from eval_scripts.aggregate_exp200 import conditional_terminal_closure_audit
from eval_scripts.aggregate_exp203 import conditional_evidence_delivery
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp204 import load_protocol


def mechanism_integrity(run_root: Path, protocol: dict) -> dict:
    audit = mechanism_audit(run_root)
    frontier = [
        event for event in trace_events(run_root)
        if event.get("event") == "atomic_target_selection_skipped"
    ]
    evidence = conditional_evidence_delivery(audit, frontier)
    nbv_authority = nbv_authority_audit(run_root)
    nbv_locality = nbv_locality_audit(run_root)
    terminal = conditional_terminal_closure_audit(run_root)
    terminal_spatial = terminal_spatial_support_audit(run_root)
    domain = map_domain_audit(run_root, protocol)
    checks = {
        "conditional_evidence_delivery": evidence["valid"],
        "conditional_ask_authorization": audit["conditional_valid"],
        "zero_authority_violations": audit["authority_violations"] == 0,
        "canonical_nbv_delivery": nbv_authority["delivery_valid"],
        "local_nbv_radius": nbv_locality["valid"],
        "conditional_terminal_authority": terminal["valid"],
        "allowed_stops_have_spatial_support": terminal_spatial["valid"],
        "canonical_map_domain": (
            domain["initial_pose_centered_in_48m_domain"]
            and not domain["outside_pose_failure"]
        ),
    }
    return {
        "valid": all(checks.values()),
        "checks": checks,
        "evidence_delivery": evidence,
        "mechanism": audit,
        "nbv_authority": nbv_authority,
        "nbv_locality": nbv_locality,
        "terminal": terminal,
        "terminal_spatial": terminal_spatial,
        "map_domain": domain,
    }


def build_summary(artifacts: Path) -> dict:
    protocol = load_protocol()
    protocol_path = artifacts / "experiments/EXP-204/protocol.json"
    aggregate_exp087.PROTOCOL_PATH = protocol_path
    aggregate_exp087.main()
    output = artifacts / "experiments/EXP-204/summary.json"
    summary = json.loads(output.read_text(encoding="utf-8"))
    audits = {
        record["run_id"]: mechanism_integrity(
            artifacts / "runs" / record["run_id"], protocol
        )
        for record in summary["records"]
        if record["condition"] == "mechanism"
    }
    invalid = [run_id for run_id, audit in audits.items() if not audit["valid"]]
    complete = summary["status"] == "complete"
    summary["mechanism_integrity_audits"] = audits
    summary["integrity"]["mechanism_integrity_invalid_runs"] = invalid
    summary["integrity"]["mechanism_integrity_complete"] = (
        complete and len(audits) == 30 and not invalid
    )
    if invalid:
        summary["verdict"] = "invalid_system_integrity"
    elif complete and summary["verdict"] == "positive_signal":
        summary["verdict"] = "positive_signal_with_valid_integrity"
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    print(json.dumps({
        "status": summary["status"],
        "verdict": summary["verdict"],
        "canonical_runs": summary["canonical_runs"],
        "complete_paired_units": summary["complete_paired_units"],
        "condition_summary": summary["condition_summary"],
        "paired_mechanism_vs_injected": summary["paired_mechanism_vs_injected"],
        "integrity": summary["integrity"],
    }, indent=2))
    if summary["integrity"]["mechanism_integrity_invalid_runs"]:
        raise RuntimeError("EXP204_MECHANISM_INTEGRITY_FAILED")


if __name__ == "__main__":
    main()
