"""Human-help dialogue state for recovery from instruction mismatch."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Protocol


class HumanHelpProvider(Protocol):
    def answer(self, question: str) -> str:
        ...


class ScriptedHumanHelpProvider:
    """Deterministic oracle used by controlled injection experiments."""

    def __init__(self, replacement_landmark: str) -> None:
        replacement_landmark = str(replacement_landmark).strip()
        if not replacement_landmark:
            raise ValueError("replacement_landmark must not be empty")
        self.replacement_landmark = replacement_landmark

    def answer(self, question: str) -> str:
        del question
        return (
            f"Use '{self.replacement_landmark}' as the reliable landmark "
            "instead."
        )


@dataclass
class InstructionPatch:
    unreliable_landmark: str
    replacement_landmark: str
    source: str = "user"
    provenance: str = "dialogue_clarification"
    status: str = "provisional"


@dataclass
class DialogueTurn:
    question_index: int
    question: str
    answer: str
    trusted_fact: str
    instruction_patch: InstructionPatch
    replacement_observed: bool = False
    execution_target_applied: bool = False

    @property
    def fact_status(self) -> str:
        return self.instruction_patch.status

    @fact_status.setter
    def fact_status(self, status: str) -> None:
        self.instruction_patch.status = status

    def trace_metadata(self) -> Dict[str, Any]:
        result = asdict(self)
        result["fact_status"] = self.fact_status
        return result


@dataclass(frozen=True)
class ExecutionValidation:
    question_index: int
    fact_status: str
    success: bool
    next_action: str
    reason: str
    terminal_reason: Optional[str] = None

    def trace_metadata(self) -> Dict[str, Any]:
        return asdict(self)


class DialogueRecovery:
    """Ask for clarification and retain the answer as a trusted fact."""

    def __init__(
        self,
        unreliable_landmark: str,
        provider: HumanHelpProvider,
        max_questions: int = 3,
        trust_answer: bool = False,
    ) -> None:
        unreliable_landmark = str(unreliable_landmark).strip()
        if not unreliable_landmark:
            raise ValueError("unreliable_landmark must not be empty")
        if int(max_questions) < 1:
            raise ValueError("max_questions must be at least 1")
        self.unreliable_landmark = unreliable_landmark
        self.provider = provider
        self.max_questions = int(max_questions)
        self.trust_answer = bool(trust_answer)
        self.turns: list[DialogueTurn] = []
        self.execution_started_step: Optional[int] = None

    @property
    def resolved(self) -> bool:
        return any(
            turn.fact_status in {"provisional", "confirmed"}
            for turn in self.turns
        )

    @property
    def question_budget_remaining(self) -> int:
        return max(0, self.max_questions - len(self.turns))

    @property
    def failed_clarification_count(self) -> int:
        return sum(
            turn.fact_status == "rolled_back" for turn in self.turns
        )

    @property
    def active_fact_status(self) -> Optional[str]:
        return self.turns[-1].fact_status if self.turns else None

    @property
    def has_provisional_patch(self) -> bool:
        return self.active_fact_status == "provisional"

    def prepare_question(self) -> Optional[str]:
        """Return the next question without contacting the provider."""
        if self.resolved or len(self.turns) >= self.max_questions:
            return None
        if len(self.turns) == 1:
            return (
                "The previous clarification did not match the subsequent "
                "navigation evidence. Name a different visible landmark or "
                "location, and describe where it is relative to the route."
            )
        if self.turns:
            return (
                "The previous two clarifications both failed execution "
                "validation. Give one exact currently visible landmark, "
                "together with the turn direction and approximate distance "
                "from it to the destination."
            )
        return (
            f"I cannot verify the landmark '{self.unreliable_landmark}' "
            "after checking multiple views. What landmark or location "
            "should I use instead to complete the navigation task?"
        )

    def answer_prepared_question(
        self,
        question: str,
    ) -> Optional[DialogueTurn]:
        """Execute a previously prepared request against the provider."""
        expected_question = self.prepare_question()
        if expected_question is None:
            return None
        if str(question) != expected_question:
            raise ValueError("prepared question is no longer current")
        answer = str(self.provider.answer(question)).strip()
        if not answer:
            raise ValueError("human help provider returned an empty answer")
        turn = DialogueTurn(
            question_index=len(self.turns) + 1,
            question=question,
            answer=answer,
            trusted_fact=answer,
            instruction_patch=InstructionPatch(
                unreliable_landmark=self.unreliable_landmark,
                replacement_landmark=str(
                    getattr(self.provider, "replacement_landmark", answer)
                ).strip(),
                status="confirmed" if self.trust_answer else "provisional",
            ),
        )
        self.turns.append(turn)
        return turn

    def ask_for_help(self) -> Optional[DialogueTurn]:
        """Backward-compatible prepare-and-answer convenience boundary."""
        question = self.prepare_question()
        if question is None:
            return None
        return self.answer_prepared_question(question)

    def start_execution(self, step: int) -> None:
        """Start the bounded execution window for the active answer."""
        if self.active_fact_status == "confirmed":
            self.execution_started_step = None
            return
        if not self.has_provisional_patch:
            raise ValueError("execution requires a provisional clarification")
        self.execution_started_step = int(step)

    def validate_execution_timeout(
        self,
        current_step: int,
        max_execution_steps: int,
    ) -> Optional[ExecutionValidation]:
        """Rollback a provisional answer after its bounded action window."""
        if not self.has_provisional_patch or self.execution_started_step is None:
            return None
        if int(max_execution_steps) < 1:
            return None
        if int(current_step) - self.execution_started_step < int(max_execution_steps):
            return None
        validation = self.validate_execution(False, can_requery=False)
        self.execution_started_step = None
        return validation

    def prompt_context(self) -> str:
        if not self.resolved:
            return "No human clarification has been received."
        facts = "\n".join(
            f"- [{turn.fact_status}] {turn.trusted_fact}"
            for turn in self.turns
            if turn.fact_status != "rolled_back"
        )
        evidence_status = (
            "confirmed evidence"
            if self.active_fact_status == "confirmed"
            else "provisional evidence"
        )
        instance_status = (
            " A matching label was observed, but instance/goal-region "
            "support is still required before confirmation."
            if self.turns[-1].replacement_observed
            and self.active_fact_status == "provisional"
            else ""
        )
        patch = self.turns[-1].instruction_patch
        if self.active_fact_status == "confirmed":
            return (
                "Human clarification has been received as confirmed evidence. "
                "The user's correction is authoritative. Replace "
                f"'{self.unreliable_landmark}' with "
                f"'{patch.replacement_landmark}' as the navigation goal. "
                "This correction changes only the terminal landmark; every "
                "earlier route clause, room, doorway, and turn direction "
                "remains authoritative. If a visible matching landmark "
                "conflicts with the next unfinished route turn, treat it as "
                "a distractor and follow the route turn first. "
                "Continue the ordinary navigation policy from the current "
                "state using the patched TODO list; do not search for or "
                "return to the replaced landmark. A model STOP remains only "
                "a proposal, and the existing runtime terminal-evidence gate "
                "alone may authorize environment STOP."
            )
        return (
            f"Human clarification has been received as {evidence_status}. "
            "Use it to generate the next recovery action, but keep it subject "
            "to validation against subsequent navigation progress:\n"
            f"{facts}\n"
            f"Do not continue searching for '{self.unreliable_landmark}'."
            f"{instance_status}\n"
            "Structured recovery objective:\n"
            f"- replacement_landmark: {patch.replacement_landmark}\n"
            "- ordered_route_rule: preserve the TODO order around the final "
            "landmark. If the TODO immediately before the final landmark is "
            "still pending, advance and independently confirm that route "
            "stage first. The replacement landmark alone is not evidence "
            "that the preceding room, doorway, or turn was reached\n"
            "- grounding_status: unknown until a specific matching instance "
            "is directly observed; do not infer it from an expected location "
            "or a related sign\n"
            "- next_information_goal: after the immediately preceding route "
            "stage is independently confirmed, locate and visually verify "
            "that specific replacement-landmark instance\n"
            "- navigation_target_rule: choose a visible target that advances "
            "that information goal\n"
            "- stop_proposal_condition: VA may propose STOP only when the "
            "replacement instance and a distinct visible goal region are "
            "directly observed; return their visual evidence without claiming "
            "agent occupancy\n"
            "- stop_authorization_condition: only the runtime geometry and "
            "continuity gate may authorize environment STOP after independent "
            "agent-occupancy support; a model STOP is only a proposal"
        )

    def validate_execution(
        self,
        success: bool,
        *,
        can_requery: bool = False,
    ) -> Optional[ExecutionValidation]:
        if not self.turns:
            return None
        turn = self.turns[-1]
        if turn.fact_status == "confirmed":
            return ExecutionValidation(
                question_index=turn.question_index,
                fact_status=turn.fact_status,
                success=True,
                next_action="continue",
                reason=(
                    "The clarification was already confirmed by direct "
                    "replacement-landmark observation."
                ),
            )
        if success:
            turn.fact_status = "confirmed"
            return ExecutionValidation(
                question_index=turn.question_index,
                fact_status=turn.fact_status,
                success=True,
                next_action="continue",
                reason="The clarification led to a successful execution.",
            )

        turn.fact_status = "rolled_back"
        if can_requery and self.question_budget_remaining > 0:
            return ExecutionValidation(
                question_index=turn.question_index,
                fact_status=turn.fact_status,
                success=False,
                next_action="requery",
                reason=(
                    "The provisional clarification failed validation, but "
                    "another useful query is available within budget."
                ),
            )
        if can_requery and self.question_budget_remaining == 0:
            return ExecutionValidation(
                question_index=turn.question_index,
                fact_status=turn.fact_status,
                success=False,
                next_action="safe_terminate",
                reason=(
                    "All allowed clarification answers failed execution "
                    "validation; the clarification budget is exhausted."
                ),
                terminal_reason="clarification_budget_exhausted",
            )
        return ExecutionValidation(
            question_index=turn.question_index,
            fact_status=turn.fact_status,
            success=False,
            next_action="safe_terminate",
            reason=(
                "The provisional clarification failed validation and no "
                "useful in-budget query is available at this boundary."
            ),
        )

    def validate_clarification_observation(
        self,
        clarification_visibility: str,
        *,
        goal_region_supported: bool = True,
    ) -> Optional[ExecutionValidation]:
        """Confirm only when label visibility and goal-region support agree."""
        if not self.has_provisional_patch:
            return None
        visibility = str(clarification_visibility).strip().lower()
        if visibility != "observed":
            return None
        turn = self.turns[-1]
        if not goal_region_supported:
            if turn.replacement_observed:
                return None
            turn.replacement_observed = True
            return ExecutionValidation(
                question_index=turn.question_index,
                fact_status=turn.fact_status,
                success=False,
                next_action="gather_evidence",
                reason=(
                    "The replacement label was directly observed, but the "
                    "specific instance and goal region remain unverified."
                ),
            )
        turn.fact_status = "confirmed"
        return ExecutionValidation(
            question_index=turn.question_index,
            fact_status=turn.fact_status,
            success=True,
            next_action="continue",
            reason=(
                "The provisional replacement landmark was directly "
                "observed after clarification."
            ),
        )

    def validate_stop_proposal(
        self,
        clarification_visibility: str,
        *,
        goal_region_supported: bool = True,
    ) -> Optional[ExecutionValidation]:
        """Validate a provisional patch before a proposed terminal action."""
        visibility = str(clarification_visibility).strip().lower()
        if self.has_provisional_patch and visibility == "observed":
            return self.validate_clarification_observation(
                visibility,
                goal_region_supported=goal_region_supported,
            )
        return self.validate_execution(
            success=False,
            can_requery=True,
        )


def create_scripted_dialogue_recovery(
    enabled: bool,
    unreliable_landmark: Optional[str],
    replacement_landmark: Optional[str],
    max_questions: int = 3,
    trust_answer: bool = False,
) -> Optional[DialogueRecovery]:
    if not enabled or not unreliable_landmark or not replacement_landmark:
        return None
    return DialogueRecovery(
        unreliable_landmark=unreliable_landmark,
        provider=ScriptedHumanHelpProvider(replacement_landmark),
        max_questions=max_questions,
        trust_answer=trust_answer,
    )
