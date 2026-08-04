#!/usr/bin/env python3
"""Run EXP-042 through the validated staged successor runner."""

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main


if __name__ == "__main__":
    main(ROOT / "experiment_protocols/exp042_cohort_compatible_successor.json")
