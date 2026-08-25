
LA_PROMPT_BACKTRACK = """Based on the navigation history, current 4-directional views, and TODO list, decide the next action.

Current TODO List:
{todo_list}

Expected landmark under evaluation: {expected_landmark}

Mismatch recovery context:
{mismatch_recovery_context}

Terminal verification context:
{terminal_verification_context}

Available waypoints for backtracking:
{waypoint_list}

Choose one of these actions:
1. navigate to forward - continue straight ahead
2. navigate to left - turn left and go forward  
3. navigate to right - turn right and go forward
4. navigate to behind - turn around and go forward
5. backtrack to <waypoint_id> - return to a previous waypoint

Response format (JSON):
{{
    "progress_analysis": "<assessment of current progress toward instruction completion>",
    "reasoning_todo": "<which TODO items changed and why>",
    "todo_updates": [{{"index": 0, "status": "completed", "result": "<confirming observation>"}}],
    "reasoning_action": "<explanation of chosen action>",
    "expected_landmark_visibility": "<observed|not_observed|unknown>",
    "clarification_landmark_visibility": "<observed|not_observed|unknown>",
    "action": "navigate to forward|left|right|behind" or "backtrack to <waypoint_id>",
}}

Guidelines:
- Review every TODO item; use an empty todo_updates list when nothing changes
- Only mark an item completed when a concrete observation confirms it
- Preserve the ordered route into the final landmark. A visible replacement
  landmark cannot by itself prove that the immediately preceding room,
  doorway, or turn TODO was completed
- Apply strict TODO ordering only when mismatch recovery context explicitly
  includes ordered_route_rule; otherwise use ordinary navigation TODO updates
- Consider instruction completion progress
- Backtrack only if current path seems unproductive or dead-end
- Choose direction that best advances toward goal
- Judge expected_landmark_visibility from all four current views; return unknown
  when the expected landmark is none or the views cannot test it
- Use observed only for a directly visible object whose stated identity and
  visual attributes match the expected landmark. Do not infer a match from its
  expected location, from a similar object, or by assuming lighting changed a
  mismatched color
- When mismatch recovery context contains a provisional replacement landmark,
  judge clarification_landmark_visibility for that replacement independently.
  Return unknown when no provisional replacement exists
"""

LA_PROMPT_NO_BACKTRACK = """Based on the navigation history, current 4-directional views, and TODO list, decide the next navigation direction.

Current TODO List:
{todo_list}

Expected landmark under evaluation: {expected_landmark}

Mismatch recovery context:
{mismatch_recovery_context}

Terminal verification context:
{terminal_verification_context}

Choose the best direction:
1. navigate to forward - continue straight ahead
2. navigate to left - turn left and go forward
3. navigate to right - turn right and go forward  
4. navigate to behind - turn around and go forward

Response format (JSON):
{{
    "progress_analysis": "<assessment of current progress toward instruction completion>",
    "reasoning_todo": "<which TODO items changed and why>",
    "todo_updates": [{{"index": 0, "status": "completed", "result": "<confirming observation>"}}],
    "reasoning_action": "<explanation of chosen direction>",
    "expected_landmark_visibility": "<observed|not_observed|unknown>",
    "clarification_landmark_visibility": "<observed|not_observed|unknown>",
    "action": "navigate to forward|left|right|behind",
}}

Guidelines:
- Review every TODO item; use an empty todo_updates list when nothing changes
- Only mark an item completed when a concrete observation confirms it
- Preserve the ordered route into the final landmark. A visible replacement
  landmark cannot by itself prove that the immediately preceding room,
  doorway, or turn TODO was completed
- Apply strict TODO ordering only when mismatch recovery context explicitly
  includes ordered_route_rule; otherwise use ordinary navigation TODO updates
- Consider instruction completion progress
- Choose direction that best advances toward goal
- Look for relevant objects and clear paths
- Judge expected_landmark_visibility from all four current views; return unknown
  when the expected landmark is none or the views cannot test it
- Use observed only for a directly visible object whose stated identity and
  visual attributes match the expected landmark. Do not infer a match from its
  expected location, from a similar object, or by assuming lighting changed a
  mismatched color
- When mismatch recovery context contains a provisional replacement landmark,
  judge clarification_landmark_visibility for that replacement independently.
  Return unknown when no provisional replacement exists
- Terminal verification context is read-only evidence guidance. When present,
  choose the navigation action that best gathers the missing predicates; it
  does not prescribe a direction
"""

