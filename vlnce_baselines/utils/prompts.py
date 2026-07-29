
LA_PROMPT_BACKTRACK = """Based on the navigation history, current 4-directional views, and TODO list, decide the next action.

Current TODO List:
{todo_list}

Expected landmark under evaluation: {expected_landmark}

Mismatch recovery context:
{mismatch_recovery_context}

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
  Return unknown when no provisional replacement exists"""
