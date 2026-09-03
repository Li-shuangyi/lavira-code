import re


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
    "search_region": "<current room or local area selected by this language action>",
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
- TODO ordering is global: a completed route stage requires all prior stages
  completed previously or earlier in the same evidence-bearing update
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

ATOMIC_LANDMARK_PROMPT = """Judge only whether the landmark is visible in this current view.

Landmark: {landmark}
Language-defined search region: {search_region}
View heading: {heading_sector}

Return exactly one token and nothing else:
observed | not_observed | unknown_not_testable | unknown_ambiguous

Use observed only when the landmark is directly visible and identifiable.
Use not_observed when this is a clear view inside the stated search region and
the landmark is absent from the visible sector. This is a local visual claim;
it does not claim that the landmark is absent from the whole room.
Use unknown/not_testable only when this view is outside the search region or
image quality, distance, or occlusion prevents testing the visible sector.
Use unknown/ambiguous only for a visible but identity-ambiguous candidate.
Do not propose navigation, a target, TODO progress, Ask, or STOP."""

ATOMIC_LANDMARK_GROUNDING_PROMPT = """You classified the landmark as observed.
Ground that exact landmark in the same image. Return exactly one JSON object:
{{"landmark_label": "{landmark}", "landmark_bbox_2d": [x1, y1, x2, y2]}}

Coordinates must be normalized integers from 0 to 1000 with positive area.
If the exact landmark cannot be localized, return exactly:
{{"landmark_label": null, "landmark_bbox_2d": null}}
Do not return navigation, TODO, Ask, STOP, markdown, or explanation."""

ATOMIC_LANDMARK_CROP_VERIFICATION_PROMPT = """Decide whether the object inside
the red proposed box is exactly the requested landmark. Use the full scene only
to understand what the boxed structure is, and the crop to inspect its visual
identity. The proposal is not evidence and may be wrong. Do not trust any
earlier classification or location proposal.

Exact landmark identity: {landmark}

Return exactly one token and nothing else:
confirmed | rejected | unknown_ambiguous

Use confirmed only when the two views together show unmistakable defining
visual features of that exact landmark. A generic structure, similar object,
architectural surface, cabinet, counter, shelf, television unit, expected
location, or scene context is not enough. Use rejected when it is another
object, and unknown_ambiguous when the views cannot establish exact identity.
Do not return a bbox, navigation, TODO, Ask, STOP, or explanation."""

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
    "search_region": "<current room or local area selected by this language action>",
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
- TODO ordering is global: a completed route stage requires all prior stages
  completed previously or earlier in the same evidence-bearing update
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
    "expected_landmark_unknown_reason": "<not_testable|ambiguous|null>",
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
- When expected_landmark_visibility is unknown, return not_testable when the
  landmark is outside or untestable in this view, or ambiguous when a visible
  candidate cannot be identified reliably. Otherwise return null for
  expected_landmark_unknown_reason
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
    "Your STOP is evidence-neutral while the final TODO is still pending. "
    "Return one corrected JSON decision for the same image. If the current "
    "view directly supports the intended STOP, preserve action STOP and add "
    "the complete required terminal_evidence object; the downstream terminal "
    "gate will independently validate that evidence and may ground only the "
    "final TODO after every predecessor is complete. Otherwise return action "
    "NAVIGATE with one ordinary visible target beyond the current position "
    "and omit terminal_evidence."
)

TERMINAL_VERIFICATION_LA_COMMIT_CORRECTION = (
    "Your response reports the confirmed replacement landmark as observed "
    "while the exact retained-footprint check reports "
    "agent_in_goal_region=supports. These are concrete observations for the "
    "canonical final TODO. Return one corrected JSON decision that marks the "
    "final TODO completed in todo_updates with a concrete result. This state "
    "commitment does not require STOP and does not prescribe a direction."
)

TODO_COMPLETION_COMMIT_CORRECTION = (
    "Your reasoning_todo claims that one or more TODO items are completed, "
    "but the response contains no evidence-bearing structured todo_updates. "
    "Return one corrected JSON decision. Either add sequential completed "
    "todo_updates with a concrete result for every newly completed item, or "
    "remove the completion claim and choose an action that advances the "
    "earliest pending item. Free text never updates Canonical Task State."
)


def todo_completion_claim_is_consistent(
    response, *, current_todos=None
) -> bool:
    """Completion prose must agree with Canonical state or an explicit update."""
    reasoning = str(response.get("reasoning_todo", ""))
    completion_pattern = r"\b(?:complete|completed|done)\b"
    clauses = []
    for clause in re.split(r"[.;!?]+", reasoning):
        affirmative = re.sub(
            r"\b(?:no|none|nothing|not)\b[^.;!?]{0,80}"
            + completion_pattern,
            "",
            clause,
            flags=re.IGNORECASE,
        )
        if re.search(completion_pattern, affirmative, re.IGNORECASE):
            clauses.append(affirmative)
    if not clauses:
        return True
    updated = {
        update.get("index")
        for update in response.get("todo_updates", [])
        if isinstance(update, dict)
        and isinstance(update.get("index"), int)
        and update.get("status") == "completed"
        and bool(str(update.get("result", "")).strip())
    }
    if current_todos is None:
        return bool(updated)
    completed = {
        index
        for index, item in enumerate(current_todos)
        if item.get("status") == "completed"
    } | updated
    number_words = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    }
    for clause in clauses:
        referenced = {int(value) for value in re.findall(r"\[(\d+)\]", clause)}
        referenced.update(int(value) for value in re.findall(
            r"\b(?:(?:todo\s+)?items?|todos?)\s*\[?(\d+)\]?\b",
            clause,
            re.IGNORECASE,
        ))
        for start, end in re.findall(
            r"\b(?:items?|todos?)\s*\[?(\d+)\]?\s*"
            r"(?:-|to|through)\s*\[?(\d+)\]?",
            clause,
            re.IGNORECASE,
        ):
            referenced.update(range(int(start), int(end) + 1))
        first_count = re.search(
            r"\bfirst\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
            r"\s+(?:items?|todos?)\b",
            clause,
            re.IGNORECASE,
        )
        if first_count:
            token = first_count.group(1).lower()
            count = int(token) if token.isdigit() else number_words[token]
            referenced.update(range(count))
        lowered = clause.lower()
        referenced.update(
            index
            for index, item in enumerate(current_todos)
            if (content := str(item.get("content", "")).strip().lower())
            and content in lowered
        )
        if not referenced:
            referenced = set(updated)
        if referenced and not referenced <= completed:
            return False
    return True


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
