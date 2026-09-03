#!/usr/bin/env python3
"""Aggregate EXP-158 terminal/visual-composed full-system effectiveness."""

from eval_scripts.exp009_common import ROOT
from eval_scripts import aggregate_exp087


def main() -> None:
    aggregate_exp087.PROTOCOL_PATH = (
        ROOT / "experiment_protocols/exp158_terminal_visual_composed_30x3.json"
    )
    aggregate_exp087.main()


if __name__ == "__main__":
    main()
