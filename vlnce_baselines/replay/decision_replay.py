"""Load and strictly replay recorded LA/VA decisions."""

import copy
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional


SUPPORTED_REPLAY_MODES = {
    "full",
    "prefix_until_recovery",
    "prefix_until_terminal_deferral",
    "prefix_until_exhausted",
}


def replay_safe_progress_analysis(
    decision: Dict[str, Any], replay_exhausted: bool
) -> str:
    if "_decision_replay" in decision and replay_exhausted:
        return (
            "Replay prefix completed; re-evaluate the current view using the "
            "active instruction and TODO."
        )
    return str(decision.get("progress_analysis", ""))


@dataclass(frozen=True)
class ReplayDecision:
    kind: str
    step: int
    output: Dict[str, Any]
    todo_list_after: Optional[List[Dict[str, Any]]] = None


class DecisionReplay:
    def __init__(
        self,
        trace_path: str,
        mode: str = "prefix_until_recovery",
        strict_steps: bool = True,
    ) -> None:
        if mode not in SUPPORTED_REPLAY_MODES:
            raise ValueError(
                f"Unsupported replay mode {mode!r}; "
                f"expected one of {sorted(SUPPORTED_REPLAY_MODES)}"
            )
        self.trace_path = str(trace_path)
        self.mode = mode
        self.strict_steps = bool(strict_steps)
        self.episode_id: Optional[str] = None
        self.decisions = self._load_trace(self.trace_path)
        self.cursor = 0
        self.active = True
        self.disabled_reason: Optional[str] = None
        self.todo_landmark_substitution: Optional[Dict[str, str]] = None

    def set_todo_landmark_substitution(
        self, original_landmark: str, injected_landmark: str
    ) -> None:
        substitution = {
            "original": str(original_landmark),
            "injected": str(injected_landmark),
        }
        if self.todo_landmark_substitution == substitution:
            return
        if self.todo_landmark_substitution is not None:
            raise ValueError("Replay TODO landmark substitution already configured")
        pattern = re.compile(re.escape(substitution["original"]), re.IGNORECASE)
        replaced = []
        replacement_count = 0
        for decision in self.decisions:
            todos = copy.deepcopy(decision.todo_list_after)
            if todos is not None:
                matches = [item for item in todos if pattern.search(str(item.get("content", "")))]
                if not matches:
                    candidates = []
                    original = substitution["original"].lower().split()
                    for item in todos:
                        words = str(item.get("content", "")).split()
                        best = max((
                            (SequenceMatcher(None, " ".join(original), " ".join(words[start:end]).lower()).ratio(), start, end)
                            for start in range(len(words))
                            for end in range(start + len(original), min(len(words), start + len(original) + 2) + 1)
                        ), default=(0.0, 0, 0))
                        if best[0] >= 0.75:
                            candidates.append((best, item, words))
                    if len(candidates) == 1:
                        (_, start, end), item, words = candidates[0]
                        item["content"] = " ".join(
                            words[:start] + [substitution["injected"]] + words[end:]
                        )
                        matches = [item]
                        replacement_count += 1
                if len(matches) > 1:
                    raise ValueError(
                        "Replay language decision must contain exactly one TODO item "
                        f"for original landmark {substitution['original']!r}"
                    )
                if matches and replacement_count == 0 or (matches and pattern.search(str(matches[0].get("content", "")))):
                    matches[0]["content"] = pattern.sub(
                        substitution["injected"], matches[0]["content"], count=1
                    )
                    replacement_count += 1
            replaced.append(
                ReplayDecision(
                    kind=decision.kind,
                    step=decision.step,
                    output=decision.output,
                    todo_list_after=todos,
                )
            )
        self.decisions = replaced
        if replacement_count == 0:
            raise ValueError(
                "Replay prefix contains no TODO item matching original landmark "
                f"{substitution['original']!r}"
            )
        self.todo_landmark_substitution = substitution

    def _load_trace(self, trace_path: str) -> List[ReplayDecision]:
        path = Path(trace_path)
        if not path.is_file():
            raise FileNotFoundError(f"Decision replay trace not found: {path}")

        decisions = []
        episode_ids = set()
        with path.open("r", encoding="utf-8") as trace_file:
            for line_number, line in enumerate(trace_file, start=1):
                if not line.strip():
                    continue
                record = json.loads(line)
                if record.get("episode_id") is not None:
                    episode_ids.add(str(record["episode_id"]))
                event = record.get("event")
                if event == "language_action_decision":
                    todo_list_after = record.get("todo_list_after")
                    if not isinstance(todo_list_after, list):
                        raise ValueError(
                            "Replay trace language decision at line "
                            f"{line_number} is missing todo_list_after"
                        )
                    decisions.append(
                        ReplayDecision(
                            kind="language",
                            step=int(record["step"]),
                            output=record["decision"],
                            todo_list_after=todo_list_after,
                        )
                    )
                elif event == "vision_action_decision":
                    decisions.append(
                        ReplayDecision(
                            kind="vision",
                            step=int(record["step"]),
                            output=record["bbox"],
                        )
                    )

        if not decisions:
            raise ValueError("Decision replay trace contains no LA/VA decisions")
        if len(episode_ids) != 1:
            raise ValueError(
                "Decision replay trace must contain exactly one episode"
            )
        self.episode_id = next(iter(episode_ids))
        return decisions

    def prepare_episode(self, episode_id: Any) -> None:
        if str(episode_id) != self.episode_id:
            raise ValueError(
                f"Replay trace episode {self.episode_id} does not match "
                f"runtime episode {episode_id}"
            )
        self.cursor = 0
        self.active = True
        self.disabled_reason = None

    def take(self, kind: str, step: int) -> ReplayDecision:
        if not self.active:
            raise RuntimeError("Decision replay is not active")
        if self.cursor >= len(self.decisions):
            raise RuntimeError("Decision replay exhausted before episode end")

        decision = self.decisions[self.cursor]
        if decision.kind != kind or (
            self.strict_steps and decision.step != int(step)
        ):
            raise RuntimeError(
                "Decision replay divergence at index "
                f"{self.cursor}: expected {decision.kind}@{decision.step}, "
                f"received {kind}@{step}"
            )
        self.cursor += 1
        return ReplayDecision(
            kind=decision.kind,
            step=decision.step,
            output=copy.deepcopy(decision.output),
            todo_list_after=copy.deepcopy(decision.todo_list_after),
        )

    def should_replay(self) -> bool:
        """Return replay authority, switching exhausted prefixes to live."""
        if (
            self.active
            and self.mode == "prefix_until_exhausted"
            and self.exhausted
        ):
            self.active = False
            self.disabled_reason = "replay_prefix_exhausted"
        return self.active

    def disable_after_recovery(self) -> bool:
        if self.mode != "prefix_until_recovery" or not self.active:
            return False
        self.active = False
        self.disabled_reason = "landmark_mismatch_recovery_activated"
        return True

    def disable_after_terminal_deferral(self) -> bool:
        if (
            self.mode != "prefix_until_terminal_deferral"
            or not self.active
        ):
            return False
        if not self.exhausted:
            raise RuntimeError(
                "terminal-deferral replay prefix is not exhausted"
            )
        self.active = False
        self.disabled_reason = "terminal_stop_deferred"
        return True

    @property
    def exhausted(self) -> bool:
        return self.cursor == len(self.decisions)

    def validate_episode_end(self) -> None:
        if self.active and self.cursor != len(self.decisions):
            raise RuntimeError(
                "Decision replay episode ended before all decisions were "
                f"consumed: {self.cursor}/{len(self.decisions)}"
            )

    def trace_metadata(self) -> Dict[str, Any]:
        return {
            "enabled": True,
            "trace_path": self.trace_path,
            "mode": self.mode,
            "strict_steps": self.strict_steps,
            "episode_id": self.episode_id,
            "decision_count": len(self.decisions),
            "cursor": self.cursor,
            "active": self.active,
            "disabled_reason": self.disabled_reason,
            "todo_landmark_substitution": self.todo_landmark_substitution,
        }


def load_decision_replay(
    enabled: bool,
    trace_path: str,
    mode: str,
    strict_steps: bool = True,
) -> Optional[DecisionReplay]:
    if not enabled:
        return None
    if not str(trace_path).strip():
        raise ValueError("DECISION_REPLAY.TRACE_PATH is required when enabled")
    return DecisionReplay(trace_path, mode, strict_steps=strict_steps)
