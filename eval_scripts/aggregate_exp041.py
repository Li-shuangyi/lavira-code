"""Aggregate EXP-041 without mixing EXP-040 protocol or Run identities."""

from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp041_budget_valid_pilot_successor.json",
        "EXP-041",
        "exp041",
    )
