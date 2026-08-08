"""Aggregate EXP-045 without including its pilot or EXP-044 evidence."""

from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp045_typed_context_early_ask.json",
        "EXP-045",
        "exp045",
    )
