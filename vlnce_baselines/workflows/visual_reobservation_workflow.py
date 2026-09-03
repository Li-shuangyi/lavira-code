"""Bounded panorama-first visual reobservation workflow."""

from dataclasses import dataclass
from typing import Optional, Tuple

from vlnce_baselines.control.task_state import CanonicalTaskStateStore


@dataclass(frozen=True)
class VisualObservationRequest:
    kind: str
    landmark: str
    search_region: str
    heading_sector: Optional[str] = None
    origin_position_bucket: Optional[Tuple[int, int]] = None


class VisualReobservationWorkflow:
    HEADINGS = ("forward", "left", "behind", "right")
    MAX_PENDING_POSITION_DEFERRALS = 3
    MAX_NAVIGATION_ACTIONS_TOTAL = 20

    def __init__(self, state_store: CanonicalTaskStateStore) -> None:
        self._state_store = state_store

    def start(self, landmark: str, search_region: str):
        return self._state_store.start_visual_coverage(
            landmark=landmark,
            search_region=search_region,
        )

    def record_observation(self, **observation):
        return self._state_store.record_visual_coverage_observation(
            **observation
        )

    def complete(self):
        return self._state_store.complete_visual_coverage()

    def next_request(
        self, *, position_bucket: Tuple[int, int]
    ) -> VisualObservationRequest:
        state = self._state_store.state
        if not state.visual_coverage_landmark:
            raise RuntimeError("visual coverage is not active")
        if state.visual_coverage_extra_position_used:
            request = VisualObservationRequest(
                kind="exhausted",
                landmark=state.visual_coverage_landmark,
                search_region=state.visual_coverage_search_region,
            )
            self._state_store.set_visual_observation_request(request.__dict__)
            return request
        seen = {
            item["heading_sector"]
            for item in state.visual_coverage_observations
            if tuple(item["position_bucket"]) == tuple(position_bucket)
        }
        missing = next(
            (heading for heading in self.HEADINGS if heading not in seen),
            None,
        )
        if missing is not None:
            request = VisualObservationRequest(
                kind="reuse_panorama",
                landmark=state.visual_coverage_landmark,
                search_region=state.visual_coverage_search_region,
                heading_sector=missing,
            )
        else:
            request = VisualObservationRequest(
                kind="local_next_best_view",
                landmark=state.visual_coverage_landmark,
                search_region=state.visual_coverage_search_region,
                origin_position_bucket=tuple(position_bucket),
            )
        self._state_store.set_visual_observation_request(request.__dict__)
        return request

    def mark_extra_position_used(self):
        return self._state_store.mark_visual_extra_position_used()

    def accept_pending_position(
        self, *, position_bucket: Tuple[int, int]
    ) -> bool:
        """Accept exactly one genuinely new position for the pending request."""
        state = self._state_store.state
        request = state.visual_coverage_pending_request
        if not request or request.get("kind") != "local_next_best_view":
            return True
        origin = tuple(request.get("origin_position_bucket") or ())
        if tuple(position_bucket) == origin:
            return False
        if not state.visual_coverage_extra_position_used:
            self.mark_extra_position_used()
        return True

    def mark_navigation_attempt(
        self, *, target_xy: Tuple[int, int], start_action_count: int = 0
    ):
        """Bind one real navigation target to the pending NBV request."""
        request = dict(
            self._state_store.state.visual_coverage_pending_request or {}
        )
        if request.get("kind") != "local_next_best_view":
            return self._state_store.state
        request["navigation_attempted"] = True
        request["target_xy"] = tuple(int(value) for value in target_xy)
        request.setdefault(
            "navigation_start_action_count", int(start_action_count)
        )
        return self._state_store.set_visual_observation_request(request)

    def navigation_action_budget_exhausted(
        self, *, current_action_count: int
    ) -> bool:
        """Bound one dispatched local-NBV navigation attempt."""
        request = (
            self._state_store.state.visual_coverage_pending_request or {}
        )
        if (
            request.get("kind") != "local_next_best_view"
            or not request.get("navigation_attempted")
        ):
            return False
        start = int(request.get("navigation_start_action_count", 0))
        return (
            int(current_action_count) - start
            >= self.MAX_NAVIGATION_ACTIONS_TOTAL
        )

    def defer_pending_position(
        self, *, exhausted_reason: Optional[str] = None
    ) -> tuple[int, bool]:
        """Count only a dispatched NBV target that failed to change position."""
        request = dict(
            self._state_store.state.visual_coverage_pending_request or {}
        )
        if request.get("kind") != "local_next_best_view":
            return 0, False
        if not request.get("navigation_attempted"):
            return int(request.get("deferred_attempts", 0)), False
        attempts = int(request.get("deferred_attempts", 0)) + 1
        if exhausted_reason or attempts >= self.MAX_PENDING_POSITION_DEFERRALS:
            self._state_store.set_visual_observation_request({
                "kind": "exhausted",
                "landmark": request["landmark"],
                "search_region": request["search_region"],
                "reason": exhausted_reason or "next_best_view_not_reached",
                "deferred_attempts": attempts,
            })
            return attempts, True
        request["deferred_attempts"] = attempts
        request["navigation_attempted"] = False
        request.pop("target_xy", None)
        self._state_store.set_visual_observation_request(request)
        return attempts, False
