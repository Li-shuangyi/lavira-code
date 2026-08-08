#!/usr/bin/env python3
"""Run the EXP-083 current-architecture Level-1 successor."""

from eval_scripts.exp009_common import ROOT
from eval_scripts import run_exp072


PROTOCOL_PATH = ROOT / "experiment_protocols/exp083_current_architecture_level1.json"


def load_protocol() -> dict:
    original = run_exp072.PROTOCOL_PATH
    run_exp072.PROTOCOL_PATH = PROTOCOL_PATH
    try:
        return run_exp072.load_protocol()
    finally:
        run_exp072.PROTOCOL_PATH = original


def main() -> None:
    run_exp072.PROTOCOL_PATH = PROTOCOL_PATH
    run_exp072.main()


if __name__ == "__main__":
    main()
