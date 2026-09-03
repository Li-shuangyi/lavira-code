import base64
import copy
import gzip
import hashlib
import io
import json
import math
import os
import re
import time
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import asdict
from typing import List, Dict

import numpy as np
from PIL import Image, ImageDraw
from fastdtw import fastdtw
from skimage.morphology import binary_closing
from torch import Tensor
from torchvision import transforms
from tqdm import tqdm
import supervision as sv

from habitat import logger
from habitat_extensions.measures import NDTW
from habitat.core.simulator import Observations
from habitat_baselines.common.base_trainer import BaseTrainer
from habitat_baselines.common.environments import get_env_class
from habitat.sims.habitat_simulator.actions import HabitatSimActions
from habitat_baselines.common.baseline_registry import baseline_registry

# Import Habitat visualization utilities
from habitat.utils.visualizations import maps

from .utils.prompts import *
from vlnce_baselines.utils.map_utils import *
from vlnce_baselines.utils.data_utils import OrderedSet
from vlnce_baselines.map.mapping import Semantic_Mapping
from vlnce_baselines.models.Policy import FusionMapPolicy
from vlnce_baselines.common.env_utils import construct_envs
from vlnce_baselines.common.utils import get_device
from vlnce_baselines.injection import (
    apply_instruction_injection,
    create_scripted_dialogue_recovery,
    create_landmark_mismatch_recovery,
    create_landmark_not_observed_detector,
    LandmarkInteractionPolicy,
    landmark_observation_has_treatment_authority,
    landmark_observation_is_relevant,
    load_instruction_injections,
)
from vlnce_baselines.map.semantic_prediction import GroundedSAM
from vlnce_baselines.replay import (
    load_decision_replay,
    replay_safe_progress_analysis,
)
from vlnce_baselines.evidence.contracts import (
    CameraIntrinsics,
    DecisionKind,
    ExecutionDisposition,
    GateDecision,
    GateMode,
    OutcomeStatus,
    GoalRegionGeometryObservation,
    MapCell,
)
from vlnce_baselines.control import NavigationPhase
from vlnce_baselines.control.contracts import thaw_value
from vlnce_baselines.evidence.envelope_builder import (
    EvidenceEnvelopeBuilder,
    load_run_identity,
)
from vlnce_baselines.evidence.landmark_conflict_aggregator import (
    LandmarkConflictEvidenceAggregator,
)
from vlnce_baselines.evidence.landmark_conflict_assessor import (
    LandmarkConflictAssessor,
)
from vlnce_baselines.evidence.vision_observation_quality import (
    VisionObservationQualityTracker,
    vision_unknown_contract_error,
)
from vlnce_baselines.evidence.atomic_landmark_observation import (
    AtomicLandmarkObservation,
    AtomicLandmarkObservationError,
    parse_atomic_landmark_grounding,
    parse_atomic_landmark_observation,
)
from vlnce_baselines.evidence.goal_region_depth_sampler import (
    GoalRegionDepthSampler,
)
from vlnce_baselines.evidence.terminal_perception_parser import (
    TerminalPerceptionParser,
    canonicalize_terminal_stop_target,
    terminal_stop_payload_contract_error,
    terminal_stop_target_matches_goal_region,
)
from vlnce_baselines.workflows import (
    EvidenceDecisionWorkflow,
    RecoveryExecutionWorkflow,
    build_evidence_gate_runtime,
    LandmarkMismatchVerificationWorkflow,
    RecoveryInteractionWorkflow,
    TerminalStopEnforcementWorkflow,
    TerminalStopRuntimeProjection,
    TerminalVerificationWorkflow,
    VisualReobservationWorkflow,
)
from vlnce_baselines.utils.constant import base_classes, map_channels
from .utils.api import LaViRA_API
from .utils.depth_utils import get_world_xz_from_pixel
from .utils.visualization import LaViRAVisualizer

import warnings

warnings.filterwarnings('ignore')


class _CanonicalTerminalField:
    """Compatibility view backed by CanonicalTaskState.terminal_state."""

    def __init__(self, field_name, default_factory=lambda: None):
        self.field_name = field_name
        self.default_factory = default_factory

    def __get__(self, instance, owner):
        if instance is None:
            return self
        store = getattr(instance, "task_state_store", None)
        if store is not None and store.initialized:
            value = copy.deepcopy(
                getattr(store.state.terminal_state, self.field_name)
            )
        else:
            fallback = getattr(instance, "_terminal_state_fallback", {})
            value = copy.deepcopy(
                fallback.get(self.field_name, self.default_factory())
            )
        if self.field_name == "blocked_target_cells":
            return {
                MapCell(row=int(row), column=int(column))
                for row, column in value
            }
        return value

    def __set__(self, instance, value):
        if self.field_name == "blocked_target_cells":
            value = tuple(
                (
                    (int(cell.row), int(cell.column))
                    if hasattr(cell, "row") and hasattr(cell, "column")
                    else (int(cell[0]), int(cell[1]))
                )
                for cell in value
            )
        store = getattr(instance, "task_state_store", None)
        if store is not None and store.initialized:
            store.update_terminal_state(**{self.field_name: value})
            return
        fallback = getattr(instance, "_terminal_state_fallback", None)
        if fallback is None:
            fallback = {}
            instance._terminal_state_fallback = fallback
        fallback[self.field_name] = copy.deepcopy(value)


