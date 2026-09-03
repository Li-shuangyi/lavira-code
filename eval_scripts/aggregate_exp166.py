#!/usr/bin/env python3
"""Aggregate the materialized EXP-166 protocol."""

from eval_scripts.exp009_common import ROOT
from eval_scripts import aggregate_exp087
from eval_scripts.run_exp166 import load_protocol


def main() -> None:
    protocol_path = ROOT / "artifacts/experiments/EXP-166/materialized_protocol.json"
    if not protocol_path.exists():
        protocol_path.parent.mkdir(parents=True, exist_ok=True)
        import json
        protocol_path.write_text(json.dumps(load_protocol(), indent=2) + "\n")
    aggregate_exp087.PROTOCOL_PATH = protocol_path
    aggregate_exp087.main()


if __name__ == "__main__":
    main()
