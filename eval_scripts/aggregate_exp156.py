#!/usr/bin/env python3
"""Aggregate EXP-156 full-system normal/injected/mechanism effectiveness."""

from eval_scripts.exp009_common import ROOT
from eval_scripts import aggregate_exp087


def main() -> None:
    aggregate_exp087.PROTOCOL_PATH = (
        ROOT / "experiment_protocols/exp156_full_system_effectiveness_30x3.json"
    )
    aggregate_exp087.main()


if __name__ == "__main__":
    main()