class VLMReasoningAgent:
    @property
    def todo_list(self):
        store = getattr(self, "task_state_store", None)
        if store is not None and store.initialized:
            if not store.state.todos_installed:
                return None
            return store.planning_todo_list()
        return getattr(self, "_todo_list_fallback", None)

    @todo_list.setter
    def todo_list(self, value):
        store = getattr(self, "task_state_store", None)
        if store is not None and store.initialized:
            if value is None:
                if store.state.todos_installed:
                    store.clear_todos()
                return
            value = copy.deepcopy(list(value))
            if store.state.todos_installed and value == store.planning_todo_list():
                return
            store.install_todos(value)
            return
        self._todo_list_fallback = copy.deepcopy(value)

    def __init__(self, visualizer: LaViRAVisualizer):
        va_api_key = os.getenv('VA_API_KEY', None)
        va_base_url = os.getenv("VA_BASE_URL", None)
        va_model_name = os.getenv('VA_MODEL_NAME', 'Qwen/Qwen2.5-VL-32B-Instruct')
        self.va_model_name = va_model_name
        self.va_bbox_format = os.getenv("VA_BBOX_FORMAT", "auto").lower()

        la_api_key = os.getenv('LA_API_KEY', None)
        la_base_url = os.getenv('LA_BASE_URL', None)
        la_model_name = os.getenv("LA_MODEL_NAME", 'gpt-4o-2024-11-20')
        self.model = LaViRA_API(
            la_api_key=la_api_key,
            la_base_url=la_base_url,
            la_model_name=la_model_name,
            va_model_name=va_model_name,
            va_api_key=va_api_key,
            va_base_url=va_base_url
        )
        self.model.eval()
        self.visualizer = visualizer
        self.todo_list = None
        self.task_state_store = None
        self.latest_output = {}
        self.decision_replay = None
        self.route_order_corrections = 0

    def set_decision_replay(self, decision_replay):
        self.decision_replay = decision_replay

    def set_task_state_store(self, task_state_store):
        self.task_state_store = task_state_store

    def _install_todos(self, todos):
        if self.task_state_store is None or not self.task_state_store.initialized:
            self.todo_list = todos
            return
        self.task_state_store.install_todos(todos)

    def _format_todo_for_prompt(self):
        if not self.todo_list:
            return "(empty)"
        lines = []
        for index, item in enumerate(self.todo_list):
            mark = "x" if item.get("status") == "completed" else " "
            result = item.get("result", "")
            suffix = f" => {result}" if result else ""
            lines.append(f"- [{mark}] [{index}] {item.get('content', '')}{suffix}")
        return "\n".join(lines)

    def _generate_todo_list(self, instruction):
        prompt = LA_PROMPT_TODO_GENERATOR.format(instruction=instruction)
        output_text = self.model.generate(
            messages=[{"role": "user", "content": [{"type": "text", "text": prompt}]}],
            max_new_tokens=2048,
            temperature=0.3,
            use_la=True
        )
        match = re.search(r'\{.*\}', output_text, re.DOTALL)
        try:
            todos = json.loads(match.group()).get("todos", []) if match else []
            todos = [
                {
                    "content": str(item["content"]),
                    "status": "completed" if item.get("status") == "completed" else "pending",
                    "result": str(item.get("result", ""))
                }
                for item in todos if isinstance(item, dict) and item.get("content")
            ]
        except (AttributeError, TypeError, ValueError, json.JSONDecodeError):
            todos = []
        if not todos:
            todos = [{"content": instruction, "status": "pending", "result": ""}]
        self._install_todos(todos)

    def _apply_todo_updates(
        self,
        updates,
    ):
        task_state_store = getattr(self, "task_state_store", None)
        if task_state_store is not None and task_state_store.initialized:
            raise RuntimeError(
                "canonical TODO updates require a decision transaction"
            )
        rejections = []
        if not isinstance(updates, list) or not isinstance(self.todo_list, list):
            return rejections
        for update in updates:
            if not isinstance(update, dict):
                continue
            index = update.get("index")
            if not isinstance(index, int) or not 0 <= index < len(self.todo_list):
                continue
            if update.get("status") == "completed" and str(update.get("result", "")).strip():
                incomplete_prerequisites = [
                    prior_index
                    for prior_index, item in enumerate(self.todo_list[:index])
                    if item.get("status") != "completed"
                ]
                if incomplete_prerequisites:
                    rejections.append(
                        {
                            "index": index,
                            "reason": "incomplete_prerequisites",
                            "predecessor_indices": incomplete_prerequisites,
                        }
                    )
                    continue
                self.todo_list[index]["status"] = "completed"
                self.todo_list[index]["result"] = str(update["result"])
            elif update.get("status") == "pending":
                self.todo_list[index]["status"] = "pending"
        return rejections

    def _preview_todo_updates(self, updates):
        task_state_store = getattr(self, "task_state_store", None)
        if task_state_store is None or not task_state_store.initialized:
            rejections = self._apply_todo_updates(updates)
            proposed = copy.deepcopy(self.todo_list)
            return proposed, rejections, None
        return task_state_store.preview_todo_updates(updates)

    def _resolved_bbox_format(self):
        bbox_format = self.va_bbox_format
        if bbox_format == "auto":
            model_name = self.va_model_name.lower()
            bbox_format = "relative_1000" if "qwen3-vl" in model_name or "gemini" in model_name else "pixels"
        if bbox_format not in ("relative_1000", "pixels"):
            raise ValueError(
                f"Unsupported VA_BBOX_FORMAT={self.va_bbox_format!r}; "
                "use auto, pixels, or relative_1000"
            )
        return bbox_format

    def _bbox_coordinate_instruction(self, width, height):
        if self._resolved_bbox_format() == "relative_1000":
            return (
                "return bbox_2d in normalized 0-1000 coordinates, where "
                "(0,0) is the top-left and (1000,1000) is the bottom-right; "
                "do NOT return image-pixel coordinates"
            )
        return (
            f"return bbox_2d in actual image pixels: x in [0,{width}], "
            f"y in [0,{height}], with (0,0) at the top-left"
        )

    def _bbox_to_pixels(self, bbox_2d, width, height):
        """Convert [x1, y1, x2, y2] from the configured convention to pixels."""
        coords = [float(value) for value in bbox_2d[:4]]
        bbox_format = self._resolved_bbox_format()
        if bbox_format == "relative_1000":
            x1, y1, x2, y2 = coords
            coords = [x1 * width / 1000.0, y1 * height / 1000.0, x2 * width / 1000.0, y2 * height / 1000.0]
        return [int(round(value)) for value in coords], bbox_format


    def img_to_base64(self, img: Image.Image) -> str:
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_base64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
        return img_base64

    def navigate_or_backtrack(
        self,
        instruction,
        visited_targets,
        expected_landmark=None,
        mismatch_recovery_context=None,
        terminal_verification_context=None,
        terminal_verification_occupancy_supported=False,
    ):
        """
        Use Language Action Model to analyze instruction + history + 4-dir images，decide where to nav or backtrack
        return LA：navigate to [left, right, forward, behind] / backtrack to <waypoint_id>
        """

        replay_step = (
            visited_targets[-1]["step"] if visited_targets else 0
        )
        if (
            self.decision_replay
            and self.decision_replay.should_replay()
        ):
            replayed = self.decision_replay.take("language", replay_step)
            self._install_todos(replayed.todo_list_after)
            result = replayed.output
            result["_decision_replay"] = {
                "kind": replayed.kind,
                "source_step": replayed.step,
                "index": self.decision_replay.cursor - 1,
            }
            self.latest_output = result
            return result

        if self.todo_list is None:
            self._generate_todo_list(instruction)
        panorama_images = visited_targets[-1]['panorama_frames'] if visited_targets else []

        # History：[init image] -> "turn xxx" -> [dir image] -> "go to xxx" -> [arrival image] -> ...
        history_content = []

        for i, target in enumerate(visited_targets[:-1]):
            if 'init_image' in target:
                history_content.append({"type": "image_url", "image_url": {
                    "url": f"data:image/png;base64,{self.img_to_base64(target['init_image'])}"}})
                history_content.append({"type": "text", "text": f"Waypoint {i}: Initial view"})

            if 'turn_action' in target:
                history_content.append({"type": "text", "text": f"Action: {target['turn_action']}"})

            if 'dir_image' in target:
                history_content.append({"type": "image_url", "image_url": {
                    "url": f"data:image/png;base64,{self.img_to_base64(target['dir_image'])}"}})
                history_content.append({"type": "text", "text": f"After turn view"})

            if 'description' in target:
                history_content.append({"type": "text", "text": f"Navigate to: {target['description']}"})

        # Current 4 views:
        current_views = []
        view_definitions = [
            {'angle': 0, 'name': 'forward', 'label': 'Current FORWARD view'},
            {'angle': 90, 'name': 'left', 'label': 'View after turning LEFT'},
            {'angle': 180, 'name': 'behind', 'label': 'View after turning BEHIND'},
            {'angle': 270, 'name': 'right', 'label': 'View after turning RIGHT'}
        ]

        for view in view_definitions:
            angle = view['angle']
            frame_idx = angle // 90
            if frame_idx < len(panorama_images):
                rgb_image = panorama_images[frame_idx]['rgb']
                if isinstance(rgb_image, np.ndarray):
                    if rgb_image.dtype != np.uint8:
                        rgb_image = (rgb_image * 255).astype(np.uint8)
                    img = Image.fromarray(rgb_image)
                else:
                    img = rgb_image
                current_views.append({"type": "text", "text": view['label']})
                current_views.append(
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{self.img_to_base64(img)}"}})

        # Backtrack check
        num_waypoints = len([t for t in visited_targets[:-1] if 'description' in t])
        should_consider_backtrack = 1

        # Prompt construction based on whether backtrack or not
        content = [{"type": "text", "text": f"Navigation Task: \"{instruction}\"\n\nNavigation History:"}]
        content.extend(history_content)
        content.append({"type": "text", "text": "\nCurrent 4-directional views:"})
        content.extend(current_views)

        if should_consider_backtrack and num_waypoints > 0:
            waypoint_list = ""
            for i, target in enumerate(visited_targets[:-1]):
                if 'description' in target:
                    waypoint_list += f"  - Waypoint {i}: {target['description']}\n"

            prompt = LA_PROMPT_BACKTRACK.format(
                waypoint_list=waypoint_list,
                todo_list=self._format_todo_for_prompt(),
                expected_landmark=expected_landmark or "none",
                mismatch_recovery_context=(
                    mismatch_recovery_context
                    or "No landmark mismatch has been confirmed."
                ),
                terminal_verification_context=(
                    terminal_verification_context
                    or "No terminal verification is pending."
                ),
            )
        else:
            prompt = LA_PROMPT_NO_BACKTRACK.format(
                todo_list=self._format_todo_for_prompt(),
                expected_landmark=expected_landmark or "none",
                mismatch_recovery_context=(
                    mismatch_recovery_context
                    or "No landmark mismatch has been confirmed."
                ),
                terminal_verification_context=(
                    terminal_verification_context
                    or "No terminal verification is pending."
                ),
            )

        logger.info(prompt)

        content.append({"type": "text", "text": prompt})

        messages = [{"role": "user", "content": content}]

        language_temperature = 0 if mismatch_recovery_context else 0.7
        output_text = self.model.generate(
            messages=messages,
            max_new_tokens=8192,
            temperature=language_temperature,
            use_la=True
        )

        logger.info('LA-response:')
        logger.info(f"{output_text}")
        json_match = re.search(r'\{.*\}', output_text, re.DOTALL)

        # Json parse
        while not json_match:
            output_text = self.model.generate(
                messages=messages,
                max_new_tokens=8192,
                temperature=language_temperature,
                use_la=True
            )
            logger.info('Retried.')
            json_match = re.search(r'\{.*\}', output_text, re.DOTALL)
        if json_match:
            try:
                response_data = json.loads(json_match.group())
            except:
                response_data = {}
            final_todo_index = len(self.todo_list) - 1
            if not terminal_verification_la_commit_is_valid(
                response_data,
                final_todo_index=final_todo_index,
                occupancy_supported=(
                    terminal_verification_occupancy_supported
                ),
            ):
                messages[0]["content"].append(
                    {
                        "type": "text",
                        "text": (
                            TERMINAL_VERIFICATION_LA_COMMIT_CORRECTION
                        ),
                    }
                )
                corrected_text = self.model.generate(
                    messages=messages,
                    max_new_tokens=8192,
                    temperature=language_temperature,
                    use_la=True,
                )
                logger.info(
                    "Retried LA after missing terminal state commit:"
                )
                logger.info("%s", corrected_text)
                corrected_match = re.search(
                    r"\{.*\}",
                    corrected_text,
                    re.DOTALL,
                )
                if corrected_match is not None:
                    corrected_response = json.loads(
                        corrected_match.group()
                    )
                    if terminal_verification_la_commit_is_valid(
                        corrected_response,
                        final_todo_index=final_todo_index,
                        occupancy_supported=True,
                    ):
                        response_data = corrected_response
            todo_commit_correction_requested = False
            if not todo_completion_claim_is_consistent(
                response_data, current_todos=self.todo_list
            ):
                todo_commit_correction_requested = True
                messages[0]["content"].append(
                    {
                        "type": "text",
                        "text": TODO_COMPLETION_COMMIT_CORRECTION,
                    }
                )
                corrected_text = self.model.generate(
                    messages=messages,
                    max_new_tokens=8192,
                    temperature=language_temperature,
                    use_la=True,
                )
                logger.info("Retried LA after missing TODO state commit:")
                logger.info("%s", corrected_text)
                corrected_match = re.search(
                    r"\{.*\}", corrected_text, re.DOTALL
                )
                if corrected_match is not None:
                    try:
                        response_data = json.loads(corrected_match.group())
                    except json.JSONDecodeError:
                        response_data = {}
            proposed_todos, todo_update_rejections, proposal_state_version = (
                self._preview_todo_updates(
                    response_data.get('todo_updates', [])
                )
            )
            route_order_correction = None
            if todo_update_rejections:
                self.route_order_corrections = getattr(
                    self, "route_order_corrections", 0
                ) + 1
            if (
                todo_update_rejections
                and route_order_correction is None
            ):
                earliest_pending_index = next(
                    (
                        index
                        for index, item in enumerate(self.todo_list)
                        if item.get("status") != "completed"
                    ),
                    None,
                )
                earliest_pending = (
                    self.todo_list[earliest_pending_index]["content"]
                    if earliest_pending_index is not None
                    else "the first unresolved route stage"
                )
                messages[0]["content"].append(
                    {
                        "type": "text",
                        "text": (
                            "ROUTE-ORDER CORRECTION: The previous response "
                            "claimed a later route stage before its predecessor "
                            "was completed, so its proposed navigation action "
                            "will not be executed. Re-evaluate the same views "
                            f"and choose an action that advances only TODO "
                            f"[{earliest_pending_index}] '{earliest_pending}'. "
                            "Use BACKTRACK when the current location is already "
                            "beyond or inconsistent with that stage. Return the "
                            "normal JSON response with todo_updates set to []."
                        ),
                    }
                )
                corrected_text = self.model.generate(
                    messages=messages,
                    max_new_tokens=8192,
                    temperature=language_temperature,
                    use_la=True,
                )
                logger.info("Retried LA after route-order rejection:")
                logger.info("%s", corrected_text)
                corrected_match = re.search(
                    r"\{.*\}", corrected_text, re.DOTALL
                )
                if corrected_match is not None:
                    try:
                        response_data = json.loads(corrected_match.group())
                    except json.JSONDecodeError:
                        response_data = {}
                else:
                    response_data = {}
                response_data["todo_updates"] = []
                if not response_data.get("action"):
                    response_data["action"] = (
                        f"backtrack to {num_waypoints - 1}"
                        if num_waypoints > 0
                        else "navigate to forward"
                    )
                route_order_correction = {
                    "triggered": True,
                    "earliest_pending_index": earliest_pending_index,
                    "earliest_pending": earliest_pending,
                    "original_action_suppressed": True,
                }
            if proposal_state_version is None:
                self.todo_list = copy.deepcopy(proposed_todos)
            action = response_data.get('action', 'navigate to forward') or ''
            progress_analysis = response_data.get('progress_analysis', '')
            legacy_reasoning = response_data.get('reasoning', '')
            reasoning_todo = response_data.get('reasoning_todo', legacy_reasoning)
            reasoning = response_data.get('reasoning_action', legacy_reasoning)
            search_region = str(
                response_data.get("search_region", "")
            ).strip()
            landmark_visibility = response_data.get(
                "expected_landmark_visibility", "unknown"
            )
            clarification_landmark_visibility = response_data.get(
                "clarification_landmark_visibility", "unknown"
            )
            action = action.lower()
            if action.startswith('backtrack to'):
                waypoint_id = action.split('backtrack to ')[-1].strip()
                if waypoint_id.startswith('waypoint'):
                    waypoint_id = waypoint_id.split('waypoint')[-1].strip()
                # logger.info('Waypoint:%s', waypoint_id)
                try:
                    waypoint_id = int(waypoint_id)
                    result = {
                        'action': 'BACKTRACK',
                        'waypoint': waypoint_id,
                        'progress_analysis': progress_analysis,
                        'reasoning_todo': reasoning_todo,
                        'reasoning': reasoning,
                        'search_region': search_region,
                        'expected_landmark_visibility': landmark_visibility,
                        'clarification_landmark_visibility': (
                            clarification_landmark_visibility
                        ),
                        'todo_update_rejections': todo_update_rejections,
                        'todo_commit_correction_requested': (
                            todo_commit_correction_requested
                        ),
                        'route_order_correction': route_order_correction,
                        '_task_state_transition': {
                            'expected_state_version': proposal_state_version,
                            'todos': proposed_todos,
                        },
                    }
                    self.latest_output = result
                    return result
                except:
                    pass

            if 'forward' in action:
                direction = 'forward'
            elif 'left' in action:
                direction = 'left'
            elif 'right' in action:
                direction = 'right'
            elif 'behind' in action:
                direction = 'behind'
            else:
                direction = 'forward'

            result = {
                'action': 'NAVIGATE',
                'direction': direction,
                'progress_analysis': progress_analysis,
                'reasoning_todo': reasoning_todo,
                'reasoning': reasoning,
                'search_region': search_region,
                'expected_landmark_visibility': landmark_visibility,
                'clarification_landmark_visibility': (
                    clarification_landmark_visibility
                ),
                'todo_update_rejections': todo_update_rejections,
                'todo_commit_correction_requested': (
                    todo_commit_correction_requested
                ),
                'route_order_correction': route_order_correction,
                '_task_state_transition': {
                    'expected_state_version': proposal_state_version,
                    'todos': proposed_todos,
                },
            }
            self.latest_output = result
            return result

        result = {
            'action': 'NAVIGATE',
            'direction': 'forward',
            'progress_analysis': 'Unable to analyze due to parsing error',
            'reasoning': 'Fallback to forward navigation',
            'expected_landmark_visibility': 'unknown',
            'clarification_landmark_visibility': 'unknown',
        }
        self.latest_output = result
        return result

    def query_atomic_landmark_observation(
        self,
        *,
        rgb_image,
        landmark: str,
        search_region: str,
        heading_sector: str,
    ) -> AtomicLandmarkObservation:
        image = (
            Image.fromarray(rgb_image.astype(np.uint8))
            if isinstance(rgb_image, np.ndarray)
            else rgb_image
        )
        content = [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{self.img_to_base64(image)}"
                },
            },
            {
                "type": "text",
                "text": ATOMIC_LANDMARK_PROMPT.format(
                    landmark=landmark,
                    search_region=search_region,
                    heading_sector=heading_sector,
                ),
            },
        ]
        messages = [{"role": "user", "content": content}]
        tokens = {
            "observed": ("observed", None),
            "not_observed": ("not_observed", None),
            "unknown_not_testable": ("unknown", "not_testable"),
            "unknown_ambiguous": ("unknown", "ambiguous"),
        }
        for attempt in range(2):
            output = self.model.generate(
                messages=messages,
                max_new_tokens=512,
                temperature=0,
            )
            token = str(output).strip().lower()
            if token in tokens:
                visibility, reason = tokens[token]
                source_image_sha256 = hashlib.sha256(
                    np.asarray(image).tobytes()
                ).hexdigest()
                landmark_bbox = None
                if visibility == "observed":
                    grounding_output = self.model.generate(
                        messages=[{
                            "role": "user",
                            "content": [
                                content[0],
                                {
                                    "type": "text",
                                    "text": ATOMIC_LANDMARK_GROUNDING_PROMPT.format(
                                        landmark=landmark
                                    ),
                                },
                            ],
                        }],
                        max_new_tokens=256,
                        temperature=0,
                    )
                    try:
                        landmark_bbox = parse_atomic_landmark_grounding(
                            json.loads(str(grounding_output).strip()),
                            expected_landmark=landmark,
                        )
                    except (
                        AtomicLandmarkObservationError,
                        json.JSONDecodeError,
                        TypeError,
                    ):
                        landmark_bbox = None
                    if landmark_bbox is None:
                        return AtomicLandmarkObservation(
                            visibility="unknown",
                            unknown_reason="ambiguous",
                            reasoning=(
                                "Atomic observed token lacked valid same-frame "
                                "landmark grounding."
                            ),
                            source_image_sha256=source_image_sha256,
                        )
                    width, height = image.size
                    x1, y1, x2, y2 = landmark_bbox.to_tuple()
                    pad_x = (x2 - x1) // 4
                    pad_y = (y2 - y1) // 4
                    if (
                        x1 - pad_x < 0
                        or y1 - pad_y < 0
                        or x2 + pad_x > 1000
                        or y2 + pad_y > 1000
                    ):
                        return AtomicLandmarkObservation(
                            visibility="unknown",
                            unknown_reason="ambiguous",
                            reasoning=(
                                "The required 25%-padded crop extends beyond "
                                "the source frame, so exact landmark identity "
                                "cannot receive positive authority."
                            ),
                            landmark_bbox=landmark_bbox,
                            source_image_sha256=source_image_sha256,
                            positive_verification_status="unknown_ambiguous",
                        )
                    crop_x1 = max(0, x1 - pad_x)
                    crop_y1 = max(0, y1 - pad_y)
                    crop_x2 = min(1000, x2 + pad_x)
                    crop_y2 = min(1000, y2 + pad_y)
                    crop = image.crop((
                        crop_x1 * width // 1000,
                        crop_y1 * height // 1000,
                        max(
                            crop_x1 * width // 1000 + 1,
                            crop_x2 * width // 1000,
                        ),
                        max(
                            crop_y1 * height // 1000 + 1,
                            crop_y2 * height // 1000,
                        ),
                    ))
                    crop_image_sha256 = hashlib.sha256(
                        np.asarray(crop).tobytes()
                    ).hexdigest()
                    marked_image = image.copy()
                    ImageDraw.Draw(marked_image).rectangle(
                        (
                            x1 * width // 1000,
                            y1 * height // 1000,
                            x2 * width // 1000,
                            y2 * height // 1000,
                        ),
                        outline="red",
                        width=5,
                    )
                    verification_output = self.model.generate(
                        messages=[{
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": (
                                        "Full scene. The red rectangle is an "
                                        "untrusted proposed localization:"
                                    ),
                                },
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": (
                                            "data:image/png;base64,"
                                            f"{self.img_to_base64(marked_image)}"
                                        )
                                    },
                                },
                                {
                                    "type": "text",
                                    "text": (
                                        "25%-padded local crop of that proposal:"
                                    ),
                                },
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": (
                                            "data:image/png;base64,"
                                            f"{self.img_to_base64(crop)}"
                                        )
                                    },
                                },
                                {
                                    "type": "text",
                                    "text": (
                                        ATOMIC_LANDMARK_CROP_VERIFICATION_PROMPT
                                        .format(landmark=landmark)
                                    ),
                                },
                            ],
                        }],
                        max_new_tokens=64,
                        temperature=0,
                    )
                    verification_status = str(
                        verification_output
                    ).strip().lower()
                    if verification_status != "confirmed":
                        return AtomicLandmarkObservation(
                            visibility="unknown",
                            unknown_reason="ambiguous",
                            reasoning=(
                                "BBox crop did not independently confirm the "
                                "exact landmark identity."
                            ),
                            landmark_bbox=landmark_bbox,
                            source_image_sha256=source_image_sha256,
                            positive_verification_status=(
                                verification_status
                            ),
                            crop_image_sha256=crop_image_sha256,
                        )
                return AtomicLandmarkObservation(
                    visibility=visibility,
                    unknown_reason=reason,
                    reasoning=f"Atomic classifier returned {token}.",
                    landmark_bbox=landmark_bbox,
                    source_image_sha256=source_image_sha256,
                    positive_semantically_verified=(
                        visibility == "observed"
                    ),
                    positive_verification_status=(
                        "confirmed" if visibility == "observed" else None
                    ),
                    crop_image_sha256=(
                        crop_image_sha256
                        if visibility == "observed" else None
                    ),
                )
            if attempt == 0:
                content.append({
                    "type": "text",
                    "text": (
                        "Invalid atomic token. Return only one of: observed, "
                        "not_observed, unknown_not_testable, unknown_ambiguous."
                    ),
                })
        return AtomicLandmarkObservation(
            visibility="unknown",
            unknown_reason="parse_failure",
            reasoning="Atomic visual response remained invalid after one repair.",
        )

    def query_llm(self,
                  instruction: str,
                  visited_targets: List[Dict[str, str]],
                  rgb_image: np.ndarray,
                  width: int,
                  height: int,
                  current_step: int,
                  progress_analysis: str = None,
                  expected_landmark: str = None,
                  mismatch_recovery_context: str = None,
                  terminal_verification_context: str = None,
                  terminal_verification_requires_navigation: bool = False,
                  terminal_verification_final_todo_completed: bool = True,
                  terminal_evidence_enabled: bool = False):
        if (
            self.decision_replay
            and self.decision_replay.should_replay()
        ):
            replayed = self.decision_replay.take("vision", current_step)
            result = replayed.output
            result["_decision_replay"] = {
                "kind": replayed.kind,
                "source_step": replayed.step,
                "index": self.decision_replay.cursor - 1,
            }
            return result
        try:
            if isinstance(rgb_image, np.ndarray):
                if rgb_image.dtype != np.uint8:
                    rgb_image = (rgb_image * 255).astype(np.uint8)
                img = Image.fromarray(rgb_image)
            else:
                img = rgb_image

            # Build visited targets history string
            visited_targets_str = ""
            # visited_targets
            if len(visited_targets) > 1:
                visited_targets_str = f"\n\nPreviously visited targets:\n"
                for i, target in enumerate(visited_targets[:-1], 0):
                    visited_targets_str += f"{i}. {target['description']} (Step {target['step']})\n"
            else:
                visited_targets_str = "\n\nNo targets visited yet."

            content = [{
                'type': 'text',
                'text': f'You are a robot performing navigation task. Look at this image and help the robot navigate.'
            }]

            img_base64 = self.img_to_base64(img)

            content.append({"type": "image_url", 'image_url': {'url': f"data:image/png;base64,{img_base64}"}})

            progress_info = ""
            if progress_analysis:
                progress_info = f"\nProgress Analysis from Navigation Decision: {progress_analysis}\n"

            prompt = VA_PROMPT.format(instruction=instruction, current_step=current_step,
                                      width=width, height=height,
                                      visited_targets_str=visited_targets_str,
                                      progress_info=progress_info,
                                      expected_landmark=expected_landmark or "none",
                                      mismatch_recovery_context=(
                                          mismatch_recovery_context
                                          or "No landmark mismatch has been confirmed."
                                      ),
                                      terminal_verification_context=(
                                          terminal_verification_context
                                          or "No terminal verification is pending."
                                      ),
                                      bbox_coordinate_instruction=self._bbox_coordinate_instruction(
                                          width, height
                                      ))
            prompt += terminal_evidence_va_suffix(
                terminal_evidence_enabled
            )
            logger.info(prompt)
            content.append({
                "type": "text",
                "text": prompt
            })

            messages = [
                {
                    "role": "user",
                    "content": content
                }
            ]

            output_text = self.model.generate(
                messages=messages,
                max_new_tokens=4096,
                temperature=0
            )
            logger.info('LLM Output:')
            logger.info("%s", output_text)

            # Parse once, then allow exactly one same-frame structural repair.
            json_match = re.search(r'\{.*\}', output_text, re.DOTALL)
            response_data = None
            if json_match is not None:
                try:
                    response_data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    response_data = None
            contract_error = (
                vision_unknown_contract_error(
                    response_data or {}, expected_landmark=expected_landmark
                )
                if response_data is not None
                else "visual response did not contain valid JSON"
            )
            if contract_error is not None:
                messages[0]["content"].append({
                    "type": "text",
                    "text": (
                        f"Your visual response is structurally invalid: {contract_error}. "
                        "Return one corrected JSON object for the same image. "
                        "Do not invent observed or not_observed evidence."
                    ),
                })
                output_text = self.model.generate(
                    messages=messages,
                    max_new_tokens=4096,
                    temperature=0,
                )
                logger.info('Retried VA structural response once:')
                logger.info("%s", output_text)
                json_match = re.search(r'\{.*\}', output_text, re.DOTALL)
                response_data = None
                if json_match is not None:
                    try:
                        response_data = json.loads(json_match.group())
                    except json.JSONDecodeError:
                        response_data = None
                if (
                    response_data is None
                    or vision_unknown_contract_error(
                        response_data, expected_landmark=expected_landmark
                    )
                    is not None
                ):
                    json_match = None

            if json_match:
                terminal_stop_rejection_reason = None
                if not terminal_verification_action_is_valid(
                    response_data.get("action"),
                    terminal_verification_requires_navigation,
                    terminal_verification_final_todo_completed,
                    has_terminal_evidence=isinstance(
                        response_data.get("terminal_evidence"), dict
                    ),
                ):
                    terminal_stop_rejection_reason = (
                        "terminal_verification_requires_navigation"
                        if terminal_verification_requires_navigation
                        else "final_todo_pending"
                    )
                    messages[0]["content"].append(
                        {
                            "type": "text",
                            "text": (
                                TERMINAL_VERIFICATION_NAVIGATE_CORRECTION
                                if terminal_verification_requires_navigation
                                else TERMINAL_VERIFICATION_TODO_CORRECTION
                            ),
                        }
                    )
                    output_text = self.model.generate(
                        messages=messages,
                        max_new_tokens=4096,
                        temperature=0,
                    )
                    logger.info(
                        "Retried VA after evidence-neutral STOP:"
                    )
                    logger.info("%s", output_text)
                    corrected = re.search(
                        r"\{.*\}",
                        output_text,
                        re.DOTALL,
                    )
                    if corrected is None:
                        raise ValueError(
                            "terminal verification correction returned "
                            "no JSON object"
                        )
                    response_data = json.loads(corrected.group())
                    if not terminal_verification_action_is_valid(
                        response_data.get("action"),
                        terminal_verification_requires_navigation,
                        terminal_verification_final_todo_completed,
                        has_terminal_evidence=isinstance(
                            response_data.get("terminal_evidence"), dict
                        ),
                    ):
                        raise ValueError(
                            "terminal verification correction repeated an "
                            "invalid STOP"
                        )

                if terminal_evidence_enabled:
                    contract_error = terminal_stop_payload_contract_error(
                        response_data,
                        image_width=width,
                        image_height=height,
                    )
                    if contract_error == (
                        "STOP target must exactly equal "
                        "terminal_evidence.goal_region_label"
                    ):
                        response_data = canonicalize_terminal_stop_target(
                            response_data
                        )
                        contract_error = terminal_stop_payload_contract_error(
                            response_data,
                            image_width=width,
                            image_height=height,
                        )
                        logger.info(
                            "Canonicalized redundant STOP target from "
                            "terminal_evidence.goal_region_label"
                        )
                    if contract_error is not None:
                        messages[0]["content"].append(
                            {
                                "type": "text",
                                "text": (
                                    "Your STOP payload is invalid: "
                                    f"{contract_error}. Return one corrected "
                                    "JSON decision for the same image. Preserve "
                                    "the intended action only if the corrected "
                                    "payload can satisfy the full Terminal STOP "
                                    "evidence contract."
                                ),
                            }
                        )
                        output_text = self.model.generate(
                            messages=messages,
                            max_new_tokens=4096,
                            temperature=0,
                        )
                        logger.info("Retried VA after invalid STOP payload:")
                        logger.info("%s", output_text)
                        corrected = re.search(
                            r"\{.*\}", output_text, re.DOTALL
                        )
                        if corrected is None:
                            raise ValueError(
                                "terminal STOP payload correction returned "
                                "no JSON object"
                            )
                        response_data = json.loads(corrected.group())
                        repeated_error = terminal_stop_payload_contract_error(
                            response_data,
                            image_width=width,
                            image_height=height,
                        )
                        if repeated_error is not None:
                            raise ValueError(
                                "terminal STOP payload correction remained "
                                f"invalid: {repeated_error}"
                            )

                # Extract action decision
                action_decision = response_data.get('action', 'NAVIGATE').upper()

                # Extract bbox_2d in [x1, y1, x2, y2] format
                bbox_2d = response_data.get('bbox_2d', [width // 4, height // 4, 3 * width // 4,
                                                        3 * height // 4])

                # Ensure we have 4 coordinates
                if len(bbox_2d) >= 4:
                    pixel_bbox, bbox_format = self._bbox_to_pixels(
                        bbox_2d, width, height
                    )
                    x1, y1, x2, y2 = pixel_bbox
                else:
                    # Fallback if bbox_2d is malformed
                    x1, y1, x2, y2 = width // 4, height // 4, 3 * width // 4, 3 * height // 4
                    bbox_format = "fallback_pixels"

                # Convert to x, y, width, height format for internal use
                x = int(x1)
                y = int(y1)
                img_w, img_h = width, height
                width = int(x2 - x1)
                height = int(y2 - y1)

                bbox = {
                    'x': x,
                    'y': y,
                    'width': width,
                    'height': height,
                    'x1': int(x1),
                    'y1': int(y1),
                    'x2': int(x2),
                    'y2': int(y2),
                    'target': response_data.get('target', 'unknown target'),
                    'action': action_decision,
                    'reasoning': response_data.get('reasoning', 'No reasoning provided'),
                    'progress': response_data.get('progress', 'Unknown progress'),
                    'expected_landmark_visibility': response_data.get(
                        'expected_landmark_visibility', 'unknown'
                    ),
                    'expected_landmark_unknown_reason': response_data.get(
                        'expected_landmark_unknown_reason'
                    ),
                    'clarification_landmark_visibility': response_data.get(
                        'clarification_landmark_visibility', 'unknown'
                    ),
                    'terminal_evidence': response_data.get(
                        'terminal_evidence'
                    ),
                    'raw_bbox_2d': bbox_2d,
                    'bbox_format': bbox_format
                }
                if terminal_stop_rejection_reason is not None:
                    bbox["terminal_stop_rejection_reason"] = (
                        terminal_stop_rejection_reason
                    )

                # Ensure bbox is within image bounds
                bbox['x1'] = max(0, min(bbox['x1'], img_w - 1))
                bbox['y1'] = max(0, min(bbox['y1'], img_h - 1))
                bbox['x2'] = max(bbox['x1'] + 1, min(bbox['x2'], img_w))
                bbox['y2'] = max(bbox['y1'] + 1, min(bbox['y2'], img_h))

                # Update x, y, width, height based on bounded coordinates
                bbox['x'] = bbox['x1']
                bbox['y'] = bbox['y1']
                bbox['width'] = bbox['x2'] - bbox['x1']
                bbox['height'] = bbox['y2'] - bbox['y1']
                logger.info(
                    "VA bbox conversion: raw=%s format=%s image=%sx%s pixels=%s",
                    bbox_2d, bbox_format, img_w, img_h,
                    [bbox['x1'], bbox['y1'], bbox['x2'], bbox['y2']]
                )

                # logger.info("Parsed response:", bbox)
                # logger.info(f"BBox 2D format - x1:{bbox['x1']}, y1:{bbox['y1']}, x2:{bbox['x2']}, y2:{bbox['y2']}")
                # logger.info(f"Action: {action_decision}, Target: {bbox['target']}")
                # logger.info(f"Reasoning: {bbox['reasoning']}")
                # logger.info(f"Progress: {bbox['progress']}")

                # Record this target if it's a new navigation target
                if action_decision == 'NAVIGATE' and bbox['target'] != 'unknown target':
                    target_record = {
                        'step': current_step,
                        'description': bbox['target'],
                        'bbox': {
                            'x': bbox['x'],
                            'y': bbox['y'],
                            'width': bbox['width'],
                            'height': bbox['height'],
                            'x1': bbox['x1'],
                            'y1': bbox['y1'],
                            'x2': bbox['x2'],
                            'y2': bbox['y2']
                        },
                        'reasoning': bbox['reasoning']
                    }

                    if visited_targets is not None:
                        visited_targets[-1].update(target_record)
                        # logger.info(f"Added target to history: {bbox['target']}")
                        # logger.info(visited_targets[-1])

                # Save RGB image with bounding box annotation
                self.visualizer._save_rgb_with_bbox(rgb_image, bbox)

                return bbox
            else:
                logger.info("Failed to parse JSON response, using default")

        except Exception as e:
            logger.info(f"Error in query_llm: {e}")

        # Fallback bbox (center of image)
        x1_fallback = width // 4
        y1_fallback = height // 4
        x2_fallback = 3 * width // 4
        y2_fallback = 3 * height // 4

        fallback_bbox = {
            'x': x1_fallback,
            'y': y1_fallback,
            'width': x2_fallback - x1_fallback,
            'height': y2_fallback - y1_fallback,
            'x1': x1_fallback,
            'y1': y1_fallback,
            'x2': x2_fallback,
            'y2': y2_fallback,
            'target': 'fallback target',
            'action': 'NAVIGATE',
            'reasoning': 'Fallback due to parsing error',
            'progress': 'Unknown due to error',
            'expected_landmark_visibility': 'unknown',
            'expected_landmark_unknown_reason': 'parse_failure',
            'clarification_landmark_visibility': 'unknown',
            'vision_parse_repair_exhausted': True,
        }

        self.visualizer._save_rgb_with_bbox(rgb_image, fallback_bbox)

        return fallback_bbox

    def reset(self):
        # self.model.reset_stats()
        self.todo_list = None
        self.latest_output = {}
        self.route_order_corrections = 0



@baseline_registry.register_trainer(name="lavira")
class LaViRA(BaseTrainer):
    pending_terminal_verification_request = _CanonicalTerminalField(
        "verification_request"
    )
    canonical_terminal_goal_region_label = _CanonicalTerminalField(
        "goal_region_label"
    )
    terminal_verification_start_action_count = _CanonicalTerminalField(
        "verification_start_action_count"
    )
    pending_terminal_stop_bbox = _CanonicalTerminalField("stop_bbox")
    pending_terminal_visual_evidence_id = _CanonicalTerminalField(
        "visual_evidence_id"
    )
    pending_terminal_source_image_sha256 = _CanonicalTerminalField(
        "source_image_sha256"
    )

    @property
    def instruction(self):
        store = getattr(self, "task_state_store", None)
        if store is not None and store.initialized:
            return store.state.instruction
        return getattr(self, "_instruction_fallback", "")

    @instruction.setter
    def instruction(self, value):
        store = getattr(self, "task_state_store", None)
        if store is not None and store.initialized:
            if str(value) != store.state.instruction:
                raise RuntimeError(
                    "instruction mutation requires an objective transaction"
                )
            return
        self._instruction_fallback = str(value)

    def __init__(self, config, r2r) -> None:
        super().__init__()
        self.backtrack_steps = 0
        self.r2r = r2r
        self.device = get_device(config.TORCH_GPU_ID)
        if torch.cuda.is_available() and self.device.type == "cuda":
            torch.cuda.set_device(self.device)
        self.config = config
        self.map_args = config.MAP
        self.resolution = config.MAP.MAP_RESOLUTION
        self.width = config.TASK_CONFIG.SIMULATOR.RGB_SENSOR.WIDTH
        self.height = config.TASK_CONFIG.SIMULATOR.RGB_SENSOR.HEIGHT
        self.max_step = config.TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS
        self.map_shape = (config.MAP.MAP_SIZE_CM // self.resolution,
                          config.MAP.MAP_SIZE_CM // self.resolution)

        # 将 numpy 图像转为 PIL 图像把 RGB 图像缩小到语义地图需要的 FRAME_HEIGHT x FRAME_WIDTH
        self.trans = transforms.Compose([transforms.ToPILImage(),
                                         transforms.Resize(
                                             (self.map_args.FRAME_HEIGHT, self.map_args.FRAME_WIDTH),
                                             interpolation=Image.NEAREST)
                                         ])

        #观测/语义相关变量
        self.classes = []
        self.current_episode_id = None
        self.current_detections = None
        self.map_channels = map_channels

        # 地图相关变量
        self.floor = np.zeros(self.map_shape)
        self.one_step_floor = np.zeros(self.map_shape)
        self.frontiers = np.zeros(self.map_shape)
        self.traversable = np.zeros(self.map_shape)
        self.collision_map = np.zeros(self.map_shape)
        self.visited = np.zeros(self.map_shape)

        self.base_classes = copy.deepcopy(base_classes)

        # 可视化：图片保存与实时窗口可以独立开关。
        save_rgb = bool(getattr(config, 'SAVE_RGB', True))
        live_view = bool(getattr(config, 'LIVE_VIEW', True))
        self.visualize = save_rgb or live_view
        self.save_dir = getattr(
            config, 'RGB_SAVE_DIR', 'artifacts/runs/unscoped/images'
        )
        self.visualizer = LaViRAVisualizer(
            None, self.visualize, self.save_dir, self.width, self.height,
            save_images=save_rgb, live_view=live_view
        )

        # 目标与导航历史
        self.visited_targets = []  # List of targets the agent has identified/visited
        self.current_step = 0  # Track current step for navigation decisions
        self.navigation_action_count = 0
        self.navigation_translation_count = 0
        self.recovery_diagnostic_mode = str(
            config.RECOVERY_DIAGNOSTIC.MODE
        ).strip().lower()
        if self.recovery_diagnostic_mode not in {
            "off", "sliding_window_stuck", "goal_progress_lock",
        }:
            raise ValueError("unsupported RECOVERY_DIAGNOSTIC.MODE")

        # Distance thresholds for target management (in map units)
        self.target_reached_threshold = getattr(config, 'TARGET_REACHED_THRESHOLD', 15.0)
        self.collision_replan_threshold = getattr(config, 'COLLISION_REPLAN_THRESHOLD', 3)
        self.agent = VLMReasoningAgent(self.visualizer)
        self.task_state_store = RecoveryExecutionWorkflow()
        self.agent.set_task_state_store(self.task_state_store)
        self.trace_enabled = bool(getattr(getattr(config, "TRACE", None), "ENABLED", False))
        trace_name = getattr(getattr(config, "TRACE", None), "FILENAME", "episode_trace.jsonl")
        self.trace_path = os.path.join(config.TRACE.DIR, trace_name)
        envelope_run_id, envelope_experiment_id = load_run_identity(
            self.trace_path
        )
        gate_mode = str(config.EVIDENCE_GATE.MODE).strip().lower()
        terminal_continuity_enabled = bool(
            getattr(
                config.EVIDENCE_GATE,
                "TERMINAL_CONTINUITY_ENABLED",
                False,
            )
        )
        landmark_conflict_assessor = LandmarkConflictAssessor(
            minimum_observations=(
                self.config.LANDMARK_NOT_OBSERVED.THRESHOLD
            ),
            minimum_sources=(
                self.config.LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES
            ),
            minimum_locations=(
                self.config.LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS
            ),
        )
        gate_runtime = build_evidence_gate_runtime(
            mode=gate_mode,
            terminal_continuity_enabled=terminal_continuity_enabled,
            policy_id=config.EVIDENCE_GATE.POLICY_ID,
            policy_version=config.EVIDENCE_GATE.POLICY_VERSION,
            terminal_continuity_policy_id=(
                config.EVIDENCE_GATE.TERMINAL_CONTINUITY_POLICY_ID
            ),
            terminal_continuity_policy_version=(
                config.EVIDENCE_GATE
                .TERMINAL_CONTINUITY_POLICY_VERSION
            ),
            terminal_max_verifications=(
                config.EVIDENCE_GATE.TERMINAL_MAX_VERIFICATIONS
            ),
            terminal_max_deferrals=(
                config.EVIDENCE_GATE.TERMINAL_MAX_DEFERRALS
            ),
            terminal_benchmark_best_effort=getattr(
                config.EVIDENCE_GATE,
                "TERMINAL_BENCHMARK_BEST_EFFORT",
                False,
            ),
            conflict_assessor=landmark_conflict_assessor,
        )
        gate_policy = gate_runtime.gate_policy
        self.terminal_stop_workflow = (
            gate_runtime.terminal_stop_workflow
        )
        terminal_stop_enabled = (
            self.terminal_stop_workflow is not None
        )
        self.evidence_envelope_builder = EvidenceEnvelopeBuilder(
            run_id=envelope_run_id,
            experiment_id=envelope_experiment_id,
            gate_policy=gate_policy,
            conflict_aggregator=LandmarkConflictEvidenceAggregator(
                landmark_conflict_assessor
            ),
            terminal_continuity_enabled=terminal_continuity_enabled,
        )
        self.evidence_decision_workflow = EvidenceDecisionWorkflow(
            builder=self.evidence_envelope_builder,
            terminal_stop_workflow=self.terminal_stop_workflow,
        )
        self.terminal_perception_parser = None
        self.terminal_verification_workflow = None
        self.pending_terminal_verification_request = None
        self.canonical_terminal_goal_region_label = None
        self.terminal_verification_start_action_count = None
        self.pending_terminal_stop_bbox = None
        self.pending_terminal_visual_evidence_id = None
        self.pending_terminal_source_image_sha256 = None
        if terminal_stop_enabled:
            self.terminal_perception_parser = TerminalPerceptionParser()
            self.terminal_verification_workflow = (
                TerminalVerificationWorkflow(
                    builder=self.evidence_envelope_builder,
                    depth_sampler=GoalRegionDepthSampler(),
                )
            )
        self.landmark_not_observed_detector = None
        self.landmark_relevance_landmark = None
        self.landmark_not_observed = False
        self.landmark_mismatch_verification_workflow = None
        self.landmark_mismatch_opportunity_recorded = False
        self.forced_eligibility_negative_recorded = False
        self.landmark_mismatch_verification_signature = None
        self.landmark_mismatch_recovery = None
        self.dialogue_recovery = None
        self.interaction_policy = LandmarkInteractionPolicy()
        self.decision_replay = load_decision_replay(
            enabled=self.config.DECISION_REPLAY.ENABLED,
            trace_path=self.config.DECISION_REPLAY.TRACE_PATH,
            mode=self.config.DECISION_REPLAY.MODE,
            strict_steps=self.config.DECISION_REPLAY.STRICT_STEPS,
        )
        self.agent.set_decision_replay(self.decision_replay)


    @staticmethod
    def _trace_value(value):
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, np.generic):
            return value.item()
        if isinstance(value, Tensor):
            return value.detach().cpu().tolist()
        if isinstance(value, (list, tuple)):
            return [LaViRA._trace_value(item) for item in value]
        if isinstance(value, Mapping):
            return {str(key): LaViRA._trace_value(item) for key, item in value.items()}
        return value

    def _trace(self, event, **payload):
        if not self.trace_enabled:
            return
        record = {
            "time": time.time(), "event": event,
            "episode_id": str(self.current_episode_id) if self.current_episode_id is not None else None,
            "step": int(self.current_step),
        }
        record.update(self._trace_value(payload))
        os.makedirs(os.path.dirname(self.trace_path), exist_ok=True)
        with open(self.trace_path, "a", encoding="utf-8") as trace_file:
            trace_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        logger.info(f"TRACE {event}: {payload}")

    @staticmethod
    def _expected_environment_outcome(action):
        action = int(action)
        if action == int(HabitatSimActions.STOP):
            return "episode_terminal"
        if action == int(HabitatSimActions.MOVE_FORWARD):
            return "translation_or_blockage_observed"
        if action in {
            int(HabitatSimActions.TURN_LEFT),
            int(HabitatSimActions.TURN_RIGHT),
        }:
            return "heading_change_observed"
        return "environment_response_observed"

    def _prepare_environment_command(self, action):
        command = self.task_state_store.prepare_command(
            action=int(action),
            expected_outcome=self._expected_environment_outcome(action),
        )
        self._trace("canonical_command_prepared", command=command.to_dict())
        return command

    def _execute_environment_actions(self, actions, prepared_command=None):
        """The only L3 boundary allowed to dispatch Habitat actions."""
        action_values = {
            int(item["action"])
            for item in actions
            if isinstance(item, dict) and "action" in item
        }
        if len(action_values) != 1 or not actions:
            raise ValueError(
                "one canonical command requires one shared environment action"
            )
        action = action_values.pop()
        command = prepared_command or self._prepare_environment_command(action)
        if command.action != action:
            raise RuntimeError("prepared command action does not match dispatch")
        def normalize_outcome(outputs):
            first_observation, _, first_done, _ = outputs[0]
            sensor_pose = first_observation.get("sensor_pose")
            observations = {"done": bool(first_done)}
            if sensor_pose is not None:
                pose_values = tuple(float(value) for value in sensor_pose)
                observations["sensor_pose"] = pose_values
                if action == int(HabitatSimActions.MOVE_FORWARD):
                    translated = self.task_state_store.translation_observed(
                        pose_values
                    )
                    if translated is not None:
                        observations["translated"] = translated
                        observations["blocked"] = not translated
            return {
                "status": (
                    "mismatched"
                    if action == int(HabitatSimActions.STOP) and not first_done
                    else "matched"
                ),
                "observations": observations,
            }

        outputs = self.task_state_store.execute_action(
            command,
            lambda _action: self.envs.step(actions),
            normalize_outcome=normalize_outcome,
        )
        state = self.task_state_store.state
        self._trace(
            "canonical_action_outcome_recorded",
            command=command.to_dict(),
            outcome=state.last_outcome.to_dict(),
            state_version=state.state_version,
            progress_status=state.progress_status,
        )
        return outputs

    def _observe_high_level_decision(
        self,
        decision,
        decision_kind,
        *,
        belief_suffix=None,
        return_envelope=False,
        decision_context=None,
    ):
        active_patches = ()
        if getattr(self, "dialogue_recovery", None):
            active_patches = tuple(
                asdict(turn.instruction_patch)
                for turn in self.dialogue_recovery.turns
                if turn.fact_status != "rolled_back"
            )
        belief_id = f"belief:{self.current_episode_id}:{self.current_step}"
        if belief_suffix:
            belief_id = f"{belief_id}:{belief_suffix}"
        elif getattr(self, "terminal_stop_workflow", None) is not None:
            belief_id = (
                f"{belief_id}:terminal:"
                f"{self.evidence_envelope_builder.sequence}"
            )
        evidence_decision_workflow = getattr(
            self, "evidence_decision_workflow", None
        )
        if evidence_decision_workflow is None:
            evidence_decision_workflow = EvidenceDecisionWorkflow(
                builder=self.evidence_envelope_builder,
                terminal_stop_workflow=getattr(
                    self, "terminal_stop_workflow", None
                ),
            )
            self.evidence_decision_workflow = evidence_decision_workflow
        observed, envelope = evidence_decision_workflow.observe(
            decision=decision,
            decision_kind=decision_kind,
            episode_id=str(self.current_episode_id),
            step=int(self.current_step),
            belief_id=belief_id,
            original_instruction=getattr(
                self,
                "original_instruction",
                getattr(
                    self,
                    "instruction",
                    "not_available_at_adapter_boundary",
                ),
            ),
            active_instruction_patches=active_patches,
            decision_context=decision_context,
        )
        transition = observed.get("_task_state_transition")
        if isinstance(transition, dict):
            transition["proposal_id"] = envelope.proposal.proposal_id
            transition["expected_outcome"] = copy.deepcopy(
                envelope.proposal.expected_outcome
            )
            progress_evidence = (
                self.evidence_envelope_builder
                .record_todo_progress_evidence(
                    state=self.task_state_store.state,
                    proposed_todos=transition.get("todos", ()),
                    previous_planning_todos=(
                        self.task_state_store.planning_todo_list()
                    ),
                    proposal_id=envelope.proposal.proposal_id,
                    step=int(self.current_step),
                )
            )
            if progress_evidence is not None:
                self._trace(
                    "evidence_item_recorded",
                    evidence_item=progress_evidence.to_dict(),
                )
            transition["evidence_ids"] = tuple(dict.fromkeys((
                *self.task_state_store.state.todo_evidence_ids,
                *envelope.proposal.evidence_ids,
                *(
                    (progress_evidence.evidence_id,)
                    if progress_evidence is not None
                    else ()
                ),
            )))
        for item in (
            self.evidence_envelope_builder
            .drain_terminal_continuity_evidence()
        ):
            self._trace(
                "evidence_item_recorded",
                evidence_item=item.to_dict(),
            )
        self._trace_finalized_outcomes()
        belief = self.evidence_envelope_builder.belief_store.get(
            envelope.belief_ref
        )
        self._trace(
            "belief_snapshot_recorded",
            belief_snapshot=belief.to_dict(),
        )
        self._trace(
            "evidence_envelope_observed",
            envelope=envelope.to_dict(),
        )
        self._trace(
            "evidence_selection_audit",
            proposal_id=envelope.proposal.proposal_id,
            audit=(
                self.evidence_envelope_builder
                .evidence_selection_audit_for(
                    envelope.proposal.proposal_id
                )
                .to_dict()
            ),
        )
        self._latest_action_proposal_id = (
            envelope.proposal.proposal_id
        )
        if envelope.gate_result.mode == GateMode.SHADOW:
            recommendation_matches_actual = (
                self._shadow_recommendation_matches_actual(
                    envelope.proposal,
                    envelope.gate_result.decision,
                )
            )
            self._trace(
                "shadow_gate_recommendation",
                proposal_id=envelope.proposal.proposal_id,
                actual_action=envelope.proposal.action,
                recommendation=envelope.gate_result.decision.value,
                decision_kind=envelope.proposal.decision_kind.value,
                recommendation_matches_actual=(
                    recommendation_matches_actual
                ),
                would_intervene=not recommendation_matches_actual,
                recommendation_applied=(
                    envelope.gate_result.recommendation_applied
                ),
                support_status=(
                    envelope.gate_result.support_status.value
                ),
                reason_codes=envelope.gate_result.reason_codes,
                missing_evidence=(
                    envelope.gate_result.missing_evidence
                ),
                conflicting_evidence_ids=(
                    envelope.gate_result.conflicting_evidence_ids
                ),
                mode=envelope.gate_result.mode.value,
                policy_id=envelope.gate_result.policy_id,
                policy_version=envelope.gate_result.policy_version,
            )
        elif envelope.gate_result.mode == GateMode.ENFORCED:
            self._trace(
                "enforced_gate_disposition",
                proposal_id=envelope.proposal.proposal_id,
                decision_kind=envelope.proposal.decision_kind.value,
                candidate_action=envelope.proposal.action,
                gate_decision=envelope.gate_result.decision.value,
                recommendation_applied=(
                    envelope.gate_result.recommendation_applied
                ),
                execution=envelope.execution.to_dict(),
                support_status=(
                    envelope.gate_result.support_status.value
                ),
                reason_codes=envelope.gate_result.reason_codes,
                mode=envelope.gate_result.mode.value,
                policy_id=envelope.gate_result.policy_id,
                policy_version=envelope.gate_result.policy_version,
            )
            if (
                envelope.execution.disposition
                == ExecutionDisposition.NOT_EVALUATED
            ):
                self.selective_enforcement_run_rejected = True
                self._trace(
                    "selective_enforcement_run_rejected",
                    proposal_id=envelope.proposal.proposal_id,
                    decision_kind=(
                        envelope.proposal.decision_kind.value
                    ),
                    reason_codes=envelope.execution.reason_codes,
                )
        if return_envelope:
            return observed, envelope
        return observed

    @staticmethod
    def _candidate_executes(envelope):
        if envelope.gate_result.mode != GateMode.ENFORCED:
            return True
        return (
            envelope.execution.disposition
            == ExecutionDisposition.EXECUTED
        )

    @staticmethod
    def _shadow_recommendation_matches_actual(
        proposal,
        recommendation,
    ):
        if (
            proposal.decision_kind == DecisionKind.RECOVERY_ACTION
            and proposal.action.upper()
            == "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
        ):
            return recommendation == GateDecision.SUSPICIOUS
        if (
            proposal.decision_kind == DecisionKind.INTERACTION_ACTION
            and proposal.action.upper()
            == "REQUEST_HUMAN_CLARIFICATION"
        ):
            return recommendation == GateDecision.ASK
        if (
            proposal.decision_kind == DecisionKind.INTERACTION_ACTION
            and proposal.action.upper()
            == "SKIP_HUMAN_CLARIFICATION"
        ):
            return recommendation == GateDecision.ALLOW
        return recommendation == GateDecision.ALLOW

    def _trace_finalized_outcomes(self):
        for outcome in (
            self.evidence_envelope_builder.drain_finalized_outcomes()
        ):
            self._trace(
                "outcome_observation_recorded",
                outcome_observation=outcome.to_dict(),
            )
        for envelope in (
            self.evidence_envelope_builder.drain_finalized_envelopes()
        ):
            self._trace(
                "evidence_envelope_finalized",
                envelope=envelope.to_dict(),
            )

    def _record_landmark_observation(
        self,
        visibility,
        source,
        location_id,
        relevant,
        *,
        positive_grounded=False,
        positive_grounding=None,
        authorized_observation=None,
    ):
        if not self.landmark_not_observed_detector:
            return None
        if relevant and not self.landmark_mismatch_opportunity_recorded:
            self.landmark_mismatch_opportunity_recorded = True
            self._trace(
                "landmark_mismatch_opportunity",
                landmark=self.landmark_not_observed_detector.landmark,
                source=source,
                location_id=str(location_id),
            )
        observation = authorized_observation
        if observation is None:
            observation = self.landmark_not_observed_detector.observe(
                visibility if relevant else "unknown",
                source=source,
                location_id=location_id,
                positive_grounded=(
                    bool(positive_grounded) if relevant else False
                ),
                positive_grounding=(
                    positive_grounding if relevant else None
                ),
            )
            evidence_item = (
                self.evidence_envelope_builder.record_landmark_observation(
                    observation=observation,
                    episode_id=str(self.current_episode_id),
                    step=int(self.current_step),
                    relevant=bool(relevant),
                    canonical_binding={
                        "visual_coverage_id": (
                            self.task_state_store.state.visual_coverage_id
                        ),
                        "objective_id": self.task_state_store.state.objective_id,
                        "route_version": self.task_state_store.state.route_version,
                        "spatial_revision": self.task_state_store.state.spatial_revision,
                    },
                )
            )
        else:
            evidence_item = None
        self.landmark_not_observed = observation.episode_detected
        metadata = observation.trace_metadata()
        self._trace(
            "landmark_observation",
            relevant=relevant,
            **metadata,
        )
        if evidence_item is not None:
            self._trace(
                "evidence_item_recorded",
                evidence_item=evidence_item.to_dict(),
            )
        aggregated_items = (
            self.evidence_envelope_builder.drain_aggregated_evidence()
        )
        for aggregate in aggregated_items:
            self._trace(
                "evidence_item_recorded",
                evidence_item=aggregate.to_dict(),
            )
            self._trace(
                "landmark_conflict_quorum_recorded",
                evidence_id=aggregate.evidence_id,
                atomic_evidence_ids=(
                    aggregate.provenance["atomic_evidence_ids"]
                ),
                observation=aggregate.observation,
            )
        for hypothesis, transition in (
            self.evidence_envelope_builder
            .drain_aggregate_hypothesis_transitions()
        ):
            self._trace(
                "hypothesis_transition_recorded",
                hypothesis=hypothesis.to_dict(),
                transition=transition.to_dict(),
            )
        conflict_recovery = observation.newly_conflicting
        retry_recovery = (
            not observation.newly_detected
            and not conflict_recovery
            and self.task_state_store.recovery_evidence_is_actionable(
                episode_detected=observation.episode_detected,
                evidence_count=observation.negative_evidence_count,
            )
        )
        if observation.newly_detected or conflict_recovery or retry_recovery:
            trigger_event = (
                "landmark_evidence_conflict_detected"
                if conflict_recovery
                else "landmark_not_observed"
            )
            self._trace(
                trigger_event,
                relevant=relevant,
                retry=bool(retry_recovery),
                conflict_id=(
                    f"landmark-conflict:{observation.landmark}"
                    if conflict_recovery
                    else None
                ),
                **metadata,
            )
            if self.landmark_mismatch_recovery:
                aggregate_evidence_id = (
                    self.evidence_envelope_builder
                    .landmark_conflict_aggregate_id(
                        episode_id=str(self.current_episode_id),
                        landmark=observation.landmark,
                    )
                )
                interaction_trigger = (
                    "belief_gate"
                    if aggregate_evidence_id
                    and "landmark_belief_mismatch" in aggregate_evidence_id
                    else "mismatch_quorum"
                )
                recovery_attempt_ready = (
                    self.task_state_store.register_recovery_evidence(
                        evidence_count=observation.negative_evidence_count,
                        aggregate_evidence_id=aggregate_evidence_id,
                        hypothesis_id=(
                            f"hypothesis:{aggregate_evidence_id}"
                            if aggregate_evidence_id is not None
                            else None
                        ),
                    )
                )
                recovery_decision = {
                    "action": (
                        "ACTIVATE_INSTRUCTION_MISMATCH_RECOVERY"
                    ),
                    "landmark": observation.landmark,
                    "source": observation.source,
                    "location_id": observation.location_id,
                    "negative_evidence_count": (
                        observation.negative_evidence_count
                    ),
                    "aggregate_evidence_id": aggregate_evidence_id,
                }
                recovery_decision, recovery_envelope = (
                    self._observe_high_level_decision(
                        recovery_decision,
                        DecisionKind.RECOVERY_ACTION,
                        belief_suffix="recovery_activation",
                        return_envelope=True,
                    )
                )
                recovery_proposal_id = (
                    recovery_envelope.proposal.proposal_id
                )
                self._trace(
                    "recovery_action_decision",
                    decision=recovery_decision,
                    proposal_id=recovery_proposal_id,
                )
                activated = False
                if recovery_attempt_ready:
                    candidate_executes = self._candidate_executes(
                        recovery_envelope
                    )
                    activated = self.task_state_store.execute_recovery_activation(
                        recovery_proposal_id,
                        lambda: (
                            self.landmark_mismatch_recovery.activate(
                                source=observation.source,
                                location_id=observation.location_id,
                                negative_evidence_count=(
                                    observation.negative_evidence_count
                                ),
                                conflicting=observation.conflicting,
                            )
                            if candidate_executes
                            else False
                        ),
                    )
                if activated:
                    self._trace(
                        "landmark_mismatch_recovery_activated",
                        proposal_id=recovery_proposal_id,
                        applies_from="next_model_decision",
                        **self.landmark_mismatch_recovery.activation.trace_metadata(),
                    )
                self.evidence_envelope_builder.finalize_action_outcome(
                    episode_id=str(self.current_episode_id),
                    proposal_id=recovery_proposal_id,
                    end_step=int(self.current_step),
                    observations={
                        "boundary": "recovery_activation",
                        "activated": bool(activated),
                    },
                    outcome_status=(
                        OutcomeStatus.MATCHED
                        if activated
                        else OutcomeStatus.VIOLATED
                    ),
                )
                self._trace_finalized_outcomes()
            else:
                activated = False
            if activated:
                if self.dialogue_recovery:
                    assessment, query_gate = (
                        self.interaction_policy.assess(
                            landmark=observation.landmark,
                            negative_evidence_count=(
                                observation.negative_evidence_count
                            ),
                            source_count=len(
                                observation.negative_sources
                            ),
                            location_count=len(
                                observation.negative_locations
                            ),
                            conflicting=observation.conflicting,
                        )
                    )
                    self._trace(
                        "autonomous_recovery_assessed",
                        **assessment.trace_metadata(),
                    )
                    self._trace(
                        "interaction_query_selected",
                        **query_gate.trace_metadata(),
                    )
                    question_index = (
                        len(self.dialogue_recovery.turns) + 1
                    )
                    question = (
                        self.dialogue_recovery.prepare_question()
                    )
                    request_approved = (
                        query_gate.approved and question is not None
                    )
                    interaction_decision = {
                        "action": (
                            "REQUEST_HUMAN_CLARIFICATION"
                            if request_approved
                            else "SKIP_HUMAN_CLARIFICATION"
                        ),
                        "question_index": question_index,
                        "question": question,
                        "landmark": observation.landmark,
                        "aggregate_evidence_id": (
                            aggregate_evidence_id
                        ),
                        "necessary": query_gate.necessary,
                        "answerable": query_gate.answerable,
                        "grounded": query_gate.grounded,
                        "useful_for_execution": (
                            query_gate.useful_for_execution
                        ),
                        "information_source": (
                            query_gate.information_source
                        ),
                        "distinguishes_hypotheses": (
                            query_gate.distinguishes_hypotheses
                        ),
                        "question_budget_remaining": (
                            self.dialogue_recovery.question_budget_remaining
                        ),
                    }
                    (
                        interaction_decision,
                        interaction_envelope,
                    ) = (
                        self._observe_high_level_decision(
                            interaction_decision,
                            DecisionKind.INTERACTION_ACTION,
                            belief_suffix=(
                                f"interaction_query:{question_index}"
                            ),
                            return_envelope=True,
                        )
                    )
                    interaction_proposal_id = (
                        interaction_envelope.proposal.proposal_id
                    )
                    request_approved = (
                        request_approved
                        and self._candidate_executes(
                            interaction_envelope
                        )
                    )
                    self._trace(
                        "interaction_action_decision",
                        decision=interaction_decision,
                        proposal_id=interaction_proposal_id,
                    )
                    if request_approved:
                        self._trace_dialogue_request(
                            question_index=question_index,
                            question=question,
                            trigger=interaction_trigger,
                            proposal_id=interaction_proposal_id,
                        )
                    turn = self.task_state_store.consume_recovery_answer(
                        (interaction_proposal_id,),
                        lambda: (
                            self.dialogue_recovery
                            .answer_prepared_question(question)
                            if request_approved
                            else None
                        ),
                    )
                    if turn is not None:
                        self._apply_confirmed_instruction_patch(turn)
                        self.dialogue_recovery.start_execution(
                            getattr(self, "current_step", 0)
                        )
                        self._trace_dialogue_turn(
                            turn,
                            trigger=interaction_trigger,
                            request_already_traced=True,
                            proposal_id=interaction_proposal_id,
                        )
                    else:
                        self.evidence_envelope_builder.finalize_action_outcome(
                            episode_id=str(self.current_episode_id),
                            proposal_id=interaction_proposal_id,
                            end_step=int(self.current_step),
                            observations={
                                "boundary": (
                                    "human_clarification_unavailable"
                                    if request_approved
                                    else "interaction_skipped"
                                ),
                                "question_index": question_index,
                            },
                            outcome_status=(
                                OutcomeStatus.VIOLATED
                                if request_approved
                                else OutcomeStatus.MATCHED
                            ),
                        )
                        self._trace_finalized_outcomes()
                else:
                    self.task_state_store.consume_recovery_answer(
                        (), lambda: None
                    )
                if (
                    self.decision_replay
                    and self.decision_replay.disable_after_recovery()
                ):
                    self._trace(
                        "decision_replay_disabled",
                        **self.decision_replay.trace_metadata(),
                    )
        if observation.newly_cleared and not observation.conflicting:
            self._trace(
                "landmark_observed_confirmed",
                relevant=relevant,
                **metadata,
            )
        verification_workflow = (
            self.landmark_mismatch_verification_workflow
        )
        directive = (
            verification_workflow.pending_directive()
            if verification_workflow is not None
            else None
        )
        if directive is None:
            self.landmark_mismatch_verification_signature = None
        if (
            directive is not None
            and directive.signature
            != self.landmark_mismatch_verification_signature
        ):
            self.landmark_mismatch_verification_signature = (
                directive.signature
            )
            self._trace(
                "landmark_mismatch_verification_requested",
                reason_code=directive.reason_code,
                missing_observations=directive.missing_observations,
                missing_sources=directive.missing_sources,
                missing_locations=directive.missing_locations,
            )
        return observation

    def _landmark_observation_is_relevant(self):
        return (
            self.landmark_not_observed_detector is not None
            and landmark_observation_is_relevant(
                self.agent.todo_list,
                self.landmark_relevance_landmark,
            )
        )

    def _route_landmark_is_expected(self):
        """Keep route semantics independent of visual-search lifecycle."""
        task_state_store = getattr(self, "task_state_store", None)
        todos = (
            task_state_store.state.todo_list()
            if task_state_store is not None and task_state_store.initialized
            else self.agent.todo_list
        )
        return (
            self.landmark_not_observed_detector is not None
            and landmark_observation_is_relevant(
                todos,
                self.landmark_relevance_landmark,
                require_immediate_predecessor=True,
                allow_completed_target=True,
            )
        )

    def _atomic_visual_is_relevant(self):
        """Active visual search starts only at the final landmark frontier."""
        task_state_store = getattr(self, "task_state_store", None)
        coverage_closed = (
            task_state_store is not None
            and task_state_store.initialized
            and task_state_store.state.visual_coverage_disposition
            in {"sufficient", "exhausted"}
        )
        return (
            self._route_landmark_is_expected()
            and not coverage_closed
        )

    def _vision_landmark_observation_is_grounded(self, decision):
        detector = self.landmark_not_observed_detector
        if detector is None:
            return False
        if (
            str(decision.get("expected_landmark_visibility", "")).lower()
            != "observed"
        ):
            return False
        landmark = detector.landmark.strip().lower()
        target = str(decision.get("target", "")).strip().lower()
        try:
            width = float(decision.get("width", 0))
            height = float(decision.get("height", 0))
        except (TypeError, ValueError):
            return False
        return (
            landmark in target
            and width > 0
            and height > 0
        )

    def _record_vision_observation_quality(self, decision, *, relevant):
        tracker = getattr(
            self, "vision_observation_quality_tracker", None
        )
        if not relevant or tracker is None:
            return None
        quality = tracker.observe(decision)
        self._trace(
            "vision_landmark_observation_quality",
            **quality.trace_metadata(),
        )
        if quality.newly_source_unavailable:
            self._trace(
                "visual_source_unavailable",
                reason=quality.unknown_reason,
                consecutive_indeterminate=(
                    quality.consecutive_indeterminate
                ),
            )
        return quality

    def _recovery_prompt_context(self):
        contexts = []
        visual_coverage_closed = bool(
            self.task_state_store.initialized
            and self.task_state_store.state.visual_coverage_disposition
            in {"sufficient", "exhausted"}
        )
        if self.landmark_mismatch_recovery:
            contexts.append(
                self.landmark_mismatch_recovery.prompt_context()
            )
        if self.dialogue_recovery:
            contexts.append(self.dialogue_recovery.prompt_context())
        if self.landmark_mismatch_verification_workflow:
            directive = (
                self.landmark_mismatch_verification_workflow
                .pending_directive()
            )
            if directive is not None and not visual_coverage_closed:
                contexts.append(directive.prompt_context)
        quality_tracker = getattr(
            self, "vision_observation_quality_tracker", None
        )
        if quality_tracker is not None:
            quality_context = quality_tracker.prompt_context()
            if quality_context is not None and not visual_coverage_closed:
                contexts.append(quality_context)
        if (
            self.task_state_store.initialized
            and self.task_state_store.state.visual_coverage_pending_request
            is not None
        ):
            request = thaw_value(
                self.task_state_store.state.visual_coverage_pending_request
            )
            if request.get("kind") == "local_next_best_view":
                contexts.append(
                    "Bounded visual reobservation: choose one nearby ordinary "
                    f"navigation target inside the existing Language Action search "
                    f"region '{request.get('search_region')}'. The target should "
                    "yield a materially different view, must not change the semantic "
                    "route, and this is the only extra observation position allowed."
                )
        return "\n\n".join(contexts) if contexts else None

    def _defer_terminal_for_active_visual_discriminator(
        self, *, proposal_id, trace_event
    ):
        """Keep a bounded canonical visual check ahead of termination."""
        if not self.task_state_store.initialized:
            return False
        state = self.task_state_store.state
        request = state.visual_coverage_pending_request
        if (
            state.visual_coverage_disposition != "gathering"
            or request is None
            or request.get("kind")
            not in {"reuse_panorama", "local_next_best_view"}
        ):
            return False
        self.pending_terminal_verification_request = None
        self.canonical_terminal_goal_region_label = None
        self.terminal_verification_start_action_count = None
        self.pending_terminal_stop_bbox = None
        self.pending_terminal_visual_evidence_id = None
        self.pending_terminal_source_image_sha256 = None
        self.terminal_stop_workflow.reset_episode(
            str(self.current_episode_id)
        )
        self._trace(
            trace_event,
            proposal_id=proposal_id,
            request_kind=request.get("kind"),
            deferred_attempts=int(request.get("deferred_attempts", 0)),
        )
        return True

    def _atomic_visual_search_region(self):
        landmark = str(self.landmark_relevance_landmark or "").lower()
        todos = self.agent.todo_list or []
        for index, item in enumerate(todos):
            if landmark and landmark in str(item.get("content", "")).lower():
                for prerequisite in reversed(todos[:index]):
                    if prerequisite.get("status") == "completed":
                        return str(prerequisite.get("content", "")).strip()
                return str(item.get("content", "")).strip()
        return str(self.instruction)

    def _run_atomic_target_selection_verification(self, *, agent_map):
        """Close the VA-before-atomic terminal bypass using the latest panorama."""
        enabled = bool(self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED)
        visual_search_active = self._atomic_visual_is_relevant()
        if not enabled or not visual_search_active or not self.visited_targets:
            task_state_store = getattr(self, "task_state_store", None)
            self._trace(
                "atomic_target_selection_skipped",
                enabled=enabled,
                visual_search_active=visual_search_active,
                coverage_disposition=(
                    task_state_store.state.visual_coverage_disposition
                    if task_state_store is not None
                    and task_state_store.initialized
                    else None
                ),
                visited_target_count=len(self.visited_targets),
            )
            return None
        waypoint_id = len(self.visited_targets) - 1
        waypoint = self.visited_targets[waypoint_id]
        return self._run_atomic_panorama_verification(
            waypoint.get("panorama_frames") or (),
            waypoint_id=waypoint_id,
            agent_map=agent_map,
            search_region=waypoint.get("search_region"),
        )

    def _run_atomic_panorama_verification(
        self, panorama_frames, *, waypoint_id, agent_map, search_region=None
    ):
        if not self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED:
            return None
        detector = self.landmark_not_observed_detector
        if detector is None or not self._atomic_visual_is_relevant():
            return None
        state = self.task_state_store.state
        search_region = (
            str(search_region or "").strip()
            or self._atomic_visual_search_region()
        )
        if (
            state.visual_coverage_objective_id != state.objective_id
            or state.visual_coverage_landmark != detector.landmark
        ):
            self.visual_reobservation_workflow.start(
                detector.landmark, search_region
            )
        elif state.visual_coverage_disposition in {"sufficient", "exhausted"}:
            return None
        bucket_cells = max(
            1, int(self.config.ATOMIC_VISUAL_VERIFICATION.POSITION_BUCKET_CELLS)
        )
        position_bucket = (
            int(agent_map[0]) // bucket_cells,
            int(agent_map[1]) // bucket_cells,
        )
        if not self.visual_reobservation_workflow.accept_pending_position(
            position_bucket=position_bucket
        ):
            pending_request = (
                self.task_state_store.state.visual_coverage_pending_request
            )
            if not pending_request.get("navigation_attempted", False):
                self._trace(
                    "visual_reobservation_awaiting_navigation_dispatch",
                    position_bucket=position_bucket,
                    deferred_attempts=int(
                        pending_request.get("deferred_attempts", 0)
                    ),
                )
                return None
            deferred_attempts, exhausted = (
                self.visual_reobservation_workflow.defer_pending_position()
            )
            self._trace(
                "visual_reobservation_deferred",
                reason="new_position_not_reached",
                position_bucket=position_bucket,
                deferred_attempts=deferred_attempts,
                max_deferred_attempts=(
                    self.visual_reobservation_workflow
                    .MAX_PENDING_POSITION_DEFERRALS
                ),
            )
            if exhausted:
                self._trace(
                    "visual_source_unavailable",
                    reason="next_best_view_not_reached",
                )
                self._assess_bounded_landmark_beliefs()
            return None
        headings = ("forward", "left", "behind", "right")
        determinate_observations = []
        for heading, frame in zip(headings, panorama_frames):
            observation = self.agent.query_atomic_landmark_observation(
                rgb_image=frame["rgb"],
                landmark=detector.landmark,
                search_region=search_region,
                heading_sector=heading,
            )
            if (
                observation.visibility == "observed"
                and not observation.positive_grounded
            ):
                observation = AtomicLandmarkObservation(
                    visibility="unknown",
                    unknown_reason="ambiguous",
                    reasoning=(
                        "Token-only observed claim has no evidence authority."
                    ),
                    source_image_sha256=observation.source_image_sha256,
                )
            frame_id = hashlib.sha256(
                np.asarray(frame["rgb"]).tobytes()
            ).hexdigest()
            self.visual_reobservation_workflow.record_observation(
                position_bucket=position_bucket,
                heading_sector=heading,
                spatial_revision=self.task_state_store.state.spatial_revision,
                visibility=observation.visibility,
                unknown_reason=observation.unknown_reason,
                frame_id=frame_id,
            )
            self._trace(
                "atomic_landmark_observation",
                landmark=detector.landmark,
                search_region=search_region,
                waypoint_id=waypoint_id,
                position_bucket=position_bucket,
                heading_sector=heading,
                visibility=observation.visibility,
                unknown_reason=observation.unknown_reason,
                reasoning=observation.reasoning,
                positive_grounded=observation.positive_grounded,
                landmark_bbox=(
                    observation.landmark_bbox.to_tuple()
                    if observation.landmark_bbox is not None
                    else None
                ),
                positive_verification_status=(
                    observation.positive_verification_status
                ),
                crop_image_sha256=observation.crop_image_sha256,
                frame_id=frame_id,
                objective_id=self.task_state_store.state.objective_id,
                route_version=self.task_state_store.state.route_version,
                frontier_ready=self._atomic_visual_is_relevant(),
            )
            if observation.determinate:
                determinate_observations.append(observation)
                if observation.visibility == "observed":
                    break
        determinate_observation = next(
            (
                item for item in determinate_observations
                if item.visibility == "observed"
            ),
            determinate_observations[0] if determinate_observations else None,
        )
        detector_observation = None
        if determinate_observation is not None:
            detector_observation = self._record_landmark_observation(
                visibility=determinate_observation.visibility,
                source="vision_atomic",
                location_id=str(waypoint_id),
                relevant=True,
                positive_grounded=(
                    determinate_observation.positive_grounded
                ),
                positive_grounding=(
                    {
                        "landmark_label": detector.landmark,
                        "landmark_bbox_2d": (
                            determinate_observation.landmark_bbox.to_tuple()
                        ),
                        "source_image_sha256": (
                            determinate_observation.source_image_sha256
                        ),
                        "positive_semantically_verified": True,
                    }
                    if determinate_observation.positive_grounded
                    else None
                ),
            )
        if (
            determinate_observation is not None
            and (
                determinate_observation.visibility == "observed"
                or (
                    detector_observation is not None
                    and detector_observation.negative_quorum_met
                )
            )
        ):
            self.visual_reobservation_workflow.complete()
            if determinate_observation.visibility == "observed":
                self._assess_bounded_landmark_beliefs()
            return determinate_observation
        request = self.visual_reobservation_workflow.next_request(
            position_bucket=position_bucket
        )
        self._trace(
            "visual_reobservation_requested",
            request=asdict(request),
            objective_id=self.task_state_store.state.objective_id,
            route_version=self.task_state_store.state.route_version,
            extra_position_used=(
                self.task_state_store.state.visual_coverage_extra_position_used
            ),
        )
        if request.kind == "exhausted":
            self._trace(
                "visual_source_unavailable",
                reason="bounded_atomic_reobservation_exhausted",
            )
            self._assess_bounded_landmark_beliefs()
        return None

    def _assess_bounded_landmark_beliefs(self):
        """Commit current beliefs and enter recovery only through that seam."""
        state = self.task_state_store.state
        route_expected = self._route_landmark_is_expected()
        frontier_grounded = (
            route_expected
            and self._observation_frontier_is_grounded(state)
        )
        self.evidence_envelope_builder.record_landmark_context_evidence(
            state=state,
            step=int(self.current_step),
            route_landmark_expected=route_expected,
            observation_frontier_grounded=frontier_grounded,
        )
        evidence_items = tuple(
            self.evidence_envelope_builder.evidence_store.get(evidence_id)
            for evidence_id in (
                self.evidence_envelope_builder.evidence_store.ids_for_episode(
                    str(self.current_episode_id)
                )
            )
        )
        assessor = self.evidence_envelope_builder.landmark_belief_assessor
        belief_set = assessor.assess(
            state=state,
            evidence_items=evidence_items,
        )
        self.task_state_store.commit_landmark_beliefs(belief_set)
        self._trace(
            "landmark_belief_snapshot_committed",
            belief_set=belief_set.to_dict(),
            ask_ready=assessor.ask_ready(belief_set),
        )
        if not assessor.ask_ready(belief_set):
            return belief_set
        self.evidence_envelope_builder.record_landmark_belief_aggregate(
            belief_set=belief_set,
            episode_id=str(self.current_episode_id),
            step=int(self.current_step),
        )
        authorized = (
            self.landmark_not_observed_detector.authorize_from_belief()
        )
        self._record_landmark_observation(
            visibility="unknown",
            source=authorized.source,
            location_id=authorized.location_id,
            relevant=True,
            authorized_observation=authorized,
        )
        return belief_set

    @staticmethod
    def _observation_frontier_is_grounded(state):
        """Require evidence-backed completion of every final-step prerequisite."""
        todos = state.todo_list()
        return bool(
            todos
            and todos[-1].get("status") != "completed"
            and all(
                item.get("status") == "completed"
                and str(item.get("result", "")).strip()
                for item in todos[:-1]
            )
        )

    def _close_exhausted_visual_search(self, infos):
        """Close only the bounded visual subflow; terminal authority stays global."""
        state = self.task_state_store.state
        if state.visual_coverage_disposition != "exhausted":
            return False
        request = dict(state.visual_coverage_pending_request or {})
        if request.get("closure_reported"):
            return False
        self._trace(
            "bounded_visual_search_terminated",
            reason="visual_source_unavailable",
            objective_id=state.objective_id,
            route_version=state.route_version,
            landmark=state.visual_coverage_landmark,
            extra_position_used=state.visual_coverage_extra_position_used,
            todo_progress_grounded=False,
            task_success_claimed=False,
            episode_terminated=False,
        )
        request["closure_reported"] = True
        self.task_state_store.set_visual_observation_request(request)
        return False

    def _ground_arrived_landmark_prerequisite(self):
        """Submit proposal-bound VA arrival evidence to Canonical Task State."""
        if (
            not self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED
            or not self.landmark_not_observed_detector
            or not self.visited_targets
        ):
            return False
        target = self.visited_targets[-1]
        if not all(
            key in target
            for key in ("proposal_id", "objective_id", "route_version", "description")
        ):
            return False
        previous = self.task_state_store.state
        if (
            target["objective_id"] != previous.objective_id
            or target["route_version"] != previous.route_version
        ):
            self._trace(
                "stale_route_prerequisite_arrival_ignored",
                proposal_id=target["proposal_id"],
                evidence_objective_id=target["objective_id"],
                evidence_route_version=target["route_version"],
                objective_id=previous.objective_id,
                route_version=previous.route_version,
            )
            return False
        state = (
            self.task_state_store
            .ground_immediate_route_prerequisite_from_arrival(
                expected_objective_id=target.get("objective_id", ""),
                expected_route_version=target.get("route_version", -1),
                final_landmark=self.landmark_relevance_landmark,
                proposal_id=target.get("proposal_id", ""),
                target_description=target.get("description", ""),
            )
        )
        if state.state_version == previous.state_version:
            return False
        self.agent.todo_list = state.todo_list()
        self._trace(
            "route_prerequisite_grounded_from_arrival",
            proposal_id=target["proposal_id"],
            target=target["description"],
            objective_id=state.objective_id,
            route_version=state.route_version,
            evidence_ids=list(state.todo_evidence_ids),
        )
        return True

    def _trace_dialogue_request(
        self,
        *,
        question_index,
        question,
        trigger,
        proposal_id=None,
    ):
        payload = {
            "question_index": question_index,
            "question": question,
            "trigger": trigger,
        }
        if proposal_id is not None:
            payload["proposal_id"] = proposal_id
        self._trace("dialogue_help_requested", **payload)

    def _trace_dialogue_turn(
        self,
        turn,
        *,
        trigger,
        request_already_traced=False,
        proposal_id=None,
    ):
        if not request_already_traced:
            self._trace_dialogue_request(
                question_index=turn.question_index,
                question=turn.question,
                trigger=trigger,
                proposal_id=proposal_id,
            )
        self._trace(
            "dialogue_help_answered",
            question_index=turn.question_index,
            answer=turn.answer,
            trigger=trigger,
            proposal_id=proposal_id,
        )
        envelope_builder = getattr(
            self, "evidence_envelope_builder", None
        )
        if envelope_builder is not None:
            if proposal_id is None:
                raise ValueError(
                    "canonical dialogue turn requires interaction proposal"
                )
            evidence_item, hypothesis, transition = (
                envelope_builder.record_dialogue_turn(
                    turn=turn,
                    episode_id=str(self.current_episode_id),
                    step=int(self.current_step),
                )
            )
            self._trace(
                "evidence_item_recorded",
                evidence_item=evidence_item.to_dict(),
            )
            self._trace(
                "hypothesis_transition_recorded",
                hypothesis=hypothesis.to_dict(),
                transition=transition.to_dict(),
            )
            recovery_attempt = envelope_builder.record_recovery_attempt(
                episode_id=str(self.current_episode_id),
                step=int(self.current_step),
                question_index=turn.question_index,
                produced_evidence_ids=(evidence_item.evidence_id,),
                hypothesis_ids=(hypothesis.hypothesis_id,),
                proposal_id=proposal_id,
            )
            self._trace(
                "recovery_attempt_recorded",
                recovery_attempt=recovery_attempt.to_dict(),
            )
        self._trace(
            "dialogue_facts_updated",
            question_index=turn.question_index,
            trusted_fact=turn.trusted_fact,
            fact_status=turn.fact_status,
            instruction_patch=asdict(turn.instruction_patch),
            number_of_questions=len(self.dialogue_recovery.turns),
            trigger=trigger,
            proposal_id=proposal_id,
        )
        if envelope_builder is not None:
            envelope_builder.finalize_action_outcome(
                episode_id=str(self.current_episode_id),
                proposal_id=proposal_id,
                end_step=int(self.current_step),
                observations={
                    "boundary": "human_clarification_answer",
                    "question_index": turn.question_index,
                    "answer_received": True,
                },
                outcome_status=OutcomeStatus.MATCHED,
            )
            self._trace_finalized_outcomes()

    def _apply_confirmed_instruction_patch(self, turn):
        """Make a trusted clarification the planner's executable objective."""
        if turn.fact_status != "confirmed" or turn.execution_target_applied:
            return False

        patch = turn.instruction_patch
        if not hasattr(self, "task_state_store"):
            self.task_state_store = RecoveryExecutionWorkflow()
        if not self.task_state_store.initialized:
            self.task_state_store.start_episode(
                getattr(self, "current_episode_id", "unscoped"),
                self.instruction,
            )
            self.task_state_store.install_todos(self.agent.todo_list or [])
            if hasattr(self.agent, "set_task_state_store"):
                self.agent.set_task_state_store(self.task_state_store)
        previous_state = self.task_state_store.state
        state = self.task_state_store.replace_confirmed_objective(
            patch.unreliable_landmark, patch.replacement_landmark
        )
        self.agent.todo_list = state.todo_list()
        turn.execution_target_applied = True
        self._trace(
            "confirmed_instruction_patch_applied",
            question_index=turn.question_index,
            unreliable_landmark=patch.unreliable_landmark,
            replacement_landmark=patch.replacement_landmark,
            previous_objective_id=previous_state.objective_id,
            objective_id=state.objective_id,
            state_version=state.state_version,
            route_version=state.route_version,
        )
        self._trace(
            "canonical_task_state_committed",
            objective_id=state.objective_id,
            previous_state_version=previous_state.state_version,
            state_version=state.state_version,
            route_version=state.route_version,
        )
        return True

    def _commit_decision_task_state(self, decision, *, authorized=True):
        transition = decision.pop("_task_state_transition", None)
        if transition is None:
            return
        expected_version = transition.get("expected_state_version")
        if expected_version is None:
            return
        previous_state = self.task_state_store.state
        state = self.task_state_store.commit_todos(
            transition["todos"],
            expected_state_version=expected_version,
            authorized=authorized,
            proposal_id=transition.get("proposal_id", ""),
            expected_outcome=transition.get("expected_outcome", {}),
            evidence_ids=tuple(transition.get("evidence_ids", ())),
        )
        evidence_ids = tuple(transition.get("evidence_ids", ()))
        if state.pending_todo_proposal and evidence_ids:
            state = self.task_state_store.ground_todo_proposal(
                proposal_id=transition.get("proposal_id", ""),
                semantic_evidence_ids=evidence_ids,
                outcome_status=str(
                    transition.get("expected_outcome", {}).get("status", "")
                ),
            )
        self.agent.todo_list = state.todo_list()
        self._trace(
            "canonical_task_state_committed",
            objective_id=state.objective_id,
            previous_state_version=previous_state.state_version,
            state_version=state.state_version,
            route_version=state.route_version,
        )

    def _trace_dialogue_validation(
        self,
        outcome,
        *,
        boundary,
        observation,
        **trace_payload,
    ):
        self._trace(
            "dialogue_execution_validated",
            **outcome.trace_metadata(),
            boundary=boundary,
            **trace_payload,
        )
        envelope_builder = getattr(
            self, "evidence_envelope_builder", None
        )
        if envelope_builder is None:
            return
        turn = next(
            turn
            for turn in reversed(self.dialogue_recovery.turns)
            if turn.question_index == outcome.question_index
        )
        evidence_item, hypothesis, transition = (
            envelope_builder.record_dialogue_validation(
                outcome=outcome,
                turn=turn,
                episode_id=str(self.current_episode_id),
                step=int(self.current_step),
                boundary=boundary,
                observation=observation,
            )
        )
        self._trace(
            "evidence_item_recorded",
            evidence_item=evidence_item.to_dict(),
        )
        self._trace(
            "hypothesis_transition_recorded",
            hypothesis=hypothesis.to_dict(),
            transition=transition.to_dict(),
        )

    def _validate_dialogue_stop_proposal(
        self,
        bbox,
        *,
        goal_region_supported=True,
    ):
        proposed_stop = bbox.get("action", "NAVIGATE") == "STOP"
        observation = getattr(
            getattr(self, "landmark_not_observed_detector", None),
            "last_observation",
            None,
        )
        unresolved_conflict = bool(
            observation is not None
            and observation.conflicting
            and (
                not self.dialogue_recovery
                or not self.dialogue_recovery.resolved
            )
        )
        if proposed_stop and unresolved_conflict:
            self._trace(
                "landmark_conflict_stop_rejected",
                landmark=observation.landmark,
                reason="answer_not_consumed",
            )
            return False
        if (
            not proposed_stop
            or not self.dialogue_recovery
            or not self.dialogue_recovery.resolved
        ):
            return proposed_stop

        visibility = bbox.get(
            "clarification_landmark_visibility", "unknown"
        )
        if (
            not goal_region_supported
            and visibility == "observed"
            and self.dialogue_recovery.has_provisional_patch
            and self.dialogue_recovery.turns[-1].replacement_observed
        ):
            return True
        workflow = RecoveryInteractionWorkflow(self.dialogue_recovery)
        directive = workflow.evaluate_stop_proposal(
            visibility,
            goal_region_supported=goal_region_supported,
        )
        outcome = directive.validation
        self._trace_dialogue_validation(
            outcome,
            boundary="stop_proposal",
            observation={
                "clarification_landmark_visibility": visibility,
            },
            clarification_landmark_visibility=visibility,
        )
        if outcome.terminal_reason == "clarification_budget_exhausted":
            self.recovery_terminal_reason = outcome.terminal_reason
            failed_count = (
                self.dialogue_recovery.failed_clarification_count
            )
            self._trace(
                "recovery_terminal_selected",
                success=False,
                terminal_reason=outcome.terminal_reason,
                question_index=outcome.question_index,
                failed_clarification_count=failed_count,
            )
        if outcome.next_action != "requery":
            return True

        question = directive.prepared_question
        if question is None:
            self._trace(
                "dialogue_requery_unavailable",
                question_budget_remaining=(
                    self.dialogue_recovery.question_budget_remaining
                ),
            )
            return True

        question_index = len(self.dialogue_recovery.turns) + 1
        envelope_builder = getattr(
            self, "evidence_envelope_builder", None
        )
        interaction_proposal_id = None
        if envelope_builder is not None:
            landmark = self.dialogue_recovery.unreliable_landmark
            aggregate_evidence_id = (
                envelope_builder.landmark_conflict_aggregate_id(
                    episode_id=str(self.current_episode_id),
                    landmark=landmark,
                )
            )
            interaction_decision = {
                "action": "REQUEST_HUMAN_CLARIFICATION",
                "question_index": question_index,
                "question": question,
                "landmark": landmark,
                "aggregate_evidence_id": aggregate_evidence_id,
                "necessary": True,
                "answerable": True,
                "grounded": True,
                "useful_for_execution": True,
                "information_source": "user",
                "distinguishes_hypotheses": (
                    "the previous clarification is incorrect",
                    "a different landmark or location is required",
                ),
                "question_budget_remaining": (
                    self.dialogue_recovery.question_budget_remaining
                ),
            }
            (
                interaction_decision,
                interaction_envelope,
            ) = self._observe_high_level_decision(
                interaction_decision,
                DecisionKind.INTERACTION_ACTION,
                belief_suffix=(
                    f"interaction_requery:{question_index}"
                ),
                return_envelope=True,
            )
            interaction_proposal_id = (
                interaction_envelope.proposal.proposal_id
            )
            self._trace(
                "interaction_action_decision",
                decision=interaction_decision,
                proposal_id=interaction_proposal_id,
                trigger="failed_stop_validation",
            )
            if not self._candidate_executes(interaction_envelope):
                disposition = (
                    interaction_envelope.execution.disposition
                )
                terminal_reason = (
                    "selective_enforcement_policy_error"
                    if disposition
                    == ExecutionDisposition.NOT_EVALUATED
                    else "clarification_requery_rejected"
                )
                self.recovery_terminal_reason = terminal_reason
                envelope_builder.finalize_action_outcome(
                    episode_id=str(self.current_episode_id),
                    proposal_id=interaction_proposal_id,
                    end_step=int(self.current_step),
                    observations={
                        "boundary": "interaction_candidate_rejected",
                        "question_index": question_index,
                        "execution_disposition": disposition.value,
                    },
                    outcome_status=OutcomeStatus.VIOLATED,
                )
                self._trace_finalized_outcomes()
                self._trace(
                    "recovery_terminal_selected",
                    success=False,
                    terminal_reason=terminal_reason,
                    question_index=outcome.question_index,
                    failed_clarification_count=(
                        self.dialogue_recovery
                        .failed_clarification_count
                    ),
                )
                return True
        self._trace_dialogue_request(
            question_index=question_index,
            question=question,
            trigger="failed_stop_validation",
            proposal_id=interaction_proposal_id,
        )
        turn = workflow.request_prepared_clarification(question)
        if turn is None:
            if envelope_builder is not None:
                envelope_builder.finalize_action_outcome(
                    episode_id=str(self.current_episode_id),
                    proposal_id=interaction_proposal_id,
                    end_step=int(self.current_step),
                    observations={
                        "boundary": "human_clarification_unavailable",
                        "question_index": question_index,
                    },
                    outcome_status=OutcomeStatus.VIOLATED,
                )
                self._trace_finalized_outcomes()
            self._trace(
                "dialogue_requery_unavailable",
                question_budget_remaining=(
                    self.dialogue_recovery.question_budget_remaining
                ),
            )
            return True

        self._trace_dialogue_turn(
            turn,
            trigger="failed_stop_validation",
            request_already_traced=True,
            proposal_id=interaction_proposal_id,
        )
        self.dialogue_recovery.start_execution(
            getattr(self, "current_step", 0)
        )
        self._trace(
            "dialogue_requery_executed",
            previous_question_index=outcome.question_index,
            question_index=turn.question_index,
            question_budget_remaining=(
                self.dialogue_recovery.question_budget_remaining
            ),
        )
        return False

    def _validate_dialogue_observation(self, decision, *, source):
        if not self.dialogue_recovery:
            return None
        visibility = decision.get(
            "clarification_landmark_visibility", "unknown"
        )
        outcome = (
            self.dialogue_recovery.validate_clarification_observation(
                visibility,
                goal_region_supported=(
                    getattr(self, "terminal_stop_workflow", None) is None
                ),
            )
        )
        if outcome is not None:
            self._trace_dialogue_validation(
                outcome,
                boundary="replacement_observation",
                observation={
                    "clarification_landmark_visibility": visibility,
                    "evidence_source": source,
                },
                evidence_source=source,
                clarification_landmark_visibility=visibility,
            )
        return outcome

    def _set_eval_config(self) -> None:
        self.config.defrost()
        self.config.MAP.DEVICE = self.config.TORCH_GPU_ID
        self.config.MAP.HFOV = self.config.TASK_CONFIG.SIMULATOR.RGB_SENSOR.HFOV
        self.config.MAP.AGENT_HEIGHT = self.config.TASK_CONFIG.SIMULATOR.AGENT_0.HEIGHT
        self.config.MAP.NUM_ENVIRONMENTS = self.config.NUM_ENVIRONMENTS
        self.config.MAP.RESULTS_DIR = self.config.RESULTS_DIR
        self.world_size = self.config.world_size
        self.local_rank = self.config.local_rank
        self.config.freeze()

    def _init_envs(self) -> None:
        # logger.info("start to initialize environments")

        self.envs = construct_envs(
            self.config,
            get_env_class(self.config.ENV_NAME),
            auto_reset_done=False,
            episodes_allowed=self.config.TASK_CONFIG.DATASET.EPISODES_ALLOWED,
        )
        logger.info(f"local rank: {self.local_rank}, num of episodes: {self.envs.number_of_episodes}")
        self.detected_classes = OrderedSet()
        # logger.info("initializing environments finished!")

    def _collect_val_traj(self) -> None:
        if not self.r2r:
            role = self.config.TASK_CONFIG.DATASET.ROLES
        split = self.config.TASK_CONFIG.DATASET.SPLIT
        if self.r2r:
            with gzip.open(self.config.TASK_CONFIG.TASK.NDTW.GT_PATH.format(split=split)) as f:
                gt_data = json.load(f)
        else:
            with gzip.open(self.config.TASK_CONFIG.TASK.NDTW.GT_PATH.format(split=split, role=role[0])) as f:
                gt_data = json.load(f)

        self.gt_data = gt_data

    @staticmethod
    def _classify_recovery_outcome(
        *,
        benchmark_success: bool,
        benchmark_oracle_success: bool,
        replacement_stop_executed: bool,
    ) -> str:
        """Keep clarified-task completion separate from R2R ground truth."""
        if benchmark_success:
            return "recovery_success"
        if replacement_stop_executed:
            return "replacement_stop_executed_benchmark_goal_mismatch"
        if benchmark_oracle_success:
            return "original_goal_reached_without_accepted_stop"
        return "replacement_navigation_failed"

    def _calculate_metric(self, infos: List):
        curr_eps = self.envs.current_episodes()
        info = infos[0]
        ep_id = curr_eps[0].episode_id
        gt_path = np.array(self.gt_data[str(ep_id)]['locations']).astype(np.float)
        pred_path = np.array(info['position']['position'])
        distances = np.array(info['position']['distance'])
        gt_length = distances[0]
        dtw_distance = fastdtw(pred_path, gt_path, dist=NDTW.euclidean_distance)[0]
        metric = {}
        metric['steps_taken'] = info['steps_taken']
        metric['distance_to_goal'] = distances[-1]
        metric['success'] = 1. if distances[-1] <= 3. else 0.
        metric['oracle_success'] = 1. if (distances <= 3.).any() else 0.
        metric['path_length'] = float(np.linalg.norm(pred_path[1:] - pred_path[:-1], axis=1).sum())
        metric['spl'] = metric['success'] * gt_length / max(gt_length, metric['path_length'])
        metric['ndtw'] = np.exp(-dtw_distance / (len(gt_path) * 3.))
        metric['sdtw'] = metric['ndtw'] * metric['success']
        terminal_reason = getattr(self, "recovery_terminal_reason", None)
        if self.dialogue_recovery:
            RecoveryInteractionWorkflow(
                self.dialogue_recovery
            ).apply_terminal_result(
                metric,
                terminal_reason=terminal_reason,
            )
        terminal_directive = getattr(
            self,
            "terminal_failure_directive",
            None,
        )
        if (
            self.terminal_stop_workflow is not None
            and terminal_directive is not None
        ):
            self.terminal_stop_workflow.apply_terminal_result(
                metric,
                directive=terminal_directive,
            )
        if (
            self.dialogue_recovery is not None
            and self.dialogue_recovery.active_fact_status == "confirmed"
        ):
            recovery_outcome = self._classify_recovery_outcome(
                benchmark_success=bool(metric["success"]),
                benchmark_oracle_success=bool(metric["oracle_success"]),
                replacement_stop_executed=bool(
                    self.recovery_stop_executed
                ),
            )
            metric["recovery_outcome"] = recovery_outcome
            self._trace(
                "recovery_outcome_classified",
                outcome=recovery_outcome,
                success=bool(metric["success"]),
                oracle_success=bool(metric["oracle_success"]),
                distance_to_goal=metric["distance_to_goal"],
            )
        self.state_eps[ep_id] = metric
        if self.decision_replay:
            self.decision_replay.validate_episode_end()
        if (
            self.dialogue_recovery
            and self.dialogue_recovery.has_provisional_patch
        ):
            validated_turn = self.dialogue_recovery.validate_execution(
                bool(metric["success"]),
                can_requery=False,
            )
            self._trace_dialogue_validation(
                validated_turn,
                boundary="episode_outcome",
                observation={
                    "success": bool(metric["success"]),
                    "distance_to_goal": metric["distance_to_goal"],
                },
                distance_to_goal=metric["distance_to_goal"],
            )
        self.evidence_envelope_builder.finalize_episode(
            episode_id=str(ep_id),
            end_step=int(self.current_step),
            metrics=metric,
        )
        self._trace_finalized_outcomes()
        self._trace("episode_end", metrics=metric)
        split = self.config.TASK_CONFIG.DATASET.SPLIT
        fname = os.path.join(self.config.EVAL_CKPT_PATH_DIR,
                             f"stats_ep_ckpt_{split}_r{self.local_rank}_w{self.world_size}.json"
                             )
        with open(fname, "w") as f:
            json.dump(self.state_eps, f, indent=2)
        logger.info(f'ep{ep_id}:{self.state_eps[ep_id]}')

    def _initialize_policy(self) -> None:
        # logger.info("start to initialize policy")
        self.segment_module = GroundedSAM(self.config, self.device)# GroundedSAM 语义分割/目标检测
        self.mapping_module = Semantic_Mapping(self.config.MAP).to(self.device)# 语义地图构建
        self.mapping_module.eval()# 推理
        self.visualizer.update_map(self.mapping_module)# 可视化

        self.policy = FusionMapPolicy(self.config, self.mapping_module.map_shape[0])# 导航决策
        self.policy.reset()# 重置策略内部状态

    def _concat_obs(self, obs: Observations) -> np.ndarray:
        rgb = obs['rgb'].astype(np.uint8)
        depth = obs['depth']
        state = np.concatenate((rgb, depth), axis=2).transpose(2, 0, 1)  # (h, w, c)->(c, h, w)

        return state

    def _preprocess_state(self, state: np.ndarray) -> np.ndarray:
        state = state.transpose(1, 2, 0)
        rgb = state[:, :, :3].astype(np.uint8)  # [3, h, w]
        rgb = rgb[:, :, ::-1]  # RGB to BGR
        depth = state[:, :, 3:4]  # [1, h, w]
        min_depth = self.config.TASK_CONFIG.SIMULATOR.DEPTH_SENSOR.MIN_DEPTH
        max_depth = self.config.TASK_CONFIG.SIMULATOR.DEPTH_SENSOR.MAX_DEPTH
        env_frame_width = self.config.TASK_CONFIG.SIMULATOR.RGB_SENSOR.WIDTH

        sem_seg_pred = self._get_sem_pred(rgb)  # [num_detected_classes, h, w]
        depth = self._preprocess_depth(depth, min_depth, max_depth)  # [1, h, w]

        """
        ds: Downscaling factor
        args.env_frame_width = 640, args.frame_width = 160
        """
        ds = env_frame_width // self.map_args.FRAME_WIDTH  # ds = 4
        if ds != 1:
            rgb = np.asarray(self.trans(rgb.astype(np.uint8)))  # resize
            depth = depth[ds // 2::ds, ds // 2::ds]  # down scaling start from 2, step=4
            sem_seg_pred = sem_seg_pred[ds // 2::ds, ds // 2::ds]

        depth = np.expand_dims(depth, axis=2)  # recover depth.shape to (height, width, 1)
        state = np.concatenate((rgb, depth, sem_seg_pred), axis=2).transpose(2, 0, 1)  # (4+num_detected_classes, h, w)

        return state

    def _get_sem_pred(self, rgb: np.ndarray) -> np.ndarray:
        """
        mask.shape=[num_detected_classes, h, w]
        labels looks like: ["kitchen counter 0.69", "floor 0.37"]
        """
        cls2 = self.classes.copy()
        masks, labels, annotated_images, self.current_detections = \
            self.segment_module.segment(rgb, classes=cls2)
        if self.visualize:
            mask_dir = os.path.join(
                self.save_dir, str(self.current_episode_id)
            )
            os.makedirs(mask_dir, exist_ok=True)
            cv2.imwrite(
                os.path.join(
                    mask_dir,
                    f"step{self.current_step}_mask.png",
                ),
                annotated_images,
            )
        self.mapping_module.rgb_vis = annotated_images
        assert len(masks) == len(labels), f"The number of masks not equal to the number of labels!"
        # logger.info("current step detected classes (before filtering): ", labels)

        class_names = self._process_labels(labels)
        masks = self._process_masks(masks, class_names)

        return masks.transpose(1, 2, 0)

    def _process_labels(self, labels: List[str]) -> List:
        class_names = []
        for label in labels:
            class_name = " ".join(label.split(' ')[:-1])
            class_names.append(class_name)
            self.detected_classes.add(class_name)

        return class_names

    def _process_masks(self, masks: np.ndarray, labels: List[str]):
        """Since we are now handling the open-vocabulary semantic mapping problem,
        we need to maintain a mask tensor with dynamic channels. The idea is to combine
        all same class tensors into one tensor, then let the "detected_classes" to 
        record all classes without duplication. Finally we can use each class's index
        in the detected_classes to determine as it's channel in the mask tensor.
        The organization of mask is similar to chaplot's Sem_Exp, please refer to this link:
        https://github.com/devendrachaplot/Object-Goal-Navigation/blob/master/agents/utils/semantic_prediction.py#L41
        
        Args:
            masks (np.ndarray): shape:(c,h,w), each instance(even the same class) has one channel
            labels (List[str]): masks' corresponding labels. len(masks) = len(labels)

        Returns:
            final_masks (np.ndarray): each mask will find their channel in self.detected_classes.
            len(final_masks) = len(self.detected_classes)
        """
        if masks.shape[0] > 0:  # Check if there are any masks
            same_label_indexs = defaultdict(list)
            for idx, item in enumerate(labels):
                same_label_indexs[item].append(idx)  # dict {class name: [idx]}
            combined_mask = np.zeros((len(same_label_indexs), *masks.shape[1:]))
            for i, indexs in enumerate(same_label_indexs.values()):
                combined_mask[i] = np.sum(masks[indexs, ...], axis=0)

            idx = [self.detected_classes.index(label) for label in same_label_indexs.keys()]

            """
            max_idx = max(idx) + 1, attention: remember to add one becaure index start from 0
            init final masks as [max_idx + 1, h, w]; add not_a_category channel at last
            """
            final_masks = np.zeros((len(self.detected_classes), *masks.shape[1:]))
            final_masks[idx, ...] = combined_mask
        else:
            final_masks = np.zeros((len(self.detected_classes), self.height, self.width))

        return final_masks

    def _preprocess_depth(self, depth: np.ndarray, min_depth: float, max_depth: float) -> np.ndarray:
        # Preprocesses a depth map by handling missing values, removing outliers, and scaling the depth values.
        # logger.info('max:',depth.max())
        depth = depth[:, :, 0] * 1

        for i in range(depth.shape[1]):
            depth[:, i][depth[:, i] == 0.] = depth[:, i].max()

        mask2 = depth > 0.99  # turn too far pixels to invalid
        depth[mask2] = 0.

        mask1 = depth == 0
        depth[mask1] = 1.0  # then turn all invalid pixels to vision_range(100)
        depth = min_depth * 100.0 + depth * (max_depth - min_depth) * 100.0

        return depth

    def _preprocess_obs(self, obs: np.ndarray) -> np.ndarray:
        concated_obs = self._concat_obs(obs)
        state = self._preprocess_state(concated_obs)

        return state  # state.shape=(c,h,w)

    def _batch_obs(self, n_obs: List[Observations]) -> Tensor:
        n_states = [self._preprocess_obs(obs) for obs in n_obs]
        max_channels = max([len(state) for state in n_states])
        batch = np.stack([np.pad(state,
                                 [(0, max_channels - state.shape[0]),
                                  (0, 0),
                                  (0, 0)],
                                 mode='constant')
                          for state in n_states], axis=0)

        return torch.from_numpy(batch).to(self.device)

    def _process_classes(self, base_class: List, target_class: List) -> List:
        for item in target_class:
            if item in base_class:
                base_class.remove(item)
        base_class.extend(target_class)

        return base_class


    def _process_one_step_floor(self, one_step_full_map: np.ndarray, kernel_size: int = 3) -> np.ndarray:
        navigable_index = process_navigable_classes(self.detected_classes)
        not_navigable_index = [i for i in range(len(self.detected_classes)) if i not in navigable_index]
        # logger.info(f'{navigable_index}, {not_navigable_index}')
        one_step_full_map = remove_small_objects(one_step_full_map.astype(bool), min_size=64)

        obstacles = one_step_full_map[0, ...].astype(bool)
        explored_area = one_step_full_map[1, ...].astype(bool)

        objects = np.sum(one_step_full_map[map_channels:, ...][not_navigable_index], axis=0).astype(bool)
        navigable = np.logical_or.reduce(one_step_full_map[map_channels:, ...][navigable_index])
        # stairs should remain navigable even if overlapped with objects
        # navigable = np.logical_or(navigable, stairs_mask)
        navigable = np.logical_and(navigable, np.logical_not(objects))

        free_mask = 1 - np.logical_or(obstacles, objects)
        free_mask = np.logical_or(free_mask, navigable)
        # free_mask = np.logical_or(free_mask, stairs_mask)
        floor = explored_area * free_mask
        floor = remove_small_objects(floor, min_size=400).astype(bool)
        floor = binary_closing(floor, footprint=disk(kernel_size))

        return floor

    def _process_map(self, step: int, full_map: np.ndarray, kernel_size: int = 3) -> tuple:
        navigable_index = process_navigable_classes(self.detected_classes)
        not_navigable_index = [i for i in range(len(self.detected_classes)) if i not in navigable_index]
        full_map = remove_small_objects(full_map.astype(bool), min_size=64)

        obstacles = full_map[0, ...].astype(bool)
        explored_area = full_map[1, ...].astype(bool)

        objects = np.sum(full_map[map_channels:, ...][not_navigable_index], axis=0).astype(bool)

        selem = disk(3)
        obstacles_closed = binary_closing(obstacles, footprint=selem)
        objects_closed = binary_closing(objects, footprint=selem)
        navigable = np.logical_or.reduce(full_map[map_channels:, ...][navigable_index])
        # stairs should remain navigable even if overlapped with objects
        # navigable = np.logical_or(navigable, stairs_mask)
        navigable = np.logical_and(navigable, np.logical_not(objects))
        navigable_closed = binary_closing(navigable, footprint=selem)

        untraversable = np.logical_or(objects_closed, obstacles_closed)
        # ensure stairs override untraversable
        untraversable[navigable_closed == 1] = 0
        # untraversable[stairs_mask == 1] = 0
        untraversable = remove_small_objects(untraversable, min_size=64)
        untraversable = binary_closing(untraversable, footprint=disk(3))
        traversable = np.logical_not(untraversable)

        free_mask = 1 - np.logical_or(obstacles, objects)
        free_mask = np.logical_or(free_mask, navigable)
        # free_mask = np.logical_or(free_mask, stairs_mask)
        floor = explored_area * free_mask
        floor = remove_small_objects(floor, min_size=400).astype(bool)
        floor = binary_closing(floor, footprint=selem)
        traversable = np.logical_or(floor, traversable)

        explored_area = binary_closing(explored_area, footprint=selem)
        contours, _ = cv2.findContours(explored_area.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        image = np.zeros(full_map.shape[-2:], dtype=np.uint8)
        image = cv2.drawContours(image, contours, -1, (255, 255, 255), thickness=3)
        frontiers = np.logical_and(floor, image)
        frontiers = remove_small_objects(frontiers.astype(bool), min_size=64)

        return traversable, floor, frontiers.astype(np.uint8)

    def _maps_initialization(self):
        obs = self.envs.reset()  # type(obs): list
        original_instruction = obs[0]['instruction']['text']
        self.destination = "goal"
        self.classes = self.base_classes.copy()
        self.current_episode_id = self.envs.current_episodes()[0].episode_id
        self.recovery_terminal_reason = None
        self.recovery_stop_executed = False
        self.terminal_failure_directive = None
        self.pending_terminal_verification_request = None
        self.canonical_terminal_goal_region_label = None
        self.terminal_verification_start_action_count = None
        self.pending_terminal_stop_bbox = None
        self.pending_terminal_visual_evidence_id = None
        self.pending_terminal_source_image_sha256 = None
        self.landmark_mismatch_opportunity_recorded = False
        self.forced_eligibility_negative_recorded = False
        self.landmark_mismatch_verification_signature = None
        if self.terminal_stop_workflow is not None:
            self.terminal_stop_workflow.reset_episode(
                self.current_episode_id
            )
            self.evidence_envelope_builder.reset_terminal_geometry_episode(
                self.current_episode_id
            )
        if self.decision_replay:
            self.decision_replay.prepare_episode(self.current_episode_id)
        if self.config.INJECTION.ENABLED:
            injections = load_instruction_injections(
                self.config.INJECTION.CONFIG_PATH
            )
        else:
            injections = []
        injection_result = apply_instruction_injection(
            original_instruction,
            self.current_episode_id,
            injections,
        )
        effective_instruction = injection_result.effective_instruction
        self.original_instruction = effective_instruction
        self.task_state_store.start_episode(
            self.current_episode_id, effective_instruction
        )
        self.agent.todo_list = None
        injected_landmark = (
            injection_result.injection.injected_landmark
            if injection_result.applied and injection_result.injection
            else None
        )
        original_landmark = (
            injection_result.injection.original_landmark
            if injection_result.applied and injection_result.injection
            else None
        )
        if (
            self.decision_replay is not None
            and self.config.DECISION_REPLAY.SUBSTITUTE_TODO_LANDMARK
        ):
            if not original_landmark or not injected_landmark:
                raise ValueError(
                    "Replay TODO landmark substitution requires an applied injection"
                )
            self.decision_replay.set_todo_landmark_substitution(
                original_landmark, injected_landmark
            )
        self.landmark_not_observed_detector = (
            create_landmark_not_observed_detector(
                enabled=self.config.LANDMARK_NOT_OBSERVED.ENABLED,
                injected_landmark=injected_landmark,
                threshold=self.config.LANDMARK_NOT_OBSERVED.THRESHOLD,
                required_sources=self.config.LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES,
                required_locations=self.config.LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS,
                positive_confirmation_threshold=(
                    self.config.LANDMARK_NOT_OBSERVED.POSITIVE_CONFIRMATION_THRESHOLD
                ),
            )
        )
        relevance_landmark_role = str(
            self.config.LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE
        )
        relevance_landmarks = {
            "original_landmark": original_landmark,
            "injected_landmark": injected_landmark,
        }
        if relevance_landmark_role not in relevance_landmarks:
            raise ValueError(
                "LANDMARK_NOT_OBSERVED.RELEVANCE_LANDMARK_ROLE must be "
                "original_landmark or injected_landmark"
            )
        self.landmark_relevance_landmark = relevance_landmarks[
            relevance_landmark_role
        ]
        self.landmark_not_observed = False
        self.landmark_mismatch_verification_workflow = (
            LandmarkMismatchVerificationWorkflow(
                self.landmark_not_observed_detector
            )
            if self.landmark_not_observed_detector is not None
            else None
        )
        self.vision_observation_quality_tracker = (
            VisionObservationQualityTracker(
                self.config.LANDMARK_NOT_OBSERVED
                .MAX_CONSECUTIVE_VISUAL_INDETERMINATE
            )
            if self.landmark_not_observed_detector is not None
            else None
        )
        self.visual_reobservation_workflow = VisualReobservationWorkflow(
            self.task_state_store
        )
        self.landmark_mismatch_recovery = create_landmark_mismatch_recovery(
            enabled=self.config.LANDMARK_MISMATCH_RECOVERY.ENABLED,
            injected_landmark=injected_landmark,
        )
        dialogue_provider = str(
            self.config.DIALOGUE_RECOVERY.PROVIDER
        ).lower()
        if (
            self.config.DIALOGUE_RECOVERY.ENABLED
            and dialogue_provider != "scripted"
        ):
            raise ValueError(
                "Only DIALOGUE_RECOVERY.PROVIDER=scripted is supported"
            )
        self.dialogue_recovery = create_scripted_dialogue_recovery(
            enabled=self.config.DIALOGUE_RECOVERY.ENABLED,
            unreliable_landmark=injected_landmark,
            replacement_landmark=original_landmark,
            max_questions=self.config.DIALOGUE_RECOVERY.MAX_QUESTIONS,
            trust_answer=self.config.DIALOGUE_RECOVERY.TRUST_ANSWER,
        )
        if injection_result.applied:
            logger.info(
                "Applied instruction injection %s to episode %s",
                injection_result.injection.injection_id,
                self.current_episode_id,
            )
        self._trace(
            "episode_start",
            instruction=self.instruction,
            instruction_injection=injection_result.trace_metadata(),
            landmark_not_observed_detector={
                "enabled": self.landmark_not_observed_detector is not None,
                "landmark": injected_landmark,
                "relevance_landmark": self.landmark_relevance_landmark,
                "relevance_landmark_role": relevance_landmark_role,
                "threshold": self.config.LANDMARK_NOT_OBSERVED.THRESHOLD,
                "required_sources": self.config.LANDMARK_NOT_OBSERVED.REQUIRED_SOURCES,
                "required_locations": self.config.LANDMARK_NOT_OBSERVED.REQUIRED_LOCATIONS,
                "positive_confirmation_threshold": (
                    self.config.LANDMARK_NOT_OBSERVED.POSITIVE_CONFIRMATION_THRESHOLD
                ),
                "max_consecutive_visual_indeterminate": (
                    self.config.LANDMARK_NOT_OBSERVED
                    .MAX_CONSECUTIVE_VISUAL_INDETERMINATE
                ),
            },
            landmark_mismatch_recovery={
                "enabled": self.landmark_mismatch_recovery is not None,
            },
            dialogue_recovery={
                "enabled": self.dialogue_recovery is not None,
                "provider": dialogue_provider,
                "max_questions": (
                    self.config.DIALOGUE_RECOVERY.MAX_QUESTIONS
                ),
                "max_execution_steps": (
                    self.config.DIALOGUE_RECOVERY.MAX_EXECUTION_STEPS
                ),
                "trust_answer": self.config.DIALOGUE_RECOVERY.TRUST_ANSWER,
            },
            decision_replay=(
                self.decision_replay.trace_metadata()
                if self.decision_replay
                else {"enabled": False}
            ),
            rgb_shape=obs[0]["rgb"].shape,
            depth_shape=obs[0]["depth"].shape,
            sensor_pose=obs[0].get("sensor_pose"),
            map_resolution_cm=self.resolution,
            max_episode_steps=self.max_step,
        )

        self.visualizer._save_rgb_frame(obs[0], 0, None, self.current_episode_id)

        self.mapping_module.init_map_and_pose(num_detected_classes=len(self.detected_classes))
        batch_obs = self._batch_obs(obs)
        poses = torch.from_numpy(np.array([item['sensor_pose'] for item in obs])).float().to(self.device)
        self.mapping_module(batch_obs, poses, self.current_step)
        full_map, full_pose, _ = self.mapping_module.update_map(0, self.detected_classes, self.current_episode_id)
        self.mapping_module.one_step_full_map.fill_(0.)
        self.mapping_module.one_step_local_map.fill_(0.)

    def _look_around(self):
        full_pose, obs, dones, infos = None, None, None, None
        for step in range(0, 12):
            self._action = HabitatSimActions.TURN_LEFT
            actions = []
            for _ in range(self.config.NUM_ENVIRONMENTS):
                actions.append({"action": HabitatSimActions.TURN_LEFT})
            outputs = self._execute_environment_actions(actions)
            obs, _, dones, infos = [list(x) for x in zip(*outputs)]
            self.current_step = step
            if dones[0]:
                return full_pose, obs, dones, infos

            # Save RGB frame during look around phase
            self.visualizer._save_rgb_frame(obs[0], step, self.visited_targets, self.current_episode_id)

            batch_obs = self._batch_obs(obs)
            poses = torch.from_numpy(np.array([item['sensor_pose'] for item in obs])).float().to(self.device)
            self.mapping_module(batch_obs, poses, self.current_step)
            full_map, full_pose, one_step_full_map = \
                self.mapping_module.update_map(step, self.detected_classes, self.current_episode_id)
            self.mapping_module.one_step_full_map.fill_(0.)
            self.mapping_module.one_step_local_map.fill_(0.)
            self.traversable, self.floor, self.frontiers = self._process_map(step, full_map[0])
            self.one_step_floor = self._process_one_step_floor(one_step_full_map[0])

        return full_pose, obs, dones, infos


    def reset(self) -> None:
        self.classes = []
        self.current_detections = None
        self.detected_classes = OrderedSet()
        self.floor = np.zeros(self.map_shape)
        self.one_step_floor = np.zeros(self.map_shape)
        self.frontiers = np.zeros(self.map_shape)
        self.traversable = np.zeros(self.map_shape)
        self.collision_map = np.zeros(self.map_shape)
        self.visited = np.zeros(self.map_shape)
        self.base_classes = copy.deepcopy(base_classes)

        # Reset target tracking
        self.visited_targets = []
        self.current_step = 0
        self.backtrack_steps = 0

        self.policy.reset()
        self.mapping_module.reset()
        self.agent.reset()

    def _get_camera_intrinsics(self) -> np.ndarray:
        """Get camera intrinsics matrix for depth projection"""
        return self._camera_intrinsics_from_hfov(
            width=self.width,
            height=self.height,
            hfov_degrees=(
                self.config.TASK_CONFIG.SIMULATOR.RGB_SENSOR.HFOV
            ),
        )

    @staticmethod
    def _camera_intrinsics_from_hfov(
        *, width: int, height: int, hfov_degrees: float
    ) -> np.ndarray:
        hfov = np.deg2rad(float(hfov_degrees))
        vfov = 2 * np.arctan(height / width * np.tan(hfov / 2))
        fx = width / (2 * np.tan(hfov / 2))
        fy = height / (2 * np.tan(vfov / 2))
        cx = width / 2
        cy = height / 2

        intrinsics = np.array([[fx, 0, cx],
                               [0, fy, cy],
                               [0, 0, 1]])
        return intrinsics

    @staticmethod
    def _terminal_metric_depth(
        raw_depth: np.ndarray,
        *,
        min_depth_m: float,
        max_depth_m: float,
    ) -> np.ndarray:
        """Convert raw Habitat depth without filling or shortening."""
        depth = np.asarray(raw_depth, dtype=np.float32)
        if depth.ndim == 3 and depth.shape[2] == 1:
            depth = depth[:, :, 0]
        if depth.ndim != 2:
            raise ValueError("terminal depth must be HxW or HxWx1")
        invalid = (
            ~np.isfinite(depth)
            | (depth <= 0.0)
            | (depth > 0.99)
        )
        metric = (
            float(min_depth_m)
            + depth * (float(max_depth_m) - float(min_depth_m))
        ).astype(np.float32, copy=False)
        metric = metric.copy()
        metric[invalid] = np.nan
        return metric

    def _record_terminal_stop_evidence(
        self,
        *,
        bbox,
        observation,
        current_pose,
    ):
        if (
            self.terminal_verification_workflow is None
            or str(bbox.get("action", "")).upper() != "STOP"
        ):
            return None
        rgb = np.ascontiguousarray(observation["rgb"])
        image_sha256 = hashlib.sha256(rgb.tobytes()).hexdigest()
        try:
            terminal_payload = bbox.get("terminal_evidence")
            if not terminal_stop_target_matches_goal_region(bbox):
                raise ValueError(
                    "STOP target must exactly equal "
                    "terminal_evidence.goal_region_label"
                )
            if self.canonical_terminal_goal_region_label is not None:
                proposed_label = (
                    terminal_payload.get("goal_region_label")
                    if isinstance(terminal_payload, dict)
                    else None
                )
                if (
                    proposed_label
                    != self.canonical_terminal_goal_region_label
                    or bbox.get("target")
                    != self.canonical_terminal_goal_region_label
                ):
                    raise ValueError(
                        "deferred STOP must reuse canonical goal-region "
                        f'label "{self.canonical_terminal_goal_region_label}"'
                    )
            parsed = self.terminal_perception_parser.parse(
                payload=terminal_payload,
                image_width=self.width,
                image_height=self.height,
                source_image_sha256=image_sha256,
            )
            depth_config = (
                self.config.TASK_CONFIG.SIMULATOR.DEPTH_SENSOR
            )
            depth_image_m = self._terminal_metric_depth(
                observation["depth"],
                min_depth_m=depth_config.MIN_DEPTH,
                max_depth_m=depth_config.MAX_DEPTH,
            )
            intrinsics = self._get_camera_intrinsics()
            traversable_cells = tuple(
                MapCell(row=int(row), column=int(column))
                for row, column in np.argwhere(
                    np.asarray(self.traversable).astype(bool)
                )
            )
            bundle = (
                self.terminal_verification_workflow
                .record_stop_evidence(
                    episode_id=self.current_episode_id,
                    step=self.current_step,
                    stop_decision=bbox,
                    parsed_perception=parsed,
                    depth_image_m=depth_image_m,
                    camera_intrinsics=CameraIntrinsics(
                        fx=float(intrinsics[0, 0]),
                        fy=float(intrinsics[1, 1]),
                        cx=float(intrinsics[0, 2]),
                        cy=float(intrinsics[1, 2]),
                    ),
                    camera_pose=tuple(current_pose),
                    current_agent_pose=tuple(current_pose),
                    map_resolution_cm=self.resolution,
                    map_shape=self.map_shape,
                    traversable_cells=traversable_cells,
                    agent_radius_m=float(
                        self.config.TASK_CONFIG.SIMULATOR.AGENT_0.RADIUS
                    ),
                    decision_context={
                        "pose": tuple(current_pose),
                        "navigation_action_count": (
                            self.navigation_action_count
                        ),
                        "navigation_translation_count": (
                            self.navigation_translation_count
                        ),
                    },
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            self._trace(
                "terminal_perception_rejected",
                error_type=type(error).__name__,
                reason=str(error),
            )
            return None
        canonical_state = self.task_state_store.state
        if canonical_state.executable_objective is not None:
            landmark_item = next(
                item
                for item in bundle.visual_items
                if item.claim.get("predicate") == "visible_in_image"
            )
            footprint = tuple(
                bundle.geometry_items[0].observation.get(
                    "persistent_footprint_cells", ()
                )
            )
            if (
                parsed.visual_observation.landmark_visible
                and footprint
            ):
                canonical_state = (
                    self.task_state_store.ground_executable_objective(
                        expected_objective_id=canonical_state.objective_id,
                        expected_route_version=canonical_state.route_version,
                        target_entity_id=(
                            "entity:"
                            + parsed.visual_observation.landmark_label
                            .casefold()
                            .replace(" ", "-")
                        ),
                        target_instance_id=(
                            "instance:" + landmark_item.evidence_id
                        ),
                        goal_region_label=(
                            parsed.visual_observation.goal_region_label
                        ),
                        target_footprint=footprint,
                        grounding_evidence_ids=tuple(
                            item.evidence_id
                            for item in (
                                *bundle.visual_items,
                                *bundle.geometry_items,
                            )
                        ),
                    )
                )
                self._trace(
                    "canonical_objective_grounded",
                    objective_id=canonical_state.objective_id,
                    route_version=canonical_state.route_version,
                    state_version=canonical_state.state_version,
                    target_instance_id=(
                        canonical_state.executable_objective
                        .target_instance_id
                    ),
                    target_footprint_cell_count=len(footprint),
                )
        self._trace(
            "terminal_evidence_recorded",
            depth_sample_count=bundle.depth_sample_count,
            aggregate_evidence_id=(
                bundle.aggregate_item.evidence_id
            ),
            aggregate_relation=bundle.aggregate_item.relation.value,
        )
        return bundle

    def _terminal_occupancy_status(self, current_pose):
        if (
            self.pending_terminal_verification_request is None
            or self.canonical_terminal_goal_region_label is None
        ):
            return None
        status = (
            self.evidence_envelope_builder
            .goal_region_geometry_binder
            .occupancy_status(
                episode_id=self.current_episode_id,
                goal_region_label=(
                    self.canonical_terminal_goal_region_label
                ),
                current_agent_pose=tuple(current_pose),
                map_resolution_cm=self.resolution,
                map_shape=self.map_shape,
                traversable_cells=(
                    MapCell(row=int(row), column=int(column))
                    for row, column in np.argwhere(
                        np.asarray(self.traversable).astype(bool)
                    )
                ),
                excluded_navigation_cells=(
                    MapCell(row=row, column=column)
                    for column, row in (
                        self.task_state_store
                        .blocked_cells_for_current_revision()
                    )
                ),
                agent_radius_m=float(
                    self.config.TASK_CONFIG.SIMULATOR.AGENT_0.RADIUS
                ),
            )
        )
        self._trace("terminal_occupancy_context", **status)
        return status

    @staticmethod
    def _terminal_reproposal_ready(occupancy_status, pending_stop_bbox):
        return bool(
            pending_stop_bbox
            and occupancy_status is not None
            and occupancy_status.get("relation") == "supports"
        )

    def _record_terminal_occupancy_recheck(self, current_pose, bbox):
        if (
            self.pending_terminal_visual_evidence_id is None
            or self.pending_terminal_source_image_sha256 is None
            or self.canonical_terminal_goal_region_label is None
        ):
            return None
        intrinsics = self._get_camera_intrinsics()
        traversable_cells = tuple(
            MapCell(row=int(row), column=int(column))
            for row, column in np.argwhere(
                np.asarray(self.traversable).astype(bool)
            )
        )
        geometry_items = (
            self.evidence_envelope_builder.record_goal_region_geometry(
                observation=GoalRegionGeometryObservation(
                    observation_id=(
                        f"terminal-occupancy-recheck:"
                        f"{self.current_episode_id}:{self.current_step}"
                    ),
                    goal_region_label=(
                        self.canonical_terminal_goal_region_label
                    ),
                    source_visual_evidence_id=(
                        self.pending_terminal_visual_evidence_id
                    ),
                    source_image_sha256=(
                        self.pending_terminal_source_image_sha256
                    ),
                    depth_samples=(),
                    camera_intrinsics=CameraIntrinsics(
                        fx=float(intrinsics[0, 0]),
                        fy=float(intrinsics[1, 1]),
                        cx=float(intrinsics[0, 2]),
                        cy=float(intrinsics[1, 2]),
                    ),
                    camera_pose=tuple(current_pose),
                    current_agent_pose=tuple(current_pose),
                    map_resolution_cm=self.resolution,
                    map_shape=self.map_shape,
                    traversable_cells=traversable_cells,
                    agent_radius_m=float(
                        self.config.TASK_CONFIG.SIMULATOR.AGENT_0.RADIUS
                    ),
                ),
                episode_id=self.current_episode_id,
                step=self.current_step,
            )
        )
        self.evidence_envelope_builder.record_terminal_continuity_for_stop(
            decision=bbox,
            episode_id=self.current_episode_id,
            step=self.current_step,
            decision_context={
                "pose": tuple(current_pose),
                "navigation_action_count": self.navigation_action_count,
                "navigation_translation_count": (
                    self.navigation_translation_count
                ),
                "terminal_occupancy_relation": (
                    "supports"
                    if any(
                        item.claim.get("predicate")
                        == "agent_in_goal_region"
                        and item.relation.value == "supports"
                        for item in geometry_items
                    )
                    else "unknown"
                ),
            },
        )
        aggregate = (
            self.evidence_envelope_builder.record_terminal_evidence_aggregate(
                episode_id=self.current_episode_id,
                step=self.current_step,
                goal_region_label=(
                    self.canonical_terminal_goal_region_label
                ),
            )
        )
        self._trace(
            "terminal_occupancy_recheck_recorded",
            geometry_evidence_ids=[
                item.evidence_id for item in geometry_items
            ],
            aggregate_evidence_id=aggregate.evidence_id,
            aggregate_relation=aggregate.relation.value,
        )
        return aggregate

    @staticmethod
    def _terminal_recovery_target(occupancy_status):
        if (
            occupancy_status is None
            or occupancy_status.get("relation") == "supports"
        ):
            return None
        cell = occupancy_status.get(
            "nearest_terminal_navigation_cell"
        ) or occupancy_status.get(
            "nearest_traversable_footprint_cell"
        )
        if cell is None:
            return None
        row, column = cell
        return int(column), int(row)

    @staticmethod
    def _navigation_planner_stop_requires_reobservation(navigation_action):
        return int(navigation_action) == 0

    @staticmethod
    def _final_todo_completed(todo_list, *, todo_progress_status=None):
        return bool(
            (
                not todo_list
                or todo_list[-1].get("status") == "completed"
            )
            and (
                todo_progress_status is None
                or todo_progress_status in {"proposed", "grounded"}
            )
        )

    @staticmethod
    def _precision_navigation_active(
        terminal_navigation_active,
        pending_terminal_verification_request,
        pending_visual_observation_request=None,
    ):
        return bool(
            terminal_navigation_active
            or pending_terminal_verification_request is not None
            or (
                pending_visual_observation_request is not None
                and pending_visual_observation_request.get("kind")
                == "local_next_best_view"
                and pending_visual_observation_request.get(
                    "navigation_attempted", False
                )
            )
        )

    @staticmethod
    def _local_nbv_position_reached(
        *, agent_map, pending_visual_observation_request, bucket_cells
    ):
        request = pending_visual_observation_request or {}
        origin = tuple(request.get("origin_position_bucket") or ())
        if (
            request.get("kind") != "local_next_best_view"
            or not request.get("navigation_attempted", False)
            or len(origin) != 2
        ):
            return False
        size = max(1, int(bucket_cells))
        current = (
            int(agent_map[0]) // size,
            int(agent_map[1]) // size,
        )
        return current != origin

    def _bind_pending_local_nbv_navigation(self, *, agent_map, target_map):
        """Bind an existing or newly selected target to one pending NBV."""
        request = (
            self.task_state_store.state.visual_coverage_pending_request
            or {}
        )
        if (
            request.get("kind") != "local_next_best_view"
            or request.get("navigation_attempted", False)
        ):
            return False
        self.visual_reobservation_workflow.mark_navigation_attempt(
            target_xy=target_map,
            start_action_count=self.navigation_action_count,
        )
        self._trace(
            "visual_reobservation_navigation_dispatched",
            origin_agent_map=list(agent_map),
            target_map=list(target_map),
            distance_cells=float(np.linalg.norm(
                np.asarray(target_map, dtype=np.float64)
                - np.asarray(agent_map, dtype=np.float64)
            )),
            max_distance_cells=int(
                self.config.ATOMIC_VISUAL_VERIFICATION.POSITION_BUCKET_CELLS
            ),
            navigation_start_action_count=(
                self.task_state_store.state.visual_coverage_pending_request
                or {}
            ).get("navigation_start_action_count"),
            objective_id=self.task_state_store.state.objective_id,
            route_version=self.task_state_store.state.route_version,
        )
        return True

    @staticmethod
    def _bound_local_nbv_target(
        *, agent_xy, target_xy, max_distance_cells
    ):
        """Keep one visual discriminator inside its canonical local radius."""
        agent = np.asarray(agent_xy, dtype=np.float64)
        target = np.asarray(target_xy, dtype=np.float64)
        delta = target - agent
        distance = float(np.linalg.norm(delta))
        radius = float(max_distance_cells)
        if radius <= 0:
            raise ValueError("local NBV radius must be positive")
        if distance <= radius:
            return tuple(int(value) for value in target_xy), distance, False
        bounded = agent + delta * (radius / distance)
        bounded = np.rint(bounded).astype(np.int64)
        while float(np.linalg.norm(bounded - agent)) > radius:
            axis = int(np.argmax(np.abs(bounded - agent)))
            bounded[axis] += -1 if bounded[axis] > agent[axis] else 1
        return (
            tuple(int(value) for value in bounded),
            distance,
            True,
        )

    @staticmethod
    def _downgrade_invalid_terminal_stop(
        bbox,
        terminal_workflow_enabled,
        terminal_evidence_bundle,
    ):
        if (
            not terminal_workflow_enabled
            or bbox.get("action", "NAVIGATE") != "STOP"
            or terminal_evidence_bundle is not None
        ):
            return False
        bbox["action"] = "NAVIGATE"
        bbox.pop("terminal_evidence", None)
        return True

    @staticmethod
    def _should_queue_stop(bbox, proposal_action, dialogue_stop_accepted):
        return (
            bbox.get("action", "NAVIGATE") == "STOP"
            and str(proposal_action).upper() == "STOP"
            and bool(dialogue_stop_accepted)
        )

    @staticmethod
    def _terminal_authority_is_current(proposal, state, current_pose):
        parameters = proposal.parameters
        return (
            parameters.get("terminal_objective_id") == state.objective_id
            and parameters.get("terminal_state_version")
            == state.state_version
            and parameters.get("terminal_route_version")
            == state.route_version
            and tuple(parameters.get("terminal_pose", ()))
            == tuple(float(value) for value in current_pose)
        )

    @staticmethod
    def _terminal_stop_has_grounding_authority(terminal_control):
        return bool(
            terminal_control is not None
            and terminal_control.accept_candidate_stop
        )

    @staticmethod
    def _reduce_visual_projection_depth(depth_image, decrement=0.1):
        """Move a projected visual target closer along its existing ray."""
        reduced = depth_image - float(decrement)
        if reduced.max() < 0.1:
            return None
        return reduced

    @staticmethod
    def _visual_target_has_execution_margin(
        target_cell,
        *,
        map_shape,
        map_resolution_cm,
        agent_radius_m,
        forward_step_m,
    ):
        """Keep one physical action and the agent body inside the map."""
        margin_cells = int(math.ceil(
            (float(agent_radius_m) + float(forward_step_m))
            * 100.0
            / float(map_resolution_cm)
        ))
        row, column = (int(target_cell[0]), int(target_cell[1]))
        return (
            margin_cells <= row < int(map_shape[0]) - margin_cells
            and margin_cells <= column < int(map_shape[1]) - margin_cells
        )

    @staticmethod
    def _select_bbox_target_pixel(bbox, depth_image, max_depth=5.0):
        """Choose a relatively distant valid depth pixel inside a bbox."""
        image_height, image_width = depth_image.shape[:2]
        x1 = max(0, min(int(bbox.get("x1", 0)), image_width - 1))
        y1 = max(0, min(int(bbox.get("y1", 0)), image_height - 1))
        x2 = max(x1 + 1, min(int(bbox.get("x2", image_width)), image_width))
        y2 = max(y1 + 1, min(int(bbox.get("y2", image_height)), image_height))
        crop = depth_image[y1:y2, x1:x2]
        valid = np.isfinite(crop) & (crop > 0.1) & (crop < max_depth * 0.99)
        center_x = (x1 + x2 - 1) / 2.0
        center_y = (y1 + y2 - 1) / 2.0
        if not valid.any():
            crop = depth_image[y2:image_height, x1:x2]
            valid = (
                np.isfinite(crop)
                & (crop > 0.1)
                & (crop < max_depth * 0.99)
            )
            if not valid.any():
                return (int(round(center_x)), int(round(center_y))), None
            y1 = y2
            center_y = float(y2)
        far_threshold = np.percentile(crop[valid], 85)
        rows, cols = np.where(valid & (crop >= far_threshold))
        global_x, global_y = cols + x1, rows + y1
        center_distance = (global_x - center_x) ** 2 + (global_y - center_y) ** 2
        best = int(np.argmin(center_distance))
        pixel = (int(global_x[best]), int(global_y[best]))
        return pixel, float(depth_image[pixel[1], pixel[0]])

    def _legacy_replay_invalid_depth_target(self):
        """Preserve the frozen prefix; live execution must fail closed."""
        replay = self.decision_replay
        if replay is not None and replay.active and not replay.exhausted:
            return np.array([12.0, 12.0], dtype=np.float32)
        return None

    def get_panorama(self, obs: Observations, step: int):
        """
        Turn around(12 turns) to get panorama
        """

        panorama_frames = []

        for turn_step in range(1, 12 + 1):
            turn_action = [{"action": HabitatSimActions.TURN_LEFT}]  # 30 deg
            turn_outputs = self._execute_environment_actions(turn_action)
            turn_obs, _, turn_dones, turn_infos = [list(x) for x in zip(*turn_outputs)]

            if turn_dones[0]:
                # logger.info("Episode ended during panorama collection")
                # Return signal that episode is done - caller should handle this
                return {'turn_direction': 'episode_done', 'episode_finished': True}

            panorama_frames.append({
                'rgb': turn_obs[0]['rgb'].copy(),
                'angle': turn_step * 30 % 360,
                'step': turn_step
            })

            # Update map
            batch_obs = self._batch_obs(turn_obs)
            poses = torch.from_numpy(np.array([item['sensor_pose'] for item in turn_obs])).float().to(self.device)
            self.mapping_module(batch_obs, poses, self.current_step)
            full_map, full_pose, one_step_full_map = \
                self.mapping_module.update_map(step + turn_step, self.detected_classes, self.current_episode_id)
            self.mapping_module.one_step_full_map.fill_(0.)
            self.mapping_module.one_step_local_map.fill_(0.)
        panorama_frames = [panorama_frames[-1]] + panorama_frames[:-1]
        # logger.info([x['angle'] for x in panorama_frames])
        # logger.info(f"Collected {len(panorama_frames)} panorama frames")

        return panorama_frames[::3]

    def rollout(self):
        """
        Execute a whole episode using bounding box target navigation
        """
        self._maps_initialization()
        look_around_results = self._look_around()
        if look_around_results[1] is None:
            logger.info("Episode finished during look_around. Exiting rollout.")
            if look_around_results[3]:  # infos
                self._calculate_metric(look_around_results[3])
            return

        full_pose, obs, dones, infos = look_around_results

        # logger.info('Sensor pose', obs[0]['sensor_pose'])

        # --- Initialize ---
        action_list = []
        queued_stop_command = None
        collided = 0
        search_destination = False
        current_pose = full_pose[0] if full_pose is not None else None

        def navigation_target():
            return self.task_state_store.state.navigation_target or (
                None,
                None,
            )

        def set_navigation_target(target, *, step, terminal=False):
            try:
                directive = self.task_state_store.set_runtime_navigation_target(
                    target, step=step, terminal=terminal
                )
            except RuntimeError as error:
                if "blocked target" not in str(error):
                    raise
                self._trace(
                    "blocked_navigation_target_rejected",
                    target=target,
                    spatial_revision=(
                        self.task_state_store.state.spatial_revision
                    ),
                )
                return None, None
            return directive.target_xy or (None, None)

        def clear_navigation_target(reason):
            self.task_state_store.clear_navigation_target(reason=reason)
            return None, None

        self.task_state_store.clear_navigation_target(reason="episode_start")
        target_map_x, target_map_y = navigation_target()

        max_steps_to_target = 30  # Renavigate after 30 steps
        active_route_version = self.task_state_store.state.route_version

        def queue_stop():
            nonlocal queued_stop_command
            if queued_stop_command is None:
                queued_stop_command = self._prepare_environment_command(
                    HabitatSimActions.STOP
                )
            action_list.append(int(HabitatSimActions.STOP))

        def install_terminal_snapshot(
            envelope,
            stop_bbox,
            *,
            require_terminal_evidence,
            ground_todo_progress,
        ):
            proposal = envelope.proposal
            terminal_payload = stop_bbox.get("terminal_evidence")
            goal_region_label = (
                terminal_payload.get("goal_region_label")
                if isinstance(terminal_payload, dict)
                else None
            ) or self.canonical_terminal_goal_region_label or stop_bbox.get(
                "target"
            )
            gate_result = getattr(envelope, "gate_result", None)
            authority_id = (
                f"authority:{proposal.proposal_id}:"
                f"{getattr(gate_result, 'policy_id', 'decision-boundary')}"
            )
            if ground_todo_progress:
                self.task_state_store.ground_todo_with_terminal_authority(
                    terminal_proposal_id=proposal.proposal_id,
                    terminal_evidence_ids=tuple(proposal.evidence_ids),
                    authority_id=authority_id,
                )
            install_snapshot = (
                self.task_state_store.install_terminal_proposal
                if require_terminal_evidence
                else self.task_state_store.install_observed_terminal_proposal
            )
            state = install_snapshot(
                proposal_id=proposal.proposal_id,
                evidence_ids=tuple(proposal.evidence_ids),
                authority_id=authority_id,
                goal_region_label=goal_region_label,
                stop_bbox=stop_bbox,
            )
            self._trace(
                "terminal_snapshot_installed",
                proposal_id=proposal.proposal_id,
                snapshot_digest=state.terminal_state.snapshot.digest,
            )

        def invalidate_stale_route_state():
            nonlocal target_map_x, target_map_y
            nonlocal active_route_version
            state = self.task_state_store.state
            if state.route_version == active_route_version:
                return False
            action_list.clear()
            self.task_state_store.reset_navigation_route()
            target_map_x, target_map_y = navigation_target()
            self.pending_terminal_verification_request = None
            self.pending_terminal_stop_bbox = None
            self.pending_terminal_visual_evidence_id = None
            self.pending_terminal_source_image_sha256 = None
            if self.terminal_stop_workflow is not None:
                self.terminal_stop_workflow.reset_episode(
                    str(self.current_episode_id)
                )
            active_route_version = state.route_version
            self._trace(
                "stale_route_state_invalidated",
                objective_id=state.objective_id,
                state_version=state.state_version,
                route_version=state.route_version,
            )
            return True

        # Initial map status
        full_map = self.mapping_module.get_full_map()

        for step in range(12, self.max_step):
            # import sys
            # sys.stdout.flush()
            # =================================================================
            # 1. (ANALYZE STATE for step N)
            #
            # =================================================================
            if dones[0]:
                self._calculate_metric(infos)
                return
            invalidate_stale_route_state()
            self.visualizer.instruction = self.instruction
            self.visualizer.destination = self.destination
            self.visualizer._action = self._action

            logger.info(f"\nepisode:{self.current_episode_id}, step:{step}")

            # logger.info(f"instr: {self.instruction}")
            # logger.info(f"Targets visited: {len(self.visited_targets)}")

            last_pose = current_pose
            current_pose = full_pose[0]
            self.current_step = step
            self.visualizer.sync(step, self.current_episode_id)

            if self.dialogue_recovery is not None:
                timeout_validation = (
                    self.dialogue_recovery.validate_execution_timeout(
                        step,
                        self.config.DIALOGUE_RECOVERY.MAX_EXECUTION_STEPS,
                    )
                )
                if timeout_validation is not None:
                    self.recovery_terminal_reason = (
                        "recovery_execution_timeout"
                    )
                    self._trace_dialogue_validation(
                        timeout_validation,
                        boundary="recovery_execution_timeout",
                        observation={
                            "max_execution_steps": int(
                                self.config.DIALOGUE_RECOVERY
                                .MAX_EXECUTION_STEPS
                            ),
                            "current_step": int(step),
                        },
                    )
                    self._trace(
                        "recovery_terminal_selected",
                        success=False,
                        terminal_reason=self.recovery_terminal_reason,
                        question_index=(
                            timeout_validation.question_index
                        ),
                        failed_clarification_count=(
                            self.dialogue_recovery
                            .failed_clarification_count
                        ),
                    )
                    self._calculate_metric(infos)
                    return

            agent_cell = self.task_state_store.pose_to_grid_cell(
                current_pose,
                map_resolution_cm=self.resolution,
                map_shape=tuple(self.map_shape),
            )
            if agent_cell is None:
                raise RuntimeError("current pose is outside canonical map")
            agent_map_y, agent_map_x = agent_cell
            navigation_runtime = self.task_state_store.state.navigation_runtime
            target_map_x, target_map_y = navigation_target()
            self._trace("step_state", pose=current_pose, agent_map=[agent_map_x, agent_map_y], target_map=[target_map_x, target_map_y], queued_actions=list(action_list), navigation_phase=navigation_runtime.phase.value, visited_waypoints=len(self.visited_targets))
            # logger.info("full pose: ", current_pose)

            self.visualizer._save_rgb_frame(
                obs[0], step, self.visited_targets, self.current_episode_id,
                (target_map_x, target_map_y),
                todo_list=self.agent._format_todo_for_prompt(),
                la_output=self.agent.latest_output
            )

            # =================================================================
            # 2. PLAN/DECIDE for step N
            #    Four steps：
            #    Step 1: When there's no target, turn around to get panorama
            #    Step 2: After getting the panorama, navigate_or_backtrack & query_llm to get target
            #    Step 3: Navigate to the target
            #    Step 4: If timeout or arrival, go back to step1
            # =================================================================

            if not action_list:
                # A projected visual target can lie behind geometry that is absent
                # or incomplete in the learned traversibility map. Repeating the
                # same blocked forward action cannot improve the map or policy
                # state, so abandon that target and request a fresh observation.
                navigation_runtime = self.task_state_store.state.navigation_runtime
                replan_reason = self.task_state_store.navigation_replan_reason(
                    consecutive_low_displacement=collided,
                    collision_threshold=self.collision_replan_threshold,
                )
                if (
                    replan_reason is not None
                    and target_map_x is not None
                    and target_map_y is not None
                ):
                    self._trace(
                        "terminal_navigation_cycle_replan"
                        if replan_reason == "terminal_two_cell_cycle"
                        else "collision_replan",
                        consecutive_low_displacement=int(collided),
                        abandoned_target=[target_map_x, target_map_y],
                        translation_cells=list(
                            navigation_runtime.translation_cells
                        ),
                    )
                    terminal_navigation = (
                        navigation_runtime.phase
                        is NavigationPhase.TERMINAL_NAVIGATING
                    )
                    recovery_target = None
                    occupancy_status = None
                    if terminal_navigation:
                        occupancy_status = self._terminal_occupancy_status(
                            current_pose
                        )
                        recovery_target = self._terminal_recovery_target(
                            occupancy_status
                        )
                    if not terminal_navigation:
                        if self.visited_targets:
                            self.visited_targets.pop()
                    previous_target = [target_map_x, target_map_y]
                    directive = self.task_state_store.replan_terminal_navigation(
                        blocked_target_xy=(target_map_x, target_map_y),
                        replacement_target_xy=recovery_target,
                        step=step,
                        reason=replan_reason,
                    )
                    target_map_x, target_map_y = navigation_target()
                    if directive.target_xy is not None:
                        self._trace(
                            "terminal_geometry_target_refreshed",
                            reason=replan_reason,
                            previous_target=previous_target,
                            target_map=[target_map_x, target_map_y],
                            source_cell=occupancy_status[
                                "nearest_terminal_navigation_cell"
                            ],
                            distance_m=occupancy_status.get(
                                "nearest_traversable_footprint_distance_m"
                            ),
                        )
                    collided = 0

                # Timeout
                if (
                    target_map_x is not None
                    and target_map_y is not None
                    and self.task_state_store.navigation_timed_out(
                        step=step, max_steps=max_steps_to_target
                    )
                ):
                        navigation_runtime = self.task_state_store.state.navigation_runtime
                        terminal_navigation = (
                            navigation_runtime.phase
                            is NavigationPhase.TERMINAL_NAVIGATING
                        )
                        recovery_target = None
                        occupancy_status = None
                        if terminal_navigation:
                            occupancy_status = self._terminal_occupancy_status(
                                current_pose
                            )
                            recovery_target = self._terminal_recovery_target(
                                occupancy_status
                            )
                        if not terminal_navigation:
                            if len(self.visited_targets) > 0:
                                self.visited_targets.pop()
                        previous_target = [target_map_x, target_map_y]
                        directive = self.task_state_store.replan_terminal_navigation(
                            blocked_target_xy=(target_map_x, target_map_y),
                            replacement_target_xy=recovery_target,
                            step=step,
                            reason="navigation_timeout",
                        )
                        target_map_x, target_map_y = navigation_target()
                        collided = 0
                        if directive.target_xy is not None:
                            self._trace(
                                "terminal_geometry_target_refreshed",
                                previous_target=previous_target,
                                target_map=[target_map_x, target_map_y],
                                source_cell=occupancy_status[
                                    "nearest_terminal_navigation_cell"
                                ],
                                distance_m=occupancy_status.get(
                                    "nearest_traversable_footprint_distance_m"
                                ),
                            )

                # Check if arrival
                if target_map_x is not None and target_map_y is not None:
                    # logger.info(f"Agent: ({agent_map_x}, {agent_map_y}), Target: ({target_map_x}, {target_map_y})")
                    pending_visual_request = (
                        self.task_state_store.state
                        .visual_coverage_pending_request
                    )
                    local_nbv_position_reached = (
                        self._local_nbv_position_reached(
                            agent_map=(agent_map_x, agent_map_y),
                            pending_visual_observation_request=(
                                pending_visual_request
                            ),
                            bucket_cells=(
                                self.config.ATOMIC_VISUAL_VERIFICATION
                                .POSITION_BUCKET_CELLS
                            ),
                        )
                    )
                    precision_navigation_active = self._precision_navigation_active(
                        self.task_state_store.state.navigation_runtime.phase
                        is NavigationPhase.TERMINAL_NAVIGATING,
                        self.pending_terminal_verification_request,
                        pending_visual_request,
                    )
                    local_nbv_navigation_active = bool(
                        pending_visual_request is not None
                        and pending_visual_request.get("kind")
                        == "local_next_best_view"
                        and pending_visual_request.get(
                            "navigation_attempted", False
                        )
                    )
                    target_reached = (
                        local_nbv_position_reached
                        if local_nbv_navigation_active
                        else self.task_state_store.navigation_target_reached(
                            (agent_map_y, agent_map_x),
                            (target_map_y, target_map_x),
                            precision_navigation=precision_navigation_active,
                            normal_threshold_cells=(
                                self.target_reached_threshold
                            ),
                        )
                    )
                    if local_nbv_position_reached:
                        bucket_cells = max(
                            1,
                            int(
                                self.config.ATOMIC_VISUAL_VERIFICATION
                                .POSITION_BUCKET_CELLS
                            ),
                        )
                        self._trace(
                            "visual_reobservation_position_reached",
                            origin_position_bucket=list(
                                pending_visual_request[
                                    "origin_position_bucket"
                                ]
                            ),
                            position_bucket=[
                                int(agent_map_x) // bucket_cells,
                                int(agent_map_y) // bucket_cells,
                            ],
                            agent_map=[agent_map_x, agent_map_y],
                            target_map=[target_map_x, target_map_y],
                        )
                    occupancy_status = (
                        self._terminal_occupancy_status(current_pose)
                        if precision_navigation_active
                        else None
                    )
                    directive = self.task_state_store.navigation_arrival(
                        target_reached=target_reached,
                        occupancy_status=occupancy_status,
                    )
                    if directive.state.phase is NavigationPhase.PANORAMA:
                        self._ground_arrived_landmark_prerequisite()
                        # Check arrival image
                        if len(self.visited_targets) > 0:
                            dist_calc = lambda target: np.sqrt(
                                (target['world_coords'][0] - self.visited_targets[-1]['world_coords'][0]) ** 2 + (
                                            target['world_coords'][1] - self.visited_targets[-1]['world_coords'][
                                        1]) ** 2) if 'world_coords' in target else float('inf')
                            for target in self.visited_targets[:-1]:
                                if dist_calc(target) < self.target_reached_threshold:
                                    # logger.info('Removed duplicate waypoint due to proximity. Distance: %f', dist_calc(target))
                                    self.visited_targets.pop()
                                    break

                        # Step 4: Reset status
                        target_map_x, target_map_y = navigation_target()
                        # logger.info("Reset navigation state - target reached.")

                # Step 1: No target and haven't got the panorama -> turn around first“当前还没有具体目标、需要先看一圈再决定方向”的情况
                navigation_phase = self.task_state_store.state.navigation_runtime.phase
                if target_map_x is None and navigation_phase is NavigationPhase.STOP_PENDING:
                    # logger.info('Final stop.')
                    queue_stop()
                elif target_map_x is None and navigation_phase is NavigationPhase.PANORAMA:
                    # logger.info("Step 1: Getting panorama and deciding navigation direction...")
                    current_rgb = obs[0]['rgb'].copy()

                    panorama_frames = self.get_panorama(obs[0], step)
                    if 'episode_finished' in panorama_frames:
                        break

                    # New waypoint record
                    waypoint_id = len(self.visited_targets)
                    self.visited_targets.append({
                        'step': step,
                        'init_image': Image.fromarray(current_rgb) if isinstance(current_rgb,
                                                                                 np.ndarray) else current_rgb,
                        'panorama_frames': panorama_frames,
                        'world_coords': (agent_map_x, agent_map_y)
                    })


                    self.visualizer._save_waypoint_panorama_rgb(panorama_frames, waypoint_id, step)

                    landmark_relevant_before_language_decision = (
                        self._landmark_observation_is_relevant()
                    )
                    force_negative_source = None
                    if (
                        self.config.LANDMARK_NOT_OBSERVED
                        .FORCE_AT_REPLAY_EXHAUSTION
                        and self.decision_replay is not None
                        and not self.decision_replay.should_replay()
                    ):
                        force_negative_source = "replay_exhaustion_boundary"
                    elif (
                        landmark_relevant_before_language_decision
                        and self.config.LANDMARK_NOT_OBSERVED
                        .FORCE_AT_ELIGIBILITY_BOUNDARY
                    ):
                        force_negative_source = "eligibility_boundary"
                    if (
                        force_negative_source is not None
                        and not self.forced_eligibility_negative_recorded
                    ):
                        self.forced_eligibility_negative_recorded = True
                        self._record_landmark_observation(
                            visibility="not_observed",
                            source=force_negative_source,
                            location_id=waypoint_id,
                            relevant=True,
                        )
                    invalidate_stale_route_state()
                    terminal_occupancy_status = (
                        self._terminal_occupancy_status(current_pose)
                    )
                    decision = self.agent.navigate_or_backtrack(
                        instruction=self.instruction,
                        visited_targets=self.visited_targets,
                        expected_landmark=(
                            self.landmark_not_observed_detector.landmark
                            if landmark_relevant_before_language_decision
                            else None
                        ),
                        mismatch_recovery_context=(
                            self._recovery_prompt_context()
                        ),
                        terminal_verification_context=(
                            terminal_verification_prompt_context(
                                self.pending_terminal_verification_request,
                                self.canonical_terminal_goal_region_label,
                                (
                                    self.terminal_verification_start_action_count
                                    is not None
                                    and self.navigation_action_count
                                    > self.terminal_verification_start_action_count
                                ),
                                terminal_occupancy_status,
                            )
                        ),
                        terminal_verification_occupancy_supported=(
                            terminal_occupancy_status is not None
                            and terminal_occupancy_status["relation"]
                            == "supports"
                        ),
                    )
                    decision = self._observe_high_level_decision(
                        decision,
                        DecisionKind.LANGUAGE_ACTION,
                        decision_context={
                            "pose": tuple(current_pose),
                            "todo_list": copy.deepcopy(
                                self.agent.todo_list
                            ),
                            "navigation_action_count": (
                                self.navigation_action_count
                            ),
                            "navigation_translation_count": (
                                self.navigation_translation_count
                            ),
                        },
                    )
                    self._commit_decision_task_state(decision)
                    self._trace(
                        "language_action_decision",
                        waypoint_id=waypoint_id,
                        agent_map=[agent_map_x, agent_map_y],
                        decision=decision,
                        todo_list_after=copy.deepcopy(self.agent.todo_list),
                    )
                    self._validate_dialogue_observation(
                        decision,
                        source="language_panorama",
                    )
                    landmark_relevant_after_language_decision = (
                        self._landmark_observation_is_relevant()
                    )
                    if not self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED:
                        self._record_landmark_observation(
                            visibility=decision.get(
                                "expected_landmark_visibility", "unknown"
                            ),
                            source="language_panorama",
                            location_id=waypoint_id,
                            relevant=(
                                landmark_relevant_before_language_decision
                                and landmark_relevant_after_language_decision
                                and landmark_observation_has_treatment_authority(
                                    True, decision
                                )
                            ),
                            positive_grounded=False,
                        )
                    else:
                        self._trace(
                            "coupled_visual_hint_ignored",
                            producer="language_action",
                            visibility=decision.get(
                                "expected_landmark_visibility", "unknown"
                            ),
                            reason="atomic_visual_owns_landmark_evidence",
                        )
                    if (
                        landmark_relevant_before_language_decision
                        and landmark_relevant_after_language_decision
                        and landmark_observation_has_treatment_authority(
                            True, decision
                        )
                    ):
                        self._run_atomic_panorama_verification(
                            panorama_frames,
                            waypoint_id=waypoint_id,
                            agent_map=(agent_map_x, agent_map_y),
                            search_region=decision.get("search_region"),
                        )
                        if self._close_exhausted_visual_search(infos):
                            return
                    # logger.info(f"Navigation decision: {decision}")

                    if decision.get('action', 'NAVIGATE') == 'BACKTRACK':
                        target_waypoint_id = decision.get('waypoint', 0)
                        if isinstance(target_waypoint_id, int) and target_waypoint_id < len(self.visited_targets) - 1:
                            target_map_x, target_map_y = set_navigation_target(
                                self.visited_targets[target_waypoint_id]['world_coords'],
                                step=step,
                            )
                            self.visited_targets.pop()  # remove unfinished waypoint
                            # (f"Backtracking to waypoint {target_waypoint_id} at ({target_map_x}, {target_map_y})")
                            self.visited_targets = self.visited_targets[:target_waypoint_id + 1]
                        else:
                            # logger.info("Invalid waypoint ID for backtrack, continuing with navigation")
                            decision['action'] = 'NAVIGATE'
                    if decision.get('action', 'NAVIGATE') == 'NAVIGATE':
                        self.task_state_store.await_navigation_target()
                        direction = decision.get('direction', 'forward')
                        progress_analysis = replay_safe_progress_analysis(
                            decision,
                            bool(
                                self.decision_replay is not None
                                and self.decision_replay.exhausted
                            ),
                        )
                        reasoning = decision.get('reasoning', '')

                        # Save decision
                        self.visited_targets[-1].update({
                            'progress_analysis': progress_analysis,
                            'reasoning': reasoning,
                            'direction_decision': direction,
                            'search_region': decision.get('search_region'),
                        })

                        # Get corresponding image
                        direction_map = {'forward': 0, 'left': 90, 'behind': 180, 'right': 270}
                        target_angle = direction_map.get(direction, 0)
                        frame_idx = target_angle // 90

                        if frame_idx < len(panorama_frames):
                            dir_rgb = panorama_frames[frame_idx]['rgb']
                            self.visited_targets[-1]['dir_image'] = Image.fromarray(dir_rgb) if isinstance(dir_rgb,
                                                                                                           np.ndarray) else dir_rgb
                            self.visited_targets[-1]['turn_action'] = f"turn {direction}"

                        # Add action according to LA
                        if direction == 'left':
                            action_list.extend([2] * 3)  # left 3*30
                        elif direction == 'right':
                            action_list.extend([3] * 3)  # right 3*30
                        elif direction == 'behind':
                            action_list.extend([2] * 6)  # left 6*30

                        # logger.info(f"Step 1 completed: Direction decision = {direction}, added turn actions")

                # Step 2: After getting to the right direction, query_llm to get target position
                elif (
                    target_map_x is None
                    and self.task_state_store.state.navigation_runtime.phase
                    is NavigationPhase.TARGET_SELECTION
                    and not action_list
                ):
                    # logger.info("Step 2: Querying LLM for specific target...")

                    progress_analysis = self.visited_targets[-1].get('progress_analysis', '')
                    landmark_observation_relevant = (
                        self._landmark_observation_is_relevant()
                    )
                    terminal_occupancy_status = (
                        self._terminal_occupancy_status(current_pose)
                    )
                    self._run_atomic_target_selection_verification(
                        agent_map=(agent_map_x, agent_map_y)
                    )
                    if self._close_exhausted_visual_search(infos):
                        return

                    bbox = self.agent.query_llm(
                        instruction=self.instruction,
                        visited_targets=self.visited_targets,
                        rgb_image=obs[0]['rgb'],
                        width=self.width,
                        height=self.height,
                        current_step=self.current_step,
                        progress_analysis=progress_analysis,
                        expected_landmark=(
                            self.landmark_not_observed_detector.landmark
                            if (
                                landmark_observation_relevant
                                and not self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED
                            )
                            else None
                        ),
                        mismatch_recovery_context=(
                            self._recovery_prompt_context()
                        ),
                        terminal_verification_context=(
                            terminal_verification_prompt_context(
                                self.pending_terminal_verification_request,
                                self.canonical_terminal_goal_region_label,
                                (
                                    self.terminal_verification_start_action_count
                                    is not None
                                    and self.navigation_action_count
                                    > self.terminal_verification_start_action_count
                                ),
                                terminal_occupancy_status,
                            )
                        ),
                        terminal_verification_requires_navigation=(
                            self.pending_terminal_verification_request
                            is not None
                            and self.terminal_verification_start_action_count
                            is not None
                            and self.navigation_action_count
                            <= self.terminal_verification_start_action_count
                        ),
                        terminal_verification_final_todo_completed=(
                            self._final_todo_completed(
                                self.agent.todo_list,
                                todo_progress_status=(
                                    self.task_state_store.state
                                    .todo_progress_status
                                ),
                            )
                        ),
                        terminal_evidence_enabled=(
                            self.terminal_stop_workflow is not None
                        ),
                    )
                    if bbox.get("terminal_stop_rejection_reason"):
                        self._trace(
                            "terminal_stop_rejected_before_evidence",
                            reason=bbox[
                                "terminal_stop_rejection_reason"
                            ],
                            final_todo_completed=(
                                self._final_todo_completed(
                                    self.agent.todo_list,
                                    todo_progress_status=(
                                        self.task_state_store.state
                                        .todo_progress_status
                                    ),
                                )
                            ),
                            terminal_verification_pending=(
                                self.pending_terminal_verification_request
                                is not None
                            ),
                        )
                    terminal_reproposal = self._terminal_reproposal_ready(
                        terminal_occupancy_status,
                        self.pending_terminal_stop_bbox,
                    )
                    if terminal_reproposal:
                        bbox = thaw_value(
                            self.pending_terminal_stop_bbox
                        )
                        self._record_terminal_occupancy_recheck(
                            current_pose,
                            bbox,
                        )
                        self._trace(
                            "terminal_stop_reproposed_after_occupancy",
                            original_proposal_id=(
                                self.pending_terminal_verification_request
                                .proposal_id
                            ),
                        )
                    dialogue_stop_accepted = None
                    if (
                        self.terminal_stop_workflow is not None
                        and bbox.get("action", "NAVIGATE") == "STOP"
                    ):
                        dialogue_stop_accepted = (
                            self._validate_dialogue_stop_proposal(
                                bbox,
                                goal_region_supported=terminal_reproposal,
                            )
                        )
                        if not dialogue_stop_accepted:
                            bbox["action"] = "NAVIGATE"
                            bbox["target"] = (
                                "continue gathering evidence after failed "
                                "clarification validation"
                            )
                    terminal_evidence_bundle = (
                        None
                        if terminal_reproposal
                        else self._record_terminal_stop_evidence(
                            bbox=bbox,
                            observation=obs[0],
                            current_pose=current_pose,
                        )
                    )
                    if not terminal_reproposal and self._downgrade_invalid_terminal_stop(
                        bbox,
                        self.terminal_stop_workflow is not None,
                        terminal_evidence_bundle,
                    ):
                        self._trace(
                            "invalid_terminal_stop_downgraded",
                            reason="terminal_evidence_rejected",
                        )
                    if bbox.get("action", "NAVIGATE") == "STOP":
                        terminal_state = self.task_state_store.state
                        bbox["terminal_objective_id"] = (
                            terminal_state.objective_id
                        )
                        bbox["terminal_state_version"] = (
                            terminal_state.state_version
                        )
                        bbox["terminal_route_version"] = (
                            terminal_state.route_version
                        )
                        bbox["terminal_pose"] = tuple(
                            float(value) for value in current_pose
                        )
                    bbox, terminal_envelope = (
                        self._observe_high_level_decision(
                            bbox,
                            DecisionKind.VISION_ACTION,
                            return_envelope=True,
                            decision_context={
                                "pose": tuple(current_pose),
                                "navigation_action_count": (
                                    self.navigation_action_count
                                ),
                                "navigation_translation_count": (
                                    self.navigation_translation_count
                                ),
                            },
                        )
                    )
                    terminal_directive = None
                    if (
                        self.terminal_stop_workflow is not None
                        and terminal_envelope.proposal.action.upper()
                        == "STOP"
                    ):
                        terminal_directive = (
                            self.evidence_decision_workflow
                            .terminal_stop_directive_for(
                                terminal_envelope.proposal.proposal_id
                            )
                        )
                    terminal_control = (
                        TerminalStopRuntimeProjection.project(
                            terminal_directive
                        )
                        if terminal_directive is not None
                        else None
                    )
                    if (
                        terminal_directive is not None
                        and terminal_directive.verification_request
                        is not None
                        and terminal_evidence_bundle is not None
                    ):
                        self.pending_terminal_verification_request = (
                            terminal_directive.verification_request
                        )
                        self.canonical_terminal_goal_region_label = (
                            terminal_evidence_bundle.aggregate_item.claim.get(
                                "object"
                            )
                        )
                        self.terminal_verification_start_action_count = (
                            self.navigation_action_count
                        )
                        visual_region_item = next(
                            item
                            for item in terminal_evidence_bundle.visual_items
                            if item.claim.get("predicate")
                            == "identified_in_image"
                        )
                        self.pending_terminal_stop_bbox = copy.deepcopy(bbox)
                        self.pending_terminal_visual_evidence_id = (
                            visual_region_item.evidence_id
                        )
                        self.pending_terminal_source_image_sha256 = (
                            visual_region_item.provenance.get(
                                "source_image_sha256"
                            )
                        )
                        self._trace(
                            "terminal_verification_requested",
                            request=(
                                terminal_directive
                                .verification_request.to_dict()
                            ),
                        )
                    self._trace("vision_action_decision", bbox=bbox, image_size=[self.width, self.height])
                    self._validate_dialogue_observation(
                        bbox,
                        source="vision_frame",
                    )
                    if not self.config.ATOMIC_VISUAL_VERIFICATION.ENABLED:
                        self._record_vision_observation_quality(
                            bbox,
                            relevant=landmark_observation_relevant,
                        )
                        self._record_landmark_observation(
                            visibility=bbox.get(
                                "expected_landmark_visibility", "unknown"
                            ),
                            source="vision_frame",
                            location_id=len(self.visited_targets) - 1,
                            relevant=landmark_observation_has_treatment_authority(
                                landmark_observation_relevant, bbox
                            ),
                            positive_grounded=(
                                self._vision_landmark_observation_is_grounded(
                                    bbox
                                )
                            ),
                        )
                    # logger.info(f"LLM response: {bbox}")

                    self.visited_targets[-1].update({
                        'description': bbox.get('target', 'unknown target'),
                        'bbox': bbox,
                        'llm_reasoning': bbox.get('reasoning', ''),
                        'llm_progress': bbox.get('progress', ''),
                        'proposal_id': terminal_envelope.proposal.proposal_id,
                        'objective_id': self.task_state_store.state.objective_id,
                        'route_version': self.task_state_store.state.route_version,
                    })

                    if (
                        terminal_control is not None
                        and terminal_control.regenerate_candidate
                    ):
                        replay_disabled = (
                            self.decision_replay is not None
                            and self.decision_replay
                            .disable_after_terminal_deferral()
                        )
                        occupancy_status = self._terminal_occupancy_status(
                            current_pose
                        )
                        recovery_target = self._terminal_recovery_target(
                            occupancy_status
                        )
                        if recovery_target is not None:
                            target_map_x, target_map_y = set_navigation_target(
                                recovery_target, step=step, terminal=True
                            )
                            self._trace(
                                "terminal_geometry_target_selected",
                                target_map=[
                                    target_map_x,
                                    target_map_y,
                                ],
                                source_cell=(
                                    occupancy_status[
                                        "nearest_terminal_navigation_cell"
                                    ]
                                ),
                                distance_m=occupancy_status.get(
                                    "nearest_traversable_footprint_distance_m"
                                ),
                            )
                        else:
                            target_map_x, target_map_y = clear_navigation_target(
                                "terminal_fresh_panorama_required"
                            )
                            self._trace(
                                "terminal_directed_correction_requested",
                                correction="fresh_panorama",
                                reason="no_reliable_approach_target",
                            )
                        self._trace(
                            "terminal_stop_deferred",
                            proposal_id=(
                                terminal_envelope.proposal.proposal_id
                            ),
                            deferral_count=(
                                terminal_directive.deferral_count
                            ),
                            verification_count=(
                                terminal_directive.verification_count
                            ),
                            regenerate_candidate=(
                                terminal_directive.regenerate_candidate
                            ),
                            replay_disabled=replay_disabled,
                            attempt_count=terminal_directive.attempt_count,
                            evidence_newness_basis=list(
                                terminal_directive.evidence_newness_basis
                            ),
                            supporting_evidence_ids=list(
                                terminal_directive.supporting_evidence_ids
                            ),
                            conflicting_evidence_ids=list(
                                terminal_directive.gate_result
                                .conflicting_evidence_ids
                            ),
                            final_disposition=(
                                terminal_directive.final_disposition
                            ),
                        )
                        if (
                            self.config.DECISION_REPLAY
                            .END_AFTER_TERMINAL_DEFERRAL
                            and self.decision_replay is not None
                            and self.decision_replay.exhausted
                        ):
                            self._trace(
                                "controlled_terminal_boundary_complete",
                                proposal_id=(
                                    terminal_envelope.proposal.proposal_id
                                ),
                                replay_cursor=self.decision_replay.cursor,
                                replay_decision_count=len(
                                    self.decision_replay.decisions
                                ),
                            )
                            self._calculate_metric(infos)
                            return
                        continue
                    if (
                        terminal_control is not None
                        and terminal_control.queue_environment_stop
                    ):
                        if (
                            self
                            ._defer_terminal_for_active_visual_discriminator(
                                proposal_id=(
                                    terminal_envelope.proposal.proposal_id
                                ),
                                trace_event=(
                                    "terminal_failure_deferred_for_"
                                    "visual_discriminator"
                                ),
                            )
                        ):
                            continue
                        if not self._terminal_authority_is_current(
                            terminal_envelope.proposal,
                            self.task_state_store.state,
                            current_pose,
                        ):
                            self._trace(
                                "terminal_authority_invalidated",
                                proposal_id=(
                                    terminal_envelope.proposal.proposal_id
                                ),
                                reason="state_or_pose_changed_before_dispatch",
                            )
                            self.terminal_stop_workflow.reset_episode(
                                str(self.current_episode_id)
                            )
                            continue
                        self.terminal_failure_directive = (
                            terminal_directive
                        )
                        self.recovery_terminal_reason = (
                            terminal_directive.terminal_reason
                        )
                        self.task_state_store.queue_terminal_stop()
                        target_map_x, target_map_y = navigation_target()
                        install_terminal_snapshot(
                            terminal_envelope,
                            bbox,
                            require_terminal_evidence=True,
                            ground_todo_progress=False,
                        )
                        queue_stop()
                        self._trace(
                            "terminal_stop_budget_exhausted",
                            proposal_id=(
                                terminal_envelope.proposal.proposal_id
                            ),
                            terminal_reason=(
                                terminal_directive.terminal_reason
                            ),
                            deferral_count=(
                                terminal_directive.deferral_count
                            ),
                            verification_count=(
                                terminal_directive.verification_count
                            ),
                            attempt_count=terminal_directive.attempt_count,
                            evidence_newness_basis=list(
                                terminal_directive.evidence_newness_basis
                            ),
                            supporting_evidence_ids=list(
                                terminal_directive.supporting_evidence_ids
                            ),
                            conflicting_evidence_ids=list(
                                terminal_directive.gate_result
                                .conflicting_evidence_ids
                            ),
                            final_disposition=(
                                terminal_directive.final_disposition
                            ),
                        )
                        continue
                    if (
                        terminal_control is not None
                        and not terminal_control.accept_candidate_stop
                    ):
                        raise RuntimeError(
                            "terminal projection produced no control action"
                        )
                    if (
                        terminal_control is not None
                        and terminal_control.accept_candidate_stop
                    ):
                        if self._defer_terminal_for_active_visual_discriminator(
                            proposal_id=(
                                terminal_envelope.proposal.proposal_id
                            ),
                            trace_event=(
                                "terminal_stop_deferred_for_"
                                "visual_discriminator"
                            ),
                        ):
                            continue
                        if not self._terminal_authority_is_current(
                            terminal_envelope.proposal,
                            self.task_state_store.state,
                            current_pose,
                        ):
                            self._trace(
                                "terminal_authority_invalidated",
                                proposal_id=(
                                    terminal_envelope.proposal.proposal_id
                                ),
                                reason="state_or_pose_changed_before_dispatch",
                            )
                            self.terminal_stop_workflow.reset_episode(
                                str(self.current_episode_id)
                            )
                            continue
                        dialogue_stop_accepted = (
                            self._validate_dialogue_stop_proposal(
                                bbox,
                                goal_region_supported=True,
                            )
                        )
                    dialogue_stop_accepted = (
                        dialogue_stop_accepted
                        if dialogue_stop_accepted is not None
                        else self._validate_dialogue_stop_proposal(bbox)
                    )
                    if self._should_queue_stop(
                        bbox,
                        terminal_envelope.proposal.action,
                        dialogue_stop_accepted,
                    ):
                        # Execute the accepted terminal decision directly on
                        # the next loop iteration. Do not project the STOP
                        # bbox into a new navigation target.
                        self.task_state_store.queue_terminal_stop()
                        target_map_x, target_map_y = navigation_target()
                        install_terminal_snapshot(
                            terminal_envelope,
                            bbox,
                            require_terminal_evidence=(
                                self._terminal_stop_has_grounding_authority(
                                    terminal_control
                                )
                            ),
                            ground_todo_progress=(
                                self._terminal_stop_has_grounding_authority(
                                    terminal_control
                                )
                            ),
                        )
                        queue_stop()
                        if (
                            self.dialogue_recovery is not None
                            and self.dialogue_recovery.active_fact_status
                            == "confirmed"
                        ):
                            self.recovery_stop_executed = True
                        self._trace(
                            "stop_action_queued",
                            reason="accepted_model_stop",
                            final_disposition=(
                                terminal_directive.final_disposition
                                if terminal_directive is not None
                                else None
                            ),
                            supporting_evidence_ids=(
                                list(terminal_directive.supporting_evidence_ids)
                                if terminal_directive is not None
                                else []
                            ),
                            conflicting_evidence_ids=(
                                list(
                                    terminal_directive.gate_result
                                    .conflicting_evidence_ids
                                )
                                if terminal_directive is not None
                                else []
                            ),
                            clarification_landmark_visibility=bbox.get(
                                "clarification_landmark_visibility",
                                "unknown",
                            ),
                        )
                        continue
                    elif bbox.get('action', 'NAVIGATE') == 'STOP':
                        bbox['action'] = 'NAVIGATE'
                        bbox['target'] = (
                            'continue gathering evidence after failed '
                            'clarification validation'
                        )

                    depth_image = self._preprocess_depth(obs[0]['depth'], 0.1, 5.0) / 100.0
                    coords, selected_depth = self._select_bbox_target_pixel(
                        bbox, depth_image, max_depth=5.0
                    )
                    self._trace(
                        "bbox_depth_pixel_selected", pixel=list(coords),
                        selected_depth_m=selected_depth,
                    )
                    replay_invalid_depth_target = None
                    if selected_depth is None:
                        replay_invalid_depth_target = (
                            self._legacy_replay_invalid_depth_target()
                        )
                    if (
                        selected_depth is None
                        and replay_invalid_depth_target is None
                    ):
                        self._trace(
                            "visual_target_depth_unavailable",
                            pixel=list(coords),
                            target=bbox.get("target"),
                        )
                        target_map_x, target_map_y = clear_navigation_target(
                            "visual_target_depth_unavailable"
                        )
                        continue

                    # Convert pixel to map position
                    # Note that we don't want the target position untraversible, thus we reduce depth and make the target closer to the agent if so
                    while True:
                        target = replay_invalid_depth_target
                        if target is None:
                            target = get_world_xz_from_pixel(
                                pixel_coords=coords,
                                depth_image=depth_image,
                                full_pose=current_pose,
                                camera_intrinsics=self._get_camera_intrinsics(),
                            )
                        if target is None:
                            replay_invalid_depth_target = (
                                self._legacy_replay_invalid_depth_target()
                            )
                            target = replay_invalid_depth_target
                            if target is None:
                                self._trace(
                                    "visual_target_depth_exhausted",
                                    pixel=list(coords),
                                    target=bbox.get("target"),
                                )
                                target_map_x, target_map_y = clear_navigation_target(
                                    "visual_target_depth_exhausted"
                                )
                                break
                        if replay_invalid_depth_target is not None:
                            self._trace(
                                "replay_legacy_invalid_depth_projection",
                                pixel=list(coords),
                                world_xz=target,
                            )
                        target_cell = self.task_state_store.pose_to_grid_cell(
                            (float(target[0]), float(target[1]), 0.0),
                            map_resolution_cm=self.resolution,
                            map_shape=tuple(self.map_shape),
                        )
                        if target_cell is None:
                            self._trace(
                                "visual_target_outside_canonical_map",
                                pixel=list(coords),
                                world_xz=target,
                            )
                            if replay_invalid_depth_target is not None:
                                target_map_x, target_map_y = clear_navigation_target(
                                    "visual_target_outside_map"
                                )
                                break
                            reduced_depth = self._reduce_visual_projection_depth(
                                depth_image
                            )
                            if reduced_depth is None:
                                self._trace(
                                    "visual_target_depth_exhausted",
                                    pixel=list(coords),
                                    target=bbox.get("target"),
                                )
                                target_map_x, target_map_y = clear_navigation_target(
                                    "visual_target_depth_exhausted"
                                )
                                break
                            depth_image = reduced_depth
                            self._trace(
                                "visual_target_outside_map_depth_reduced",
                                pixel=list(coords),
                                next_depth_m=float(depth_image[coords[1], coords[0]]),
                            )
                            continue
                        if (
                            replay_invalid_depth_target is None
                            and not self._visual_target_has_execution_margin(
                                target_cell,
                                map_shape=tuple(self.map_shape),
                                map_resolution_cm=self.resolution,
                                agent_radius_m=float(
                                    self.config.TASK_CONFIG.SIMULATOR.AGENT_0.RADIUS
                                ),
                                forward_step_m=float(
                                    self.config.TASK_CONFIG.SIMULATOR.FORWARD_STEP_SIZE
                                ),
                            )
                        ):
                            self._trace(
                                "visual_target_insufficient_execution_margin",
                                pixel=list(coords),
                                target_map=[int(target_cell[1]), int(target_cell[0])],
                            )
                            reduced_depth = self._reduce_visual_projection_depth(
                                depth_image
                            )
                            if reduced_depth is None:
                                self._trace(
                                    "visual_target_depth_exhausted",
                                    pixel=list(coords),
                                    target=bbox.get("target"),
                                )
                                target_map_x, target_map_y = clear_navigation_target(
                                    "visual_target_depth_exhausted"
                                )
                                break
                            depth_image = reduced_depth
                            self._trace(
                                "visual_target_execution_margin_depth_reduced",
                                pixel=list(coords),
                                next_depth_m=float(depth_image[coords[1], coords[0]]),
                            )
                            continue
                        new_target_y, new_target_x = target_cell

                        pending_visual_request = (
                            self.task_state_store.state
                            .visual_coverage_pending_request
                        )
                        nbv_original_target = None
                        nbv_original_distance = None
                        nbv_max_distance = None
                        if (
                            pending_visual_request is not None
                            and pending_visual_request.get("kind")
                            == "local_next_best_view"
                        ):
                            nbv_max_distance = int(
                                self.config.ATOMIC_VISUAL_VERIFICATION
                                .POSITION_BUCKET_CELLS
                            )
                            nbv_original_target = (new_target_x, new_target_y)
                            (
                                (new_target_x, new_target_y),
                                nbv_original_distance,
                                nbv_was_bounded,
                            ) = self._bound_local_nbv_target(
                                agent_xy=(agent_map_x, agent_map_y),
                                target_xy=nbv_original_target,
                                max_distance_cells=nbv_max_distance,
                            )
                            if nbv_was_bounded:
                                self._trace(
                                    "visual_reobservation_target_bounded",
                                    origin_agent_map=[agent_map_x, agent_map_y],
                                    original_target_map=list(nbv_original_target),
                                    bounded_target_map=[
                                        new_target_x, new_target_y
                                    ],
                                    original_distance_cells=(
                                        nbv_original_distance
                                    ),
                                    max_distance_cells=nbv_max_distance,
                                )

                        if self.traversable[new_target_y, new_target_x] == 1 or depth_image.max() < 0.1:
                            target_map_x, target_map_y = set_navigation_target(
                                (new_target_x, new_target_y), step=step
                            )
                            if target_map_x is None or target_map_y is None:
                                break
                            pending_visual_request = (
                                self.task_state_store.state
                                .visual_coverage_pending_request
                            )
                            if (
                                pending_visual_request is not None
                                and pending_visual_request.get("kind")
                                == "local_next_best_view"
                            ):
                                self._bind_pending_local_nbv_navigation(
                                    agent_map=(agent_map_x, agent_map_y),
                                    target_map=(target_map_x, target_map_y),
                                )
                            # logger.info(f"Target set at map coordinates: ({target_map_x}, {target_map_y}) at step {step}")

                            waypoint = np.array([target_map_y, target_map_x])
                            navigation_action = self.policy._get_action(
                                current_pose, waypoint, full_map[0], self.traversable,
                                self.collision_map, step, self.current_episode_id,
                                self.detected_classes, search_destination
                            )
                            self._trace("visual_target_projected", pixel=list(coords), world_xz=target, target_map=[target_map_x, target_map_y], traversable=bool(self.traversable[new_target_y, new_target_x]), planner_action=int(navigation_action), planner=getattr(self.policy, "last_action_debug", None))
                            if self._navigation_planner_stop_requires_reobservation(
                                navigation_action
                            ):
                                self._trace(
                                    "navigation_target_reached",
                                    target_map=[target_map_x, target_map_y],
                                    agent_map=[agent_map_x, agent_map_y],
                                    terminal_verification_active=(
                                        self.pending_terminal_verification_request
                                        is not None
                                    ),
                                )
                                target_map_x, target_map_y = clear_navigation_target(
                                    "planner_stop_after_target_selection"
                                )
                            else:
                                action_list.append(navigation_action)
                            # logger.info(f"Added initial navigation action: {navigation_action}")
                            break
                        depth_image = depth_image - 0.1

                    # logger.info("Step 2 completed: Target acquired from LLM")

                # Step 3: Have target -> navigate
                elif target_map_x is not None and target_map_y is not None and not action_list:
                    # logger.info(f"Step 3: Continuing navigation to target ({target_map_x}, {target_map_y})")
                    self._bind_pending_local_nbv_navigation(
                        agent_map=(agent_map_x, agent_map_y),
                        target_map=(target_map_x, target_map_y),
                    )
                    if (
                        self.visual_reobservation_workflow
                        .navigation_action_budget_exhausted(
                            current_action_count=(
                                self.navigation_action_count
                            )
                        )
                    ):
                        pending_request = (
                            self.task_state_store.state
                            .visual_coverage_pending_request or {}
                        )
                        navigation_start_action_count = pending_request.get(
                            "navigation_start_action_count"
                        )
                        navigation_actions_used = (
                            self.navigation_action_count
                            - int(navigation_start_action_count)
                            if navigation_start_action_count is not None
                            else None
                        )
                        attempts, exhausted = (
                            self.visual_reobservation_workflow
                            .defer_pending_position(
                                exhausted_reason=(
                                    "next_best_view_navigation_budget_exhausted"
                                )
                            )
                        )
                        self._trace(
                            "visual_reobservation_navigation_budget_exhausted",
                            target_map=[target_map_x, target_map_y],
                            navigation_action_count=(
                                self.navigation_action_count
                            ),
                            max_navigation_actions=(
                                self.visual_reobservation_workflow
                                .MAX_NAVIGATION_ACTIONS_TOTAL
                            ),
                            navigation_start_action_count=(
                                navigation_start_action_count
                            ),
                            navigation_actions_used=navigation_actions_used,
                            deferred_attempts=attempts,
                            exhausted=exhausted,
                        )
                        target_map_x, target_map_y = clear_navigation_target(
                            "visual_reobservation_navigation_budget_exhausted"
                        )
                        if exhausted:
                            self._trace(
                                "visual_source_unavailable",
                                reason="next_best_view_navigation_budget_exhausted",
                            )
                            self._assess_bounded_landmark_beliefs()
                        continue
                    waypoint = np.array([target_map_y, target_map_x])
                    navigation_action = self.policy._get_action(
                        current_pose, waypoint, full_map[0], self.traversable,
                        self.collision_map, step, self.current_episode_id,
                        self.detected_classes, search_destination
                    )
                    if self._navigation_planner_stop_requires_reobservation(
                        navigation_action
                    ):
                        self._trace(
                            "navigation_target_reached",
                            target_map=[target_map_x, target_map_y],
                            agent_map=[agent_map_x, agent_map_y],
                            terminal_verification_active=(
                                self.task_state_store.state.navigation_runtime.phase
                                is NavigationPhase.TERMINAL_NAVIGATING
                                or self.pending_terminal_verification_request
                                is not None
                            ),
                        )
                        target_map_x, target_map_y = clear_navigation_target(
                            "planner_stop_during_navigation"
                        )
                    else:
                        action_list.append(navigation_action)
                    self._trace("planner_action", reason="continue_to_visual_target", target_map=[target_map_x, target_map_y], action=int(navigation_action), planner=getattr(self.policy, "last_action_debug", None))
                    # logger.info(f"Added navigation action: {navigation_action}")


            if action_list:
                # =================================================================
                # 3. ACT for step N
                #
                # =================================================================
                self._action = action_list[0]
                action_list.pop(0)
                actions = [{"action": self._action}]
                self._trace("action_execute", action=int(self._action), action_name=["STOP", "MOVE_FORWARD", "TURN_LEFT", "TURN_RIGHT"][int(self._action)] if int(self._action) in range(4) else "UNKNOWN", pose_before=current_pose, remaining_queue=list(action_list))
                if int(self._action) != 0:
                    self.navigation_action_count += 1
                if int(self._action) == 1:
                    self.navigation_translation_count += 1

                # logger.info(f'Action actually performed: {self._action}')

                # 执行
                prepared_command = (
                    queued_stop_command
                    if int(self._action) == int(HabitatSimActions.STOP)
                    else None
                )
                outputs = self._execute_environment_actions(
                    actions,
                    prepared_command=prepared_command,
                )
                if prepared_command is not None:
                    queued_stop_command = None

                # =================================================================
                # 4. UPDATE for step N+1
                #
                # =================================================================
                '''
                新的观测 obs
                是否结束 dones
                环境信息 infos
                '''
                obs, _, dones, infos = [list(x) for x in zip(*outputs)]
                # logger.info('Sensor pose', obs[0]['sensor_pose'])

                if not dones[0]:
                    batch_obs = self._batch_obs(obs)
                    poses = torch.from_numpy(np.array([item['sensor_pose'] for item in obs])).float().to(self.device)
                    self.mapping_module(batch_obs, poses, self.current_step)
                    full_map, full_pose, one_step_full_map = \
                        self.mapping_module.update_map(step, self.detected_classes, self.current_episode_id)
                    self.mapping_module.one_step_full_map.fill_(0.)
                    self.mapping_module.one_step_local_map.fill_(0.)

                    self.traversable, self.floor, self.frontiers = self._process_map(step, full_map[0])
                    self.one_step_floor = self._process_one_step_floor(one_step_full_map[0])

                    last_pose = current_pose
                    current_pose = full_pose[0]
                    if last_pose is not None and current_pose is not None:
                        displacement = calculate_displacement(last_pose, current_pose, self.resolution)
                        if self._action == HabitatSimActions.MOVE_FORWARD:
                            if displacement < self.task_state_store.metric_distance_to_cells(
                                0.2,
                                map_resolution_cm=self.resolution,
                            ):
                                collided += 1
                            else:
                                collided = 0
                        else:
                            collided = 0
                        if collided >= 30:
                            fname = os.path.join(self.config.EVAL_CKPT_PATH_DIR,
                                                 f"r{self.local_rank}_w{self.world_size}_collision_stuck.txt")
                            with open(fname, "a") as f:
                                f.writelines(
                                    f"id: {str(self.current_episode_id)}; step: {str(step)}; collided: {str(collided)}\n")
                        self._trace("action_result", action=int(self._action), pose_after=current_pose, displacement_map_cells=float(displacement), consecutive_low_displacement=int(collided), done=False)
                        if (
                            self._action == HabitatSimActions.MOVE_FORWARD
                            and self.task_state_store.state.navigation_runtime.phase
                            is NavigationPhase.TERMINAL_NAVIGATING
                            and target_map_x is not None
                            and target_map_y is not None
                        ):
                            translated_cell = (
                                self.task_state_store.pose_to_grid_cell(
                                    current_pose,
                                    map_resolution_cm=self.resolution,
                                    map_shape=tuple(self.map_shape),
                                )
                            )
                            if translated_cell is not None:
                                translated_row, translated_column = (
                                    translated_cell
                                )
                                runtime = self.task_state_store.record_navigation_translation(
                                    (translated_column, translated_row)
                                )
                            else:
                                runtime = self.task_state_store.state.navigation_runtime
                            if self.task_state_store.navigation_replan_reason(
                                consecutive_low_displacement=collided,
                                collision_threshold=self.collision_replan_threshold,
                            ) == "terminal_two_cell_cycle":
                                self._trace(
                                    "terminal_navigation_cycle_detected",
                                    target_map=[target_map_x, target_map_y],
                                    translation_cells=list(
                                        runtime.translation_cells
                                    ),
                                )

                    current_action = self._action
                    if last_pose is not None and current_action is not None and current_action == 1:
                        collision_map = collision_check_fmm(last_pose, current_pose, self.resolution,
                                                            self.mapping_module.map_shape)
                        self.collision_map = np.logical_or(self.collision_map, collision_map)
                    obstacle_signature = hashlib.sha256(
                        np.ascontiguousarray(
                            self.collision_map, dtype=np.uint8
                        ).tobytes()
                    ).hexdigest()
                    self.task_state_store.record_spatial_revision(
                        obstacle_signature
                    )
                    self.traversable[self.collision_map == 1] = 0
                else:
                    self._trace("action_result", action=int(self._action), done=True)
                    self._calculate_metric(infos)
                    return
            else:
                pass
        self._calculate_metric(infos)

    def eval(self):
        self._set_eval_config()
        self._init_envs()
        self._collect_val_traj()
        self._initialize_policy()
        self.agent.reset()


        if self.config.EVAL.EPISODE_COUNT == -1:
            eps_to_eval = sum(self.envs.number_of_episodes)
        else:
            eps_to_eval = min(self.config.EVAL.EPISODE_COUNT, sum(self.envs.number_of_episodes))

        self.state_eps = {}
        t1 = time.time()
        for i in tqdm(range(eps_to_eval)):
            self.rollout() # 模拟
            self.reset()

        self.envs.close()

        logger.info("=== FINAL MODEL USAGE STATISTICS ===")
        final_stats = self.agent.model.print_usage_stats()

        split = self.config.TASK_CONFIG.DATASET.SPLIT
        fname = os.path.join(self.config.EVAL_CKPT_PATH_DIR,
                             f"stats_ep_ckpt_{split}_r{self.local_rank}_w{self.world_size}.json"
                             )
        with open(fname, "w") as f:
            json.dump(self.state_eps, f, indent=2)

        stats_fname = os.path.join(self.config.EVAL_CKPT_PATH_DIR,
                                   f"model_usage_stats_{split}_r{self.local_rank}_w{self.world_size}.json")
        with open(stats_fname, "w") as f:
            json.dump(final_stats, f, indent=2)
        logger.info(f"Model usage statistics saved to: {stats_fname}")

        t2 = time.time()
        logger.info(f"time: {t2 - t1}s")
        logger.info("test time: %d", t2 - t1)


def merge_model_usage_stats(stats_dir, split="val_unseen"):
    import glob
    import json

    pattern = os.path.join(stats_dir, f"model_usage_stats_{split}_r*_w*.json")
    stat_files = glob.glob(pattern)

    if not stat_files:
        print(f"No model usage stat files found in {stats_dir} with pattern {pattern}")
        return

    merged_stats = {
        'la': {
            'calls': 0,
            'input_tokens': 0,
            'output_tokens': 0,
            'total_tokens': 0
        },
        'va': {
            'calls': 0,
            'input_tokens': 0,
            'output_tokens': 0,
            'total_tokens': 0
        },
        'total_calls': 0,
        'total_tokens': 0,
        'num_processes': 0,
        'process_stats': []
    }

    for stat_file in stat_files:
        try:
            with open(stat_file, 'r') as f:
                stats = json.load(f)

            merged_stats['la']['calls'] += stats['la']['calls']
            merged_stats['la']['input_tokens'] += stats['la']['input_tokens']
            merged_stats['la']['output_tokens'] += stats['la']['output_tokens']
            merged_stats['la']['total_tokens'] += stats['la']['total_tokens']

            merged_stats['va']['calls'] += stats['va']['calls']
            merged_stats['va']['input_tokens'] += stats['va']['input_tokens']
            merged_stats['va']['output_tokens'] += stats['va']['output_tokens']
            merged_stats['va']['total_tokens'] += stats['va']['total_tokens']

            merged_stats['total_calls'] += stats['total_calls']
            merged_stats['total_tokens'] += stats['total_tokens']
            merged_stats['num_processes'] += 1

            process_info = {
                'file': os.path.basename(stat_file),
                'stats': stats
            }
            merged_stats['process_stats'].append(process_info)

            print(f"Loaded stats from: {stat_file}")

        except Exception as e:
            print(f"Error loading {stat_file}: {e}")

    merged_file = os.path.join(stats_dir, f"merged_model_usage_stats_{split}.json")
    with open(merged_file, 'w') as f:
        json.dump(merged_stats, f, indent=2)

    print("=== MERGED MODEL USAGE STATISTICS ===")
    print(f"Number of processes: {merged_stats['num_processes']}")
    print(f"Language Action Model:")
    print(f"  - Total calls: {merged_stats['la']['calls']:,}")
    print(f"  - Total input tokens: {merged_stats['la']['input_tokens']:,}")
    print(f"  - Total output tokens: {merged_stats['la']['output_tokens']:,}")
    print(f"  - Total tokens: {merged_stats['la']['total_tokens']:,}")
    print(f"Vision Action Model:")
    print(f"  - Total calls: {merged_stats['va']['calls']:,}")
    print(f"  - Total input tokens: {merged_stats['va']['input_tokens']:,}")
    print(f"  - Total output tokens: {merged_stats['va']['output_tokens']:,}")
    print(f"  - Total tokens: {merged_stats['va']['total_tokens']:,}")
    print(f"OVERALL TOTAL:")
    print(f"  - Total calls: {merged_stats['total_calls']:,}")
    print(f"  - Total tokens: {merged_stats['total_tokens']:,}")
    print(f"Merged statistics saved to: {merged_file}")
    print("=====================================")

    return merged_stats
