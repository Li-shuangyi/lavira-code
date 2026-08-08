#!/usr/bin/env python3
"""Run repaired EXP-038 mechanism Runs against frozen EXP-037 controls."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

from eval_scripts.exp009_common import ROOT, sha256
from eval_scripts.run_exp037 import completed_run_id, run_once, validate_resume_state


PROTOCOL_PATH = ROOT / "experiment_protocols/exp038_repaired_mechanism_rerun.json"
EXP037 = ROOT / "artifacts/experiments/EXP-037"


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def plan(protocol: dict) -> list[dict]:
    units = [
        {
            "replicate": replicate,
            "episode_id": str(episode_id),
            "run_id": f"exp038-r{replicate}-ep{episode_id}-mechanism",
        }
        for replicate in range(1, protocol["design"]["replicates"] + 1)
        for episode_id in protocol["cohort_selection"]["episode_ids"]
    ]
    pilots = set(protocol["design"]["pilot_units"])
    units.sort(
        key=lambda item: (
            f"r{item['replicate']}-ep{item['episode_id']}" not in pilots,
            item["replicate"],
            int(item["episode_id"]),
        )
    )
    for trial_index, item in enumerate(units, start=1):
        item["trial_index"] = trial_index
        item["condition"] = "mechanism"
    return units


def validate_frozen_sources(protocol: dict) -> None:
    summary = json.loads((EXP037 / "summary.json").read_text(encoding="utf-8"))
    if summary.get("completed_runs") != 90:
        raise RuntimeError("EXP-037 is not complete at 90 Runs")
    records = summary.get("records", [])
    frozen = {
        (record["replicate"], str(record["episode_id"]), record["condition"])
        for record in records
        if record["condition"] in {"normal", "injected"}
    }
    expected = {
        (replicate, str(episode_id), condition)
        for replicate in range(1, protocol["design"]["replicates"] + 1)
        for episode_id in protocol["cohort_selection"]["episode_ids"]
        for condition in ("normal", "injected")
    }
    if not expected.issubset(frozen):
        raise RuntimeError("frozen EXP-037 normal/injected controls are incomplete")

    manifest = [
        json.loads(line)
        for line in (EXP037 / "prefix_manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(manifest) != 30:
        raise RuntimeError("EXP-037 prefix manifest must contain exactly 30 entries")
    for entry in manifest:
        prefix = ROOT / entry["path"]
        if not prefix.is_file() or sha256(prefix) != entry["sha256"]:
            raise RuntimeError(f"frozen prefix hash mismatch: {prefix}")


def lifecycle(run_id: str) -> dict:
    trace = ROOT / "artifacts/runs" / run_id / "traces/episode_trace.jsonl"
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    return {
        "opportunity": any(e.get("event") == "landmark_mismatch_opportunity" for e in events),
        "activated": any(e.get("event") == "landmark_mismatch_recovery_activated" for e in events),
        "question": any(e.get("event") == "dialogue_help_requested" for e in events),
        "replacement": any(
            e.get("event") == "dialogue_execution_validated"
            and e.get("boundary") == "replacement_observation"
            for e in events
        ),
        "authority_violations": sum(e.get("event") == "authority_contract_violation" for e in events),
    }


def pilot_gate_passed(items: list[dict], artifacts: Path) -> bool:
    completed = []
    for item in items[:3]:
        run_id = completed_run_id(artifacts, item["run_id"])
        if run_id is not None:
            completed.append(lifecycle(run_id))
    if any(item["authority_violations"] for item in completed):
        raise RuntimeError("EXP-038 pilot authority violation")
    return any(
        item["opportunity"] and item["activated"]
        and item["question"] and item["replacement"]
        for item in completed
    )


def main() -> None:
    protocol = load_protocol()
    artifacts = ROOT / "artifacts"
    validate_frozen_sources(protocol)
    items = plan(protocol)
    validate_resume_state(items, artifacts)
    for index, item in enumerate(items):
        if index >= 3 and not pilot_gate_passed(items, artifacts):
            raise RuntimeError("EXP-038 population gate failed after three pilots")
        prefix = EXP037 / "prefixes" / f"r{item['replicate']}-ep{item['episode_id']}.jsonl"
        actual_id = run_once(
            protocol=protocol,
            episode_id=item["episode_id"],
            condition="mechanism",
            run_id=item["run_id"],
            trial_index=item["trial_index"],
            artifacts=artifacts,
            prefix_path=prefix.resolve(),
        )
        subprocess.run(
            [str(ROOT / ".venv/bin/python"), "-m", "eval_scripts.aggregate_exp038"],
            cwd=ROOT,
            check=True,
        )
        if index < 3:
            print(f"[EXP-038] pilot {index + 1}/3 {actual_id}: {lifecycle(actual_id)}", flush=True)


if __name__ == "__main__":
    main()
