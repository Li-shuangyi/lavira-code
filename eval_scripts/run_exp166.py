#!/usr/bin/env python3
"""Materialize and execute the RGB-audited EXP-166 successor."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

from eval_scripts.exp009_common import ROOT
from eval_scripts import run_exp087


OVERLAY_PATH = ROOT / "experiment_protocols/exp166_rgb_audited_full_system_30x3.json"
BASE_PATH = ROOT / "experiment_protocols/exp163_completed_landmark_visual_stop_guard_full_system_30x3.json"


def load_protocol() -> dict:
    protocol = copy.deepcopy(json.loads(BASE_PATH.read_text()))
    overlay = json.loads(OVERLAY_PATH.read_text())
    for key, value in overlay["overrides"].items():
        protocol[key] = value
    protocol["source_protocols"] = [*protocol["source_protocols"], "EXP-164", "EXP-165"]
    protocol["cohort_selection"]["episode_ids"][2] = "1301"
    protocol["cohort_selection"]["selection_rule"] = overlay["cohort_selection_rule"]
    protocol["population_injection_blueprints"][2] = {
        "episode_id": "1301",
        "original_landmark": "doors on the far side",
        "injected_landmark": "piano",
    }
    protocol["absence_verification"]["route_terminal_rgb"] = overlay["route_terminal_rgb"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-166"
    return protocol


def materialize_injections(protocol: dict) -> None:
    source_path = ROOT / "artifacts/experiments/EXP-088/injection_config.json"
    payload = json.loads(source_path.read_text())
    with gzip.open(ROOT / "data/datasets/R2R_VLNCE_v1-3_preprocessed/val_unseen/val_unseen.json.gz", "rt") as source:
        instructions = {str(item["episode_id"]): item["instruction"]["instruction_text"] for item in json.load(source)["episodes"]}
    replacement = protocol["population_injection_blueprints"][2]
    original = instructions[replacement["episode_id"]]
    phrase = replacement["original_landmark"]
    if original.count(phrase) != 1:
        raise RuntimeError("EXP166_LANDMARK_NOT_UNIQUE")
    payload["injections"][2] = {
        "injection_id": "exp166-ep1301-doors-on-the-far-side-to-piano",
        "episode_id": "1301",
        "mismatch_type": "incorrect_landmark",
        "original_instruction": original,
        "modified_instruction": original.replace(phrase, "piano", 1),
        "original_landmark": phrase,
        "injected_landmark": "piano",
        "enabled": True,
    }
    payload["selection_seed"] = protocol["cohort_selection"]["selection_seed"]
    payload["absence_verification"] = protocol["absence_verification"]
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    if hashlib.sha256(encoded).hexdigest() != protocol["injection_config"]["sha256"]:
        raise RuntimeError("EXP166_INJECTION_CONFIG_MISMATCH")
    path = ROOT / protocol["injection_config"]["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != encoded:
        raise RuntimeError("EXP166_INJECTION_CONFIG_CHANGED_AFTER_START")
    path.write_bytes(encoded)


def main() -> None:
    protocol = load_protocol()
    materialize_injections(protocol)
    run_exp087.load_protocol = lambda: protocol
    run_exp087.main()


if __name__ == "__main__":
    main()
