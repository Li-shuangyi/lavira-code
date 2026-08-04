#!/usr/bin/env python3
"""Verify intrinsics repair 3 using the precommitted paired boundary gates."""

import json
from pathlib import Path

import verify_r4_controlled_stop_boundary_repair_2 as repair_2


ROOT = Path(__file__).resolve().parent.parent
repair_2.PROTOCOL = (
    ROOT / "experiment_protocols/reconstruction_r4_controlled_stop_boundary_repair_3.json"
)
repair_2.EXPERIMENT_DIR = (
    ROOT
    / "artifacts/experiments"
    / "RECONSTRUCTION-R4-CONTROLLED-STOP-BOUNDARY-REPAIR-3"
)


if __name__ == "__main__":
    print(json.dumps(repair_2.verify(), indent=2, sort_keys=True))
