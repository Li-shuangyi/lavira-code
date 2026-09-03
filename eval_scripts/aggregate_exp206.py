#!/usr/bin/env python3
"""Aggregate immutable EXP-204/205 Runs with fresh EXP-206 continuation Runs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from eval_scripts import aggregate_exp087
from eval_scripts.aggregate_exp205 import mechanism_integrity
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp206 import load_protocol, verify_frozen_sources


def build_summary(artifacts: Path) -> dict:
    protocol = load_protocol()
    source_map = verify_frozen_sources()
    for path in (artifacts / "runs").glob("exp206-*"):
        source_map[path.name] = path.name
    with TemporaryDirectory() as directory:
        view = Path(directory)
        (view / "runs").mkdir()
        (view / "experiments/EXP-206").mkdir(parents=True)
        for alias, source in source_map.items():
            source_path = artifacts / "runs" / source
            if source_path.exists():
                (view / "runs" / alias).symlink_to(
                    source_path.resolve(), target_is_directory=True
                )
        protocol_path = view / "experiments/EXP-206/protocol.json"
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
            (view / "experiments/EXP-206/summary.json").read_text(encoding="utf-8")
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
    summary["inherited_runs"] = sorted(set(verify_frozen_sources().values()))
    summary["mechanism_integrity_audits"] = audits
    summary["integrity"]["gpu_telemetry"] = str(
        artifacts / "experiments/EXP-206/gpu_telemetry.csv"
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
    output = artifacts / "experiments/EXP-206/summary.json"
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
        raise RuntimeError("EXP206_MECHANISM_INTEGRITY_FAILED")


if __name__ == "__main__":
    main()
