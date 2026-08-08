"""Fail-closed EXP-040 primary aggregate; integration pilot is excluded."""

from __future__ import annotations

import json

from eval_scripts.aggregate_exp039 import load_record, summarize
from eval_scripts.evaluation_contract import materialize_evaluation_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import load_protocol
from eval_scripts.treatment_contract import population_gate


RUNS = ROOT / "artifacts/runs"
SOURCE = ROOT / "artifacts/experiments/EXP-037/summary.json"


def main(
    protocol_path=None, output_id: str = "EXP-040", run_prefix: str = "exp040"
) -> None:
    protocol = load_protocol(protocol_path) if protocol_path else load_protocol()
    output = ROOT / f"artifacts/experiments/{output_id}"
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    injected = {
        (item["replicate"], str(item["episode_id"])): item
        for item in source["records"] if item["condition"] == "injected"
    }
    records = [
        record for path in sorted(RUNS.glob(f"{run_prefix}-r*-mechanism*"))
        if (record := load_record(protocol, path, run_prefix)) is not None
    ]
    gate = population_gate(protocol, RUNS)
    summary = summarize(protocol, records, injected, gate)
    summary["experiment_type"] = protocol["experiment_type"]
    if protocol.get("evaluation_contract"):
        materialize_evaluation_summary(
            protocol, summary, ROOT / "artifacts/experiments",
            require_complete=summary["operationally_complete"],
        )
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output / "REPORT.md").write_text(
        f"# {output_id} report\n\nStatus: {summary['status']}\n\n"
        f"Treatment valid: {summary['treatment_valid']}\n\n"
        f"{summary['claim_boundary']}\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
