#!/usr/bin/env python3
"""Continue EXP-207 after its fail-closed local-NBV integrity finding."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from eval_scripts import run_exp087
from eval_scripts.aggregate_exp207 import build_summary as build_exp207_summary
from eval_scripts.exp009_common import ROOT
from eval_scripts.run_exp037 import has_episode_end
from eval_scripts.run_exp207 import load_protocol as load_exp207_protocol
from eval_scripts.treatment_contract import evaluate_run


OVERLAY_PATH = ROOT / "experiment_protocols/exp208_nbv_dispatch_recovery.json"
EXCLUDED_RUN = "exp207-u26-ep447-mechanism"


def load_protocol() -> dict:
    protocol = copy.deepcopy(load_exp207_protocol())
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    protocol.update(overlay["overrides"])
    protocol["code_snapshot"]["files"].extend([
        "eval_scripts/aggregate_exp208.py",
        "eval_scripts/run_exp208.py",
    ])
    protocol["code_snapshot"]["sha256"] = overlay["coordinator_snapshot_sha256"]
    for condition in protocol["evaluation_contract"]["conditions"].values():
        condition["source_protocol"] = "EXP-208"
    return protocol


def verify_frozen_sources(artifacts: Path = ROOT / "artifacts") -> dict[str, str]:
    overlay = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    summary = build_exp207_summary(artifacts)
    if summary["canonical_runs"] != 78 or summary["complete_paired_units"] != 26:
        raise RuntimeError("EXP208_SOURCE_COHORT_SIZE_MISMATCH")
    if summary["integrity"]["mechanism_integrity_invalid_runs"] != [EXCLUDED_RUN]:
        raise RuntimeError("EXP208_SOURCE_INTEGRITY_MISMATCH")
    rows = []
    sources = {}
    for record in summary["records"]:
        old_alias = record["run_id"]
        if old_alias == EXCLUDED_RUN:
            continue
        alias = old_alias.replace("exp207-", "exp208-", 1)
        source = summary["run_source_map"][old_alias]
        source_root = artifacts / "runs" / source
        trace = source_root / "traces/episode_trace.jsonl"
        if not has_episode_end(source_root):
            raise RuntimeError(f"EXP208_INHERITED_RUN_INCOMPLETE:{source}")
        rows.append({
            "alias": alias,
            "source": source,
            "trace_sha256": hashlib.sha256(trace.read_bytes()).hexdigest(),
        })
        sources[alias] = source
    digest = hashlib.sha256(json.dumps(
        sorted(rows, key=lambda item: item["alias"]),
        separators=(",", ":"),
        sort_keys=True,
    ).encode()).hexdigest()
    if digest != overlay["immutable_completed_sources_sha256"]:
        raise RuntimeError("EXP208_IMMUTABLE_SOURCE_MISMATCH")
    if "exp208-u26-ep447-mechanism" in sources:
        raise RuntimeError("EXP208_INVALID_SOURCE_ADMITTED")
    return sources


def main() -> None:
    protocol = load_protocol()
    inherited = verify_frozen_sources()
    original_run_condition = run_exp087.run_condition

    def run_with_completed_sources(*args, **kwargs):
        unit, condition, artifacts = args[1], args[2], args[3]
        alias = f"exp208-u{unit['unit_index']:02d}-ep{unit['episode_id']}-{condition}"
        source = inherited.get(alias)
        if source:
            source_root = artifacts / "runs" / source
            run_exp087.validate_state_isolation(source_root, condition)
            if condition == "mechanism":
                treatment = evaluate_run(protocol, source_root)
                if not treatment["contract_valid"]:
                    raise RuntimeError(f"EXP208_INHERITED_TREATMENT_INVALID:{source}")
            return source
        kwargs["allow_retry"] = False
        return original_run_condition(*args, **kwargs)

    run_exp087.load_protocol = lambda: protocol
    run_exp087.run_condition = run_with_completed_sources
    run_exp087.main()


if __name__ == "__main__":
    main()
