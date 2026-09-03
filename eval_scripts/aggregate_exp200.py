#!/usr/bin/env python3
"""Aggregate the fresh post-EXP-199 three-condition admission smoke."""

from __future__ import annotations

import json
import os
from pathlib import Path

from eval_scripts.aggregate_exp191 import build_summary as build_base_summary
from eval_scripts.aggregate_exp192 import terminal_closure_audit
from eval_scripts.aggregate_exp198 import map_domain_audit
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp200 import load_protocol


def conditional_terminal_closure_audit(run_root: Path) -> dict:
    audit = terminal_closure_audit(run_root)
    attempted = bool(audit["final_dispositions"])
    return {
        **audit,
        "terminal_opportunity": attempted,
        "valid": (
            audit["valid"]
            if attempted
            else not audit["unsupported_allowed_proposal_ids"]
        ),
    }


def build_summary(artifacts: Path, protocol: dict | None = None) -> dict:
    protocol = protocol or load_protocol()
    summary = build_base_summary(artifacts, protocol)
    records = summary.get("records", [])
    domain_audits = {
        record["run_id"]: map_domain_audit(
            artifacts / "runs" / record["run_id"], protocol
        )
        for record in records
    }
    mechanism_terminal_audits = {
        record["run_id"]: conditional_terminal_closure_audit(
            artifacts / "runs" / record["run_id"]
        )
        for record in records
        if record.get("condition") == "mechanism"
    }
    complete = summary.get("status") == "complete"
    summary["canonical_map_domain_audits"] = domain_audits
    summary["mechanism_terminal_closure_audits"] = mechanism_terminal_audits
    summary["gates"]["all_runs_use_restored_48m_domain"] = bool(
        complete
        and len(domain_audits) == protocol["design"]["planned_runs"]
        and all(audit["initial_pose_centered_in_48m_domain"] for audit in domain_audits.values())
        and not any(audit["outside_pose_failure"] for audit in domain_audits.values())
    )
    summary["gates"]["mechanism_terminal_authority_invariant"] = bool(
        complete
        and len(mechanism_terminal_audits) == protocol["design"]["episodes"]
        and all(audit["valid"] for audit in mechanism_terminal_audits.values())
    )
    summary["passed"] = complete and all(summary["gates"].values())
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-200/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({
        "status": summary["status"],
        "passed": summary["passed"],
        "gates": summary["gates"],
        "condition_summary": summary["condition_summary"],
        "paired": summary["paired"],
    }, indent=2))
    if summary["status"] == "complete" and not summary["passed"]:
        raise RuntimeError("EXP200_FULL_SYSTEM_ADMISSION_GATE_FAILED")


if __name__ == "__main__":
    main()
