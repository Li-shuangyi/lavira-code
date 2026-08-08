"""Shared frozen-plan helpers for EXP-009."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = (
    ROOT / "experiment_protocols" / "exp009_incorrect_landmark_10ep.json"
)
ORDERS = (
    ("normal", "injected", "mechanism"),
    ("injected", "mechanism", "normal"),
    ("mechanism", "normal", "injected"),
)


def load_protocol() -> dict:
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_plan(protocol: dict) -> list[dict]:
    plan = []
    trial_index = 1
    for cohort_index, episode_id in enumerate(
        protocol["cohort_selection"]["episode_ids"]
    ):
        for condition in ORDERS[cohort_index % len(ORDERS)]:
            plan.append(
                {
                    "trial_index": trial_index,
                    "episode_id": str(episode_id),
                    "condition": condition,
                    "run_id": (
                        f"exp009-{trial_index:02d}-ep{episode_id}-"
                        f"{condition}"
                    ),
                }
            )
            trial_index += 1
    return plan


def condition_overrides(protocol: dict, condition: str) -> list[str]:
    injection_path = protocol["injection_config"]["path"]
    common = [
        "TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS",
        str(protocol["design"]["maximum_episode_steps"]),
        "SAVE_RGB",
        "False",
        "LIVE_VIEW",
        "False",
        "DECISION_REPLAY.ENABLED",
        "False",
    ]
    common += [
        str(value)
        for pair in protocol.get("runtime_overrides", {}).items()
        for value in pair
    ]
    if condition == "normal":
        return common + [
            "INJECTION.ENABLED", "False",
            "LANDMARK_NOT_OBSERVED.ENABLED", "False",
            "LANDMARK_MISMATCH_RECOVERY.ENABLED", "False",
            "DIALOGUE_RECOVERY.ENABLED", "False",
            "EVIDENCE_GATE.MODE", "observe_only",
        ]
    if condition == "injected":
        return common + [
            "INJECTION.ENABLED", "True",
            "INJECTION.CONFIG_PATH", injection_path,
            "LANDMARK_NOT_OBSERVED.ENABLED", "False",
            "LANDMARK_MISMATCH_RECOVERY.ENABLED", "False",
            "DIALOGUE_RECOVERY.ENABLED", "False",
            "EVIDENCE_GATE.MODE", "observe_only",
        ]
    if condition == "mechanism":
        return common + [
            "INJECTION.ENABLED", "True",
            "INJECTION.CONFIG_PATH", injection_path,
            "LANDMARK_NOT_OBSERVED.ENABLED", "True",
            "LANDMARK_MISMATCH_RECOVERY.ENABLED", "True",
            "DIALOGUE_RECOVERY.ENABLED", "True",
            "DIALOGUE_RECOVERY.PROVIDER", "scripted",
            "DIALOGUE_RECOVERY.MAX_QUESTIONS",
            str(protocol["design"]["question_budget"]),
            "EVIDENCE_GATE.MODE", "terminal_enforced",
        ]
    raise ValueError(f"unknown condition: {condition}")
