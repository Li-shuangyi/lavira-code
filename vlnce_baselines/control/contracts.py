import copy
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Iterator, Optional, Tuple


GridCell = Tuple[int, int]


class FrozenMapping(Mapping):
    """Small recursively immutable mapping for canonical state snapshots."""

    __slots__ = ("_items",)

    def __init__(self, values=()):
        source = values.items() if isinstance(values, Mapping) else values
        self._items = tuple(
            (str(key), freeze_value(value)) for key, value in source
        )

    def __getitem__(self, key):
        for item_key, value in self._items:
            if item_key == key:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        return (key for key, _ in self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __deepcopy__(self, memo):
        return self

    def __repr__(self) -> str:
        return f"FrozenMapping({dict(self)!r})"


def freeze_value(value):
    if isinstance(value, FrozenMapping):
        return value
    if isinstance(value, Mapping):
        return FrozenMapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(freeze_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(freeze_value(item) for item in value)
    return copy.deepcopy(value)


def thaw_value(value):
    if isinstance(value, FrozenMapping):
        return {key: thaw_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw_value(item) for item in value]
    if isinstance(value, frozenset):
        return {thaw_value(item) for item in value}
    return copy.deepcopy(value)


class RecoveryPhase(str, Enum):
    INACTIVE = "inactive"
    DETECTED = "detected"
    EVIDENCE_PENDING = "evidence_pending"
    HYPOTHESIS_ACTIVE = "hypothesis_active"
    AUTHORIZED = "authorized"
    ANSWER_RECEIVED = "answer_received"
    GROUNDING = "grounding"
    ACTING = "acting"
    TERMINAL_CANDIDATE = "terminal_candidate"
    COMPLETED = "completed"
    FAILED = "failed"


class NavigationPhase(str, Enum):
    PANORAMA = "panorama"
    TARGET_SELECTION = "target_selection"
    NAVIGATING = "navigating"
    TERMINAL_NAVIGATING = "terminal_navigating"
    STOP_PENDING = "stop_pending"


class TerminalOccupancyRelation(str, Enum):
    INSIDE = "inside"
    BODY_OVERLAP = "body_overlap"
    NEAR_BOUNDARY = "near_boundary"
    APPROACHABLE = "approachable"
    UNREACHABLE = "unreachable"
    NO_FOOTPRINT = "no_footprint"
    INVALID_POSE = "invalid_pose"


class NavigationDirectiveKind(str, Enum):
    KEEP_NAVIGATING = "keep_navigating"
    SET_TARGET = "set_target"
    CLEAR_TARGET = "clear_target"
    REPLAN_TARGET = "replan_target"
    REOBSERVE = "reobserve"
    QUEUE_STOP = "queue_stop"
    RESET_ROUTE = "reset_route"
    ABORT_TERMINAL = "abort_terminal"


@dataclass(frozen=True)
class NavigationRuntimeState:
    phase: NavigationPhase = NavigationPhase.PANORAMA
    route_version: int = 0
    target_set_step: Optional[int] = None
    translation_cells: Tuple[GridCell, ...] = ()


@dataclass(frozen=True)
class TerminalOccupancyStatus:
    relation: TerminalOccupancyRelation
    reason: str
    agent_cell: Optional[GridCell] = None
    navigation_cell: Optional[GridCell] = None
    footprint_boundary_distance_cells: Optional[float] = None
    agent_radius_cells: float = 0.0

    @property
    def occupancy_supported(self) -> bool:
        return self.relation in {
            TerminalOccupancyRelation.INSIDE,
            TerminalOccupancyRelation.BODY_OVERLAP,
        }

    @classmethod
    def from_mapping(cls, status: Mapping):
        relation = status.get("classification")
        if relation is None:
            reason = status.get("reason")
            relation = {
                "agent_cell_inside_persistent_footprint": (
                    TerminalOccupancyRelation.INSIDE
                ),
                "agent_body_overlaps_persistent_footprint": (
                    TerminalOccupancyRelation.BODY_OVERLAP
                ),
                "no_persistent_footprint": (
                    TerminalOccupancyRelation.NO_FOOTPRINT
                ),
                "agent_pose_invalid_or_outside_map": (
                    TerminalOccupancyRelation.INVALID_POSE
                ),
            }.get(
                reason,
                (
                    TerminalOccupancyRelation.APPROACHABLE
                    if status.get("nearest_terminal_navigation_cell")
                    is not None
                    else TerminalOccupancyRelation.UNREACHABLE
                ),
            )
        relation = TerminalOccupancyRelation(relation)
        agent_cell = status.get("agent_cell")
        navigation_cell = status.get("nearest_terminal_navigation_cell")
        return cls(
            relation=relation,
            reason=str(status.get("reason", "")),
            agent_cell=(
                None if agent_cell is None else tuple(map(int, agent_cell))
            ),
            navigation_cell=(
                None
                if navigation_cell is None
                else tuple(map(int, navigation_cell))
            ),
            footprint_boundary_distance_cells=status.get(
                "nearest_footprint_boundary_distance_cells"
            ),
            agent_radius_cells=float(status.get("agent_radius_cells", 0.0)),
        )


@dataclass(frozen=True)
class NavigationDirective:
    kind: NavigationDirectiveKind
    state: NavigationRuntimeState
    target_xy: Optional[GridCell] = None
    blocked_target_xy: Optional[GridCell] = None
    reason: str = ""


@dataclass(frozen=True)
class ExecutableObjective:
    target_label: str
    target_entity_id: Optional[str] = None
    target_instance_id: Optional[str] = None
    target_footprint: Tuple[GridCell, ...] = ()
    goal_region_label: Optional[str] = None
    grounding_evidence_ids: Tuple[str, ...] = ()
    coordinate_frame: str = "map_cell_row_column"
    required_spatial_relation: Optional[str] = None


@dataclass(frozen=True, order=True)
class BlockedNavigationTarget:
    target_xy: GridCell
    spatial_revision: int
    reason: str


@dataclass(frozen=True)
class NavigationCommand:
    command_id: str
    action: int
    objective_id: str
    state_version: int
    route_version: int
    expected_outcome: str
    terminal_proposal_id: Optional[str] = None
    terminal_snapshot_digest: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command_id": self.command_id,
            "action": self.action,
            "objective_id": self.objective_id,
            "state_version": self.state_version,
            "route_version": self.route_version,
            "expected_outcome": self.expected_outcome,
            "terminal_proposal_id": self.terminal_proposal_id,
            "terminal_snapshot_digest": self.terminal_snapshot_digest,
        }


@dataclass(frozen=True)
class ActionOutcome:
    command_id: str
    status: str
    observations: FrozenMapping
    objective_id: str = ""
    command_state_version: int = 0
    route_version: int = 0
    expected_outcome: str = ""
    terminal_proposal_id: Optional[str] = None
    terminal_snapshot_digest: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command_id": self.command_id,
            "status": self.status,
            "observations": thaw_value(self.observations),
            "objective_id": self.objective_id,
            "command_state_version": self.command_state_version,
            "route_version": self.route_version,
            "expected_outcome": self.expected_outcome,
            "terminal_proposal_id": self.terminal_proposal_id,
            "terminal_snapshot_digest": self.terminal_snapshot_digest,
        }


