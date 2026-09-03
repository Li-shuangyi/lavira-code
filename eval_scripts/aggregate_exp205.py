#!/usr/bin/env python3
"""Compose immutable EXP-204 unit 1 with EXP-205 continuation Runs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from eval_scripts import aggregate_exp087
from eval_scripts.aggregate_exp170 import mechanism_audit, trace_events
from eval_scripts.aggregate_exp173 import nbv_authority_audit
from eval_scripts.aggregate_exp174 import nbv_locality_audit
from eval_scripts.aggregate_exp175 import terminal_spatial_support_audit
from eval_scripts.aggregate_exp198 import map_domain_audit
from eval_scripts.aggregate_exp200 import conditional_terminal_closure_audit
from eval_scripts.aggregate_exp203 import conditional_evidence_delivery
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp205 import load_protocol, verify_reused_sources


REUSED_RUNS = {
    f"exp205-u01-ep371-{condition}": f"exp204-u01-ep371-{condition}"
    for condition in ("normal", "injected", "mechanism")
}


def ask_lifecycle_valid(audit: dict) -> bool:
    lifecycle = audit["lifecycle"]
    if audit["ready_snapshots"]:
        return bool(
            audit["ready_snapshots"] == 1
            and audit["questions"] == 1
            and all(lifecycle[key] for key in (
                "activation", "answer_confirmed", "objective_replaced",
                "route_invalidated",
            ))
        )
    return audit["questions"] == 0 and not lifecycle["activation"]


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
        "conditional_ask_authorization": ask_lifecycle_valid(audit),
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
        "terminal": terminal,
    }


def _source_map(artifacts: Path) -> dict[str, str]:
    sources = dict(REUSED_RUNS)
    for path in (artifacts / "runs").glob("exp205-*"):
        sources[path.name] = path.name
    return sources


def build_summary(artifacts: Path) -> dict:
    verify_reused_sources()
    protocol = load_protocol()
    source_map = _source_map(artifacts)
    with TemporaryDirectory() as directory:
        view = Path(directory)
        (view / "runs").mkdir()
        (view / "experiments/EXP-205").mkdir(parents=True)
        for alias, source in source_map.items():
            source_path = artifacts / "runs" / source
            if source_path.exists():
                (view / "runs" / alias).symlink_to(
                    source_path.resolve(), target_is_directory=True
                )
        protocol_path = view / "experiments/EXP-205/protocol.json"
        protocol_path.write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8")
        aggregate_exp087.PROTOCOL_PATH = protocol_path
        previous = os.environ.get("ARTIFACTS_DIR")
        os.environ["ARTIFACTS_DIR"] = str(view)
        try:
            aggregate_exp087.main()
        finally:
            if previous is None:
                os.environ.pop("ARTIFACTS_DIR", None)
            else:
                os.environ["ARTIFACTS_DIR"] = previous
        summary = json.loads(
            (view / "experiments/EXP-205/summary.json").read_text(encoding="utf-8")
        )

    audits = {
        record["run_id"]: mechanism_integrity(
            artifacts / "runs" / source_map[record["run_id"]], protocol
        )
        for record in summary["records"]
        if record["condition"] == "mechanism"
    }
    invalid = [run_id for run_id, audit in audits.items() if not audit["valid"]]
    complete = summary["status"] == "complete"
    summary["run_source_map"] = source_map
    summary["inherited_runs"] = sorted(REUSED_RUNS.values())
    summary["mechanism_integrity_audits"] = audits
    summary["integrity"]["gpu_telemetry"] = str(
        artifacts / "experiments/EXP-205/gpu_telemetry.csv"
    )
    summary["integrity"]["mechanism_integrity_invalid_runs"] = invalid
    summary["integrity"]["mechanism_integrity_complete"] = (
        complete and len(audits) == 30 and not invalid
    )
    if invalid:
        summary["verdict"] = "invalid_system_integrity"
    elif complete and summary["verdict"] == "positive_signal":
        summary["verdict"] = "positive_signal_with_valid_integrity"
    return summary


def main() -> None:
    artifacts = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    summary = build_summary(artifacts)
    output = artifacts / "experiments/EXP-205/summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": summary["status"],
        "verdict": summary["verdict"],
        "canonical_runs": summary["canonical_runs"],
        "complete_paired_units": summary["complete_paired_units"],
        "integrity": summary["integrity"],
    }, indent=2))
    if summary["integrity"]["mechanism_integrity_invalid_runs"]:
        raise RuntimeError("EXP205_MECHANISM_INTEGRITY_FAILED")


if __name__ == "__main__":
    main()