LA_PROMPT_TODO_GENERATOR = """Break this navigation instruction into a short ordered TODO list:
"{instruction}"

Return only JSON:
{{
    "todos": [
        {{"content": "<observable navigation sub-goal>", "status": "pending", "result": ""}}
    ]
}}

Keep the original order and use concrete, visually verifiable sub-goals."""


VA_PROMPT = """Navigation Task: "{instruction}"

Current situation:
- Step: {current_step}
- Image size: {width}x{height} pixels{visited_targets_str}{progress_info}
- Bounding-box coordinate convention: {bbox_coordinate_instruction}
- Expected landmark under evaluation: {expected_landmark}
- Mismatch recovery context: {mismatch_recovery_context}
- Terminal verification context: {terminal_verification_context}

Your task:
1. Analyze at what stage the current instruction has been completed and what should be done next
2. Identify the most relevant target object/area for what you should do next. Specify ONLY ONE. And it should not be too close to you.
3. Decide if the robot should STOP (if task is completed or very close to final goal)

Response format (JSON):
{{
    "progress": "<assessment of how close to completing the instruction>",
    "reasoning": "<brief explanation of decision>",
    "action": "NAVIGATE" or "STOP",
    "bbox_2d": [x1, y1, x2, y2],
    "target": "<description of target object>",
    "expected_landmark_visibility": "<observed|not_observed|unknown>",
    "clarification_landmark_visibility": "<observed|not_observed|unknown>"
}}

Guidelines:
- If you see the final destination mentioned in instruction, consider STOP action
- If already very close to the goal object, choose STOP
- If still need to navigate, choose NAVIGATE and provide bounding box of next target
- Follow the stated bounding-box coordinate convention exactly; do not mix normalized and pixel coordinates
- Target description should be specific and clear
- Consider the instruction completion progress based on visited targets
- Use the progress analysis to inform your decision
- For expected_landmark_visibility, use observed only when the expected landmark
  is visibly present in this image, not_observed when the image is relevant and
  the landmark is visibly absent, and unknown when the view cannot test it
- An observed landmark must directly match its stated identity and visual
  attributes. Do not reinterpret a different-colored or merely similar object
  as the landmark because of lighting, expected location, or task context
- When mismatch recovery context contains a provisional replacement landmark,
  judge clarification_landmark_visibility for that replacement independently.
  Return unknown when no provisional replacement exists
- When terminal verification context names a canonical goal region, reuse that
  exact label in any later STOP payload. The context identifies missing
  evidence but never requires STOP or prescribes a navigation target"""


TERMINAL_EVIDENCE_VA_SUFFIX = """

Terminal STOP evidence (required only when action is STOP):
- Return a nested "terminal_evidence" object with exactly these fields:
  "landmark_label", "landmark_visible", "landmark_bbox_2d",
  "goal_region_label", "goal_region_visible", "goal_region_bbox_2d", and
  "image_alone_proves_agent_in_goal_region".
- The two visibility fields and
  "image_alone_proves_agent_in_goal_region" must be JSON booleans.
- Both bounding boxes must use normalized [x1, y1, x2, y2] coordinates in
  the inclusive 0..1000 range, independent of the main bbox convention.
- When an entity is not visible, set its visibility to false and its bbox
  field to JSON null; never use [0, 0, 0, 0] as a sentinel.
- Labels must be non-empty strings. Report only directly visible evidence;
  do not infer visibility or goal-region occupancy from the instruction.
- The landmark is the destination object. The goal region is a distinct,
  visible, navigable standing or floor surface in front of that object.
  Never reuse the landmark label as the goal-region label, and never copy the
  landmark bounding box into the goal-region bounding box.
- R4 v1 never accepts image-only positive agent occupancy: always set
  "image_alone_proves_agent_in_goal_region" to false. Geometry supplies the
  separate occupancy evidence.
- When action is STOP, "target" must exactly equal
  "terminal_evidence.goal_region_label".
- When action is NAVIGATE, omit "terminal_evidence"."""