@dataclass(frozen=True)
class TerminalSnapshot:
    proposal_id: str
    evidence_ids: Tuple[str, ...]
    authority_id: str
    objective_id: str
    route_version: int
    state_version: int
    goal_region_label: str
    stop_bbox: FrozenMapping
    digest: str

    @classmethod
    def create(
        cls,
        *,
        proposal_id: str,
        evidence_ids: Tuple[str, ...],
        authority_id: str,
        objective_id: str,
        route_version: int,
        state_version: int,
        goal_region_label: str,
        stop_bbox: Any,
    ):
        frozen_bbox = freeze_value(stop_bbox or {})
        if not isinstance(frozen_bbox, FrozenMapping):
            raise ValueError("terminal stop_bbox must be a mapping")
        payload = {
            "proposal_id": proposal_id,
            "evidence_ids": list(evidence_ids),
            "authority_id": authority_id,
            "objective_id": objective_id,
            "route_version": route_version,
            "state_version": state_version,
            "goal_region_label": goal_region_label,
            "stop_bbox": thaw_value(frozen_bbox),
        }
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return cls(
            proposal_id=proposal_id,
            evidence_ids=tuple(evidence_ids),
            authority_id=authority_id,
            objective_id=objective_id,
            route_version=route_version,
            state_version=state_version,
            goal_region_label=goal_region_label,
            stop_bbox=frozen_bbox,
            digest=digest,
        )


@dataclass(frozen=True)
class TerminalTransactionState:
    verification_request: Optional[Any] = None
    goal_region_label: Optional[str] = None
    verification_start_action_count: Optional[int] = None
    stop_bbox: Optional[Any] = None
    visual_evidence_id: Optional[str] = None
    source_image_sha256: Optional[str] = None
    blocked_target_cells: Tuple[GridCell, ...] = ()
    snapshot: Optional[TerminalSnapshot] = None
