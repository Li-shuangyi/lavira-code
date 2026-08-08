#!/usr/bin/env python3
"""Run the EXP-045 typed-context Early-Ask successor."""

from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp040 import main
from eval_scripts.run_exp044 import validate_early_ask_pilot


if __name__ == "__main__":
    main(
        ROOT / "experiment_protocols/exp045_typed_context_early_ask.json",
        pilot_validator=validate_early_ask_pilot,
    )
