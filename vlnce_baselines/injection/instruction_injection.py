"""Load and apply controlled instruction mismatches."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


SUPPORTED_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class InstructionInjection:
    injection_id: str
    episode_id: str
    mismatch_type: str
    original_instruction: str
    modified_instruction: str
    original_landmark: Optional[str] = None
    injected_landmark: Optional[str] = None
    enabled: bool = True

    @classmethod
    def from_dict(cls, value: Dict[str, Any]) -> "InstructionInjection":
        required = (
            "injection_id",
            "episode_id",
            "mismatch_type",
            "original_instruction",
            "modified_instruction",
        )
        missing = [key for key in required if key not in value]
        if missing:
            raise ValueError(
                f"Instruction injection is missing required fields: {missing}"
            )
        injection = cls(
            injection_id=str(value["injection_id"]),
            episode_id=str(value["episode_id"]),
            mismatch_type=str(value["mismatch_type"]),
            original_instruction=str(value["original_instruction"]),
            modified_instruction=str(value["modified_instruction"]),
            original_landmark=value.get("original_landmark"),
            injected_landmark=value.get("injected_landmark"),
            enabled=bool(value.get("enabled", True)),
        )
        if injection.mismatch_type == "incorrect_landmark":
            if not injection.original_landmark or not injection.injected_landmark:
                raise ValueError(
                    "incorrect_landmark injection requires original_landmark "
                    "and injected_landmark"
                )
        return injection


@dataclass(frozen=True)
class InstructionInjectionResult:
    original_instruction: str
    effective_instruction: str
    applied: bool
    injection: Optional[InstructionInjection] = None

    def trace_metadata(self) -> Dict[str, Any]:
        return {
            "applied": self.applied,
            "original_instruction": self.original_instruction,
            "effective_instruction": self.effective_instruction,
            "injection": asdict(self.injection) if self.injection else None,
        }


def load_instruction_injections(config_path: str) -> List[InstructionInjection]:
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(f"Instruction injection config not found: {path}")

    with path.open("r", encoding="utf-8") as config_file:
        payload = json.load(config_file)

    schema_version = payload.get("schema_version")
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(
            "Unsupported instruction injection schema_version "
            f"{schema_version!r}; expected {SUPPORTED_SCHEMA_VERSION}"
        )

    raw_injections = payload.get("injections")
    if not isinstance(raw_injections, list):
        raise ValueError("Instruction injection config requires an 'injections' list")

    injections = [InstructionInjection.from_dict(item) for item in raw_injections]
    injection_ids = [item.injection_id for item in injections]
    if len(set(injection_ids)) != len(injection_ids):
        raise ValueError("Instruction injection IDs must be unique")
    return injections


def apply_instruction_injection(
    original_instruction: str,
    episode_id: str,
    injections: Iterable[InstructionInjection],
) -> InstructionInjectionResult:
    matches = [
        item
        for item in injections
        if item.enabled and item.episode_id == str(episode_id)
    ]
    if not matches:
        return InstructionInjectionResult(
            original_instruction=original_instruction,
            effective_instruction=original_instruction,
            applied=False,
        )
    if len(matches) > 1:
        raise ValueError(
            f"Multiple enabled instruction injections match episode {episode_id}"
        )

    injection = matches[0]
    if injection.original_instruction != original_instruction:
        raise ValueError(
            f"Injection {injection.injection_id!r} expected a different original "
            f"instruction for episode {episode_id}"
        )

    return InstructionInjectionResult(
        original_instruction=original_instruction,
        effective_instruction=injection.modified_instruction,
        applied=True,
        injection=injection,
    )
