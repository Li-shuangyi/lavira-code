"""Aggregate the EXP-044 Early-Ask ablation."""

from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp044_early_ask_ablation.json",
        "EXP-044",
        "exp044",
    )
