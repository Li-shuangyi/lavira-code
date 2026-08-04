"""Aggregate EXP-042 without mixing predecessor Run identities."""

from eval_scripts.aggregate_exp040 import main
from eval_scripts.exp009_common import ROOT


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp042_cohort_compatible_successor.json",
        "EXP-042",
        "exp042",
    )