def terminal_evidence_va_suffix(enabled: bool) -> str:
    """Return the opt-in terminal evidence prompt extension."""
    return TERMINAL_EVIDENCE_VA_SUFFIX if enabled else ""


def terminal_verification_prompt_context(
    request=None,
    canonical_goal_region_label=None,
    intervening_movement_observed=False,
    current_occupancy_status=None,
) -> str:
    """Format a bounded verification request as read-only model context."""
    if request is None:
        return "No terminal verification is pending."
    predicates = ", ".join(request.required_predicates)
    reasons = ", ".join(request.reason_codes)
    movement_instruction = (
        "At least one environment movement has occurred since the deferred "
        "STOP, so evaluate the new observation normally."
        if intervening_movement_observed
        else
        "No environment movement has occurred since the deferred STOP. "
        "The next VA must choose NAVIGATE and select an ordinary visible "
        "target beyond the current position; repeating STOP cannot provide "
        "new occupancy or continuity evidence."
    )
    occupancy_instruction = ""
    if current_occupancy_status is not None:
        relation = current_occupancy_status["relation"]
        reason = current_occupancy_status["reason"]
        occupancy_instruction = (
            " A read-only geometry check against the retained canonical "
            f"footprint currently reports agent_in_goal_region={relation} "
            f"({reason}). This reports one predicate only; it does not "
            "authorize STOP or prescribe a navigation action."
        )
    return (
        f"Request {request.request_id} is pending for canonical goal region "
        f'"{canonical_goal_region_label}". Missing or conflicting predicates: '
        f"{predicates}. Gate reasons: {reasons}. Choose the best ordinary "
        "navigation decision to gather evidence; this context does not "
        "prescribe movement. If a later VA proposes STOP, its target and "
        "terminal_evidence.goal_region_label must exactly reuse the canonical "
        "goal-region label. For the final TODO, the confirmed replacement "
        "landmark in mismatch recovery context replaces the unreliable "
        "original landmark. If current observations concretely confirm that "
        "the agent is standing in the canonical goal region, mark that TODO "
        "completed in todo_updates; otherwise do not claim that the agent has "
        "reached or is standing in that region."
        f"{occupancy_instruction} {movement_instruction}"
    )


TERMINAL_VERIFICATION_NAVIGATE_CORRECTION = (
    "Your STOP is invalid because no environment movement occurred after "
    "the deferred STOP. Return a corrected JSON decision with action "
    "NAVIGATE and one ordinary visible target beyond the current position. "
    "Do not include terminal_evidence."
)

TERMINAL_VERIFICATION_TODO_CORRECTION = (
    "Your STOP is invalid because the preceding language decision has not "
    "committed the final TODO as completed. Return a corrected JSON decision "
    "with action NAVIGATE and one ordinary visible target beyond the current "
    "position. Do not include terminal_evidence."
)

TERMINAL_VERIFICATION_LA_COMMIT_CORRECTION = (
    "Your response reports the confirmed replacement landmark as observed "
    "while the exact retained-footprint check reports "
    "agent_in_goal_region=supports. These are concrete observations for the "
    "canonical final TODO. Return one corrected JSON decision that marks the "
    "final TODO completed in todo_updates with a concrete result. This state "
    "commitment does not require STOP and does not prescribe a direction."
)


def terminal_verification_la_commit_is_valid(
    response,
    *,
    final_todo_index,
    occupancy_supported=False,
) -> bool:
    """Require an explicit LA state commit when its evidence is complete."""
    if not occupancy_supported:
        return True
    if (
        str(
            response.get(
                "clarification_landmark_visibility",
                "unknown",
            )
        ).strip().lower()
        != "observed"
    ):
        return True
    updates = response.get("todo_updates", [])
    return any(
        isinstance(update, dict)
        and update.get("index") == final_todo_index
        and update.get("status") == "completed"
        and bool(str(update.get("result", "")).strip())
        for update in updates
    )


def terminal_verification_action_is_valid(
    action,
    requires_navigation=False,
    final_todo_completed=True,
    has_terminal_evidence=False,
) -> bool:
    """Reject STOP that violates pending terminal-verification state."""
    if str(action).strip().upper() != "STOP":
        return True
    if requires_navigation:
        return False
    return final_todo_completed or has_terminal_evidence
