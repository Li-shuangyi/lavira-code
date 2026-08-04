#!/usr/bin/env python3
"""Fail-closed static verification for the frozen EXP-009 protocol."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys

from exp009_common import ROOT, condition_overrides, load_protocol, run_plan, sha256

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vlnce_baselines.injection.instruction_injection import (
    apply_instruction_injection,
    load_instruction_injections,
)


def used_semantic_categories(path: Path) -> set[str]:
    categories = {}
    used = set()
    with path.open(errors="ignore") as source:
        for line in source:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "C":
                categories[int(parts[1])] = parts[3].replace("#", " ").lower()
            elif parts[0] == "O":
                used.add(int(parts[3]))
    return {categories[index] for index in used if index in categories}


def verify() -> dict:
    protocol = load_protocol()
    dataset_path = ROOT / protocol["dataset"]["path"]
    injection_path = ROOT / protocol["injection_config"]["path"]
    assert sha256(dataset_path) == protocol["dataset"]["sha256"]
    assert sha256(injection_path) == protocol["injection_config"]["sha256"]

    with gzip.open(dataset_path, "rt", encoding="utf-8") as source:
        episodes = {
            str(item["episode_id"]): item
            for item in json.load(source)["episodes"]
        }
    injections = load_instruction_injections(str(injection_path))
    by_episode = {item.episode_id: item for item in injections}
    cohort = protocol["cohort_selection"]["episode_ids"]
    assert len(cohort) == len(set(cohort)) == 10
    assert set(cohort) == set(by_episode)

    scenes = {}
    absence_checks = {}
    for episode_id in cohort:
        episode = episodes[episode_id]
        scene = Path(episode["scene_id"]).stem
        scenes[episode_id] = scene
        injection = by_episode[episode_id]
        original = episode["instruction"]["instruction_text"]
        assert original == injection.original_instruction
        assert original.count(injection.original_landmark) == 1
        assert (
            original.replace(
                injection.original_landmark,
                injection.injected_landmark,
                1,
            )
            == injection.modified_instruction
        )
        result = apply_instruction_injection(
            original, episode_id, injections
        )
        assert result.applied

        house = (
            ROOT / "data" / "scene_datasets" / "mp3d" / scene
            / f"{scene}.house"
        )
        assert sha256(house) == protocol["scene_semantic_sources"][scene]
        categories = used_semantic_categories(house)
        terms = protocol["semantic_absence_terms"][episode_id]
        present = sorted(set(terms) & categories)
        assert not present, (
            f"episode {episode_id} injected semantic category exists: "
            f"{present}"
        )
        absence_checks[episode_id] = terms

    assert len(set(scenes.values())) == 10
    plan = run_plan(protocol)
    assert len(plan) == 30
    assert len({item["run_id"] for item in plan}) == 30
    assert {
        (item["episode_id"], item["condition"]) for item in plan
    } == {
        (episode_id, condition)
        for episode_id in cohort
        for condition in protocol["conditions"]
    }
    for condition in protocol["conditions"]:
        condition_overrides(protocol, condition)
    return {
        "protocol_id": protocol["protocol_id"],
        "episodes": cohort,
        "distinct_scenes": len(set(scenes.values())),
        "planned_runs": len(plan),
        "injection_sha256": sha256(injection_path),
        "semantic_absence_checks": absence_checks,
        "status": "verified",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
