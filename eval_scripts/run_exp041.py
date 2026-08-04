#!/usr/bin/env python3
"""Run the budget-valid EXP-041 successor through the EXP-040 staged runner."""

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main


if __name__ == "__main__":
    main(ROOT / "experiment_protocols/exp041_budget_valid_pilot_successor.json")
