#!/usr/bin/env python3
"""Fail closed before EXP-156 expands beyond its first three paired units."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval_scripts.exp009_common import ROOT


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    args = parser.parse_args()
    summary = json.loads(
        (args.artifacts_dir / "experiments/EXP-156/summary.json").read_text()
    )
    integrity = summary["integrity"]
    gates = {
        "nine_canonical_runs": summary["canonical_runs"] == 9,
        "three_complete_units": summary["complete_paired_units"] == 3,
        "zero_authority_violations": integrity["authority_violations"] == 0,
        "valid_mechanism_configuration": not integrity["treatment_invalid_runs"],
        "state_isolation_valid": not integrity["state_isolation_invalid_runs"],
    }
    output = args.artifacts_dir / "experiments/EXP-156/smoke_gate.json"
    output.write_text(json.dumps({"passed": all(gates.values()), "gates": gates}, indent=2) + "\n")
    if not all(gates.values()):
        raise RuntimeError("EXP156_SMOKE_GATE_FAILED:" + json.dumps(gates, sort_keys=True))
    print(json.dumps({"passed": True, "gates": gates}, indent=2))


if __name__ == "__main__":
    main()
