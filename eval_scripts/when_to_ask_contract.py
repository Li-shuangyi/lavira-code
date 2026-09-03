"""Compile and validate isolated When-to-Ask trigger conditions."""

from __future__ import annotations

from typing import Mapping

from eval_scripts.exp009_common import condition_overrides
from eval_scripts.treatment_contract import override_map


TRIGGER_KEYS = frozenset({
    "LANDMARK_NOT_OBSERVED.ENABLED",
    "LANDMARK_NOT_OBSERVED.THRESHOLD",
    "LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES",
    "LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS",
    "LANDMARK_MISMATCH_RECOVERY.ENABLED",
})


def compile_trigger_overrides(protocol: dict, condition: str) -> list[str]:
    contracts = protocol["trigger_contracts"]
    if condition not in contracts:
        raise ValueError(f"unknown When-to-Ask condition: {condition}")
    resolved = override_map(condition_overrides(protocol, "mechanism"))
    resolved.update({
        key: str(value)
        for key, value in contracts[condition]["required_config"].items()
    })
    return [value for pair in resolved.items() for value in pair]


def validate_trigger_isolation(protocol: dict) -> None:
    contracts: Mapping[str, dict] = protocol["trigger_contracts"]
    conditions = frozenset(contracts)
    legacy = {"no_ask", "first_negative", "evidence_quorum"}
    belief = {"no_ask", "first_negative", "belief_gate"}
    if conditions not in {frozenset(legacy), frozenset(belief)}:
        raise ValueError("WHEN_TO_ASK_CONDITIONS_MISMATCH")
    compiled = {
        condition: override_map(compile_trigger_overrides(protocol, condition))
        for condition in contracts
    }
    reference_name = "belief_gate" if "belief_gate" in compiled else "evidence_quorum"
    reference = compiled[reference_name]
    for condition, values in compiled.items():
        drift = {
            key: (reference.get(key), values.get(key))
            for key in reference.keys() | values.keys()
            if key not in TRIGGER_KEYS and reference.get(key) != values.get(key)
        }
        if drift:
            raise ValueError(f"WHEN_TO_ASK_DOWNSTREAM_DRIFT:{condition}:{drift}")
    if "belief_gate" in compiled:
        expected = {
            "no_ask": ("True", "3", "2", "2", "False"),
            "first_negative": ("True", "1", "1", "1", "True"),
            "belief_gate": ("True", "3", "2", "2", "True"),
        }
    else:
        expected = {
            "no_ask": ("False", "3", "2", "2", "True"),
            "first_negative": ("True", "1", "1", "1", "True"),
            "evidence_quorum": ("True", "3", "2", "2", "True"),
        }
    for condition, values in compiled.items():
        actual = tuple(values.get(key) for key in (
            "LANDMARK_NOT_OBSERVED.ENABLED",
            "LANDMARK_NOT_OBSERVED.THRESHOLD",
            "LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES",
            "LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS",
            "LANDMARK_MISMATCH_RECOVERY.ENABLED",
        ))
        if actual != expected[condition]:
            raise ValueError(
                f"WHEN_TO_ASK_TRIGGER_MISMATCH:{condition}:{actual}"
            )
