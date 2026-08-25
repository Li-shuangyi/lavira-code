"""L2 projection of a terminal directive into main-loop control state."""

from __future__ import annotations

from dataclasses import dataclass

from vlnce_baselines.evidence.contracts import ExecutionDisposition
from .terminal_stop_enforcement_workflow import TerminalStopDirective


@dataclass(frozen=True)
class TerminalStopRuntimeControl:
    accept_candidate_stop: bool
    regenerate_candidate: bool
    queue_environment_stop: bool
    terminal_reason: str | None


class TerminalStopRuntimeProjection:
    """Map authority output without inventing navigation actions."""

    @staticmethod
    def project(
        directive: TerminalStopDirective,
    ) -> TerminalStopRuntimeControl:
        disposition = directive.execution.disposition
        if disposition == ExecutionDisposition.EXECUTED:
            return TerminalStopRuntimeControl(
                accept_candidate_stop=True,
                regenerate_candidate=False,
                queue_environment_stop=False,
                terminal_reason=None,
            )
        if disposition == ExecutionDisposition.DEFERRED:
            if not directive.regenerate_candidate:
                raise ValueError(
                    "deferred STOP must regenerate a candidate"
                )
            return TerminalStopRuntimeControl(
                accept_candidate_stop=False,
                regenerate_candidate=True,
                queue_environment_stop=False,
                terminal_reason=None,
            )
        if disposition == ExecutionDisposition.REJECTED:
            if directive.terminal_reason not in {
                "terminal_evidence_budget_exhausted",
                "terminal_verification_contradicted",
                "terminal_verification_safe_failure",
            }:
                raise ValueError(
                    "rejected STOP requires exhausted-budget reason"
                )
            return TerminalStopRuntimeControl(
                accept_candidate_stop=False,
                regenerate_candidate=False,
                queue_environment_stop=True,
                terminal_reason=directive.terminal_reason,
            )
        raise ValueError(
            f"unsupported terminal disposition: {disposition.value}"
        )
