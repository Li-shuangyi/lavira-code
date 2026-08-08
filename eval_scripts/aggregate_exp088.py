#!/usr/bin/env python3
"""Aggregate the EXP-088 population stage with the shared EXP-087 logic."""

from eval_scripts.exp009_common import ROOT
from eval_scripts import aggregate_exp087


def main() -> None:
    aggregate_exp087.PROTOCOL_PATH = (
        ROOT / "experiment_protocols/exp088_staged_unseen_30x3.json"
    )
    aggregate_exp087.main()


if __name__ == "__main__":
    main()
