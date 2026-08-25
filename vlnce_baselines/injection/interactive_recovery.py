"""Autonomy-first interaction policy for represented navigation uncertainty."""

from dataclasses import asdict, dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class AutonomousRecoveryAssessment:
    hypothesis: str
    completed_actions: tuple[str, ...]
    skipped_actions: Dict[str, str]
    unresolved_evidence_gap: str

    def trace_metadata(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QueryGate:
    necessary: bool
    answerable: bool
    grounded: bool
    useful_for_execution: bool
    information_source: str
    distinguishes_hypotheses: tuple[str, ...]

    @property
    def approved(self) -> bool:
        return all(
            (
                self.necessary,
                self.answerable,
                self.grounded,
                self.useful_for_execution,
            )
        )

    def trace_metadata(self) -> Dict[str, Any]:
        result = asdict(self)
        result["approved"] = self.approved
        return result


class LandmarkInteractionPolicy:
    """Decide whether an instruction-landmark mismatch merits asking a user."""

    def assess(
        self,
        landmark: str,
        negative_evidence_count: int,
        source_count: int,
        location_count: int,
        *,
        conflicting: bool = False,
    ) -> tuple[AutonomousRecoveryAssessment, QueryGate]:
        assessment = AutonomousRecoveryAssessment(
            hypothesis="instruction_mismatch",
            completed_actions=(),
            skipped_actions={
                "re_observe": "Early-Ask ablation requests clarification immediately.",
                "local_explore": "Early-Ask ablation requests clarification immediately.",
                "backtrack": (
                    "Cannot identify a corrected landmark from geometry alone."
                ),
                "replan": (
                    "A new route cannot resolve which instruction fact is "
                    "wrong without semantic clarification."
                ),
            },
            unresolved_evidence_gap=(
                (
                    f"Independent evidence both supports and contradicts "
                    f"the expected landmark '{landmark}'."
                )
                if conflicting
                else (
                    f"The expected landmark '{landmark}' remains absent after "
                    f"{negative_evidence_count} observations from "
                    f"{source_count} sources and {location_count} locations."
                )
            ),
        )
        gate = QueryGate(
            necessary=negative_evidence_count >= 1,
            answerable=True,
            grounded=source_count >= 1 and location_count >= 1,
            useful_for_execution=True,
            information_source="user",
            distinguishes_hypotheses=(
                "the landmark description is incorrect",
                "the user intended a different landmark or location",
            ),
        )
        return assessment, gate
