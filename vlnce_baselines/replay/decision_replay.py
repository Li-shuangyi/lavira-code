"""Load and strictly replay recorded LA/VA decisions."""

import copy
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


SUPPORTED_REPLAY_MODES = {"full", "prefix_until_recovery"}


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
    ) -> None:
        if mode not in SUPPORTED_REPLAY_MODES:
            raise ValueError(
                f"Unsupported replay mode {mode!r}; "
                f"expected one of {sorted(SUPPORTED_REPLAY_MODES)}"
            )
        self.trace_path = str(trace_path)
        self.mode = mode
        self.episode_id: Optional[str] = None
        self.decisions = self._load_trace(self.trace_path)
        self.cursor = 0
        self.active = True
        self.disabled_reason: Optional[str] = None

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
        if decision.kind != kind or decision.step != int(step):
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

    def disable_after_recovery(self) -> bool:
        if self.mode != "prefix_until_recovery" or not self.active:
            return False
        self.active = False
        self.disabled_reason = "landmark_mismatch_recovery_activated"
        return True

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
            "episode_id": self.episode_id,
            "decision_count": len(self.decisions),
            "cursor": self.cursor,
            "active": self.active,
            "disabled_reason": self.disabled_reason,
        }


def load_decision_replay(
    enabled: bool,
    trace_path: str,
    mode: str,
) -> Optional[DecisionReplay]:
    if not enabled:
        return None
    if not str(trace_path).strip():
        raise ValueError("DECISION_REPLAY.TRACE_PATH is required when enabled")
    return DecisionReplay(trace_path, mode)
