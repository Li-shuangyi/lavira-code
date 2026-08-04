const TRACE_EVENT = Object.freeze({
  START: "episode_start",
  STATE: "step_state",
  ACTION: "action_execute",
  LANGUAGE_DECISION: "language_action_decision",
  VISION_DECISION: "vision_action_decision",
  TARGET: "visual_target_projected",
  END: "episode_end"
});

async function loadConfiguredRun(manifestUrl) {
  const manifest = await fetchJson(manifestUrl);
  if (manifest.traces?.length) {
    const eventGroups = await Promise.all(manifest.traces.map(fetchJsonLines));
    const run = buildDashboardRun(eventGroups.flat(), manifest.run || {});
    if (manifest.metrics) {
      mergeEpisodeMetrics(run, await loadMetricsSources(manifest.metrics));
    }
    return run;
  }
  if (manifest.metrics) {
    return buildMetricsRun(await loadMetricsSources(manifest.metrics), manifest.run || {});
  }
  throw new Error("No trace or metrics source configured");
}

async function loadMetricsSources(sources) {
  const urls = Array.isArray(sources) ? sources : [sources];
  const metricGroups = await Promise.all(urls.map(fetchJson));
  return Object.assign({}, ...metricGroups);
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Cannot load ${url}`);
  return response.json();
}

async function fetchJsonLines(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Cannot load ${url}`);
  return parseJsonLines(await response.text());
}

function parseJsonLines(text) {
  return text.split(/\r?\n/).flatMap((line, index) => {
    if (!line.trim()) return [];
    try { return [JSON.parse(line)]; }
    catch { throw new Error(`Invalid JSONL at line ${index + 1}`); }
  });
}

function buildDashboardRun(events, runMetadata = {}) {
  const groupedEvents = groupEventsByEpisode(events);
  const episodes = [...groupedEvents.entries()].map(([episodeId, episodeEvents]) =>
    buildEpisode(
      episodeId,
      episodeEvents,
      runMetadata.image_root,
      runMetadata.image_index?.[episodeId] || []
    )
  );
  const firstTime = events[0]?.time;
  const lastTime = events.at(-1)?.time;
  return {
    run: {
      name: runMetadata.name || "episode trace",
      split: runMetadata.split || "unknown",
      generated_at: runMetadata.generated_at || "",
      duration: formatDuration(firstTime && lastTime ? lastTime - firstTime : 0),
      health: calculateRunHealth(episodes),
      source_type: "episode_trace.jsonl"
    },
    episodes
  };
}

function buildMetricsRun(metricsByEpisode, runMetadata = {}) {
  const episodes = Object.entries(metricsByEpisode).map(([episodeId, metrics]) => ({
    id: String(episodeId),
    instruction: "该指标文件未记录导航指令",
    success: Boolean(metrics.success),
    oracle_success: Boolean(metrics.oracle_success),
    spl: Number(metrics.spl || 0),
    ndtw: Number(metrics.ndtw || 0),
    sdtw: Number(metrics.sdtw || 0),
    steps: Number(metrics.steps_taken || 0),
    path_length: Number(metrics.path_length || 0),
    distance_to_goal: Number(metrics.distance_to_goal || 0),
    vlm_calls: null,
    actions: null,
    path: [],
    targets: [],
    decisions: [],
    subtasks: [],
    trace_available: false
  }));
  return {
    run: {
      name: runMetadata.name || "episode metrics",
      split: runMetadata.split || "unknown",
      generated_at: runMetadata.generated_at || "",
      duration: runMetadata.duration || "—",
      health: calculateRunHealth(episodes),
      source_type: "episode_metrics"
    },
    episodes
  };
}

function groupEventsByEpisode(events) {
  const groups = new Map();
  events.forEach((event) => {
    const id = String(event.episode_id ?? "unknown");
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(event);
  });
  return groups;
}

function buildEpisode(episodeId, events, imageRoot = "../artifacts/runs/unscoped/images", imageRecords = []) {
  const start = events.find((event) => event.event === TRACE_EVENT.START) || {};
  const end = [...events].reverse().find((event) => event.event === TRACE_EVENT.END) || {};
  const metrics = end.metrics || {};
  const stepStates = events.filter((event) => event.event === TRACE_EVENT.STATE && validPoint(event.agent_map));
  const actionEvents = events.filter((event) => event.event === TRACE_EVENT.ACTION);
  const rawPath = stepStates.map((event) => mapPoint(event.agent_map));
  const targetEvents = events.filter((event) => event.event === TRACE_EVENT.TARGET && validPoint(event.target_map));
  const rawTargets = targetEvents.map((event) => mapPoint(event.target_map));
  const transform = createChartTransform([...rawPath, ...rawTargets]);
  const path = rawPath.map(transform);
  const stepToPathIndex = new Map(stepStates.map((event, index) => [Number(event.step), index]));
  const subtasks = buildTargetSubtasks(events, targetEvents, stepStates, actionEvents, transform, stepToPathIndex, imageRoot, episodeId, imageRecords);
  const decisions = events
    .filter((event) => [TRACE_EVENT.LANGUAGE_DECISION, TRACE_EVENT.VISION_DECISION].includes(event.event))
    .map((event) => ({
      index: findClosestPathIndex(Number(event.step), stepToPathIndex),
      step: Number(event.step),
      label: describeDecision(event),
      type: event.event === TRACE_EVENT.VISION_DECISION ? "vision" : "language"
    }));
  return {
    id: episodeId,
    instruction: start.instruction || "Instruction not recorded",
    success: Boolean(metrics.success),
    spl: Number(metrics.spl || 0),
    ndtw: Number(metrics.ndtw || 0),
    sdtw: Number(metrics.sdtw || 0),
    steps: Number(metrics.steps_taken ?? end.step ?? stepStates.at(-1)?.step ?? 0),
    trace_steps: Number(end.step ?? stepStates.at(-1)?.step ?? 0),
    path_length: Number(metrics.path_length || 0),
    distance_to_goal: Number(metrics.distance_to_goal || 0),
    oracle_success: Boolean(metrics.oracle_success),
    vlm_calls: decisions.length,
    actions: countActions(actionEvents),
    path,
    targets: rawTargets.map(transform),
    decisions,
    subtasks,
    event_count: events.length,
    trace_duration: formatDuration((end.time || events.at(-1)?.time || 0) - (start.time || events[0]?.time || 0)),
    recovery: buildRecoveryLifecycle(events, start)
  };
}

function buildRecoveryLifecycle(events, start) {
  const byType = (type) => events.filter((event) => event.event === type);
  const observations = byType("landmark_observation");
  const detection = byType("landmark_not_observed").at(-1);
  const triggerDetection = byType("landmark_not_observed").find((event) => event.newly_detected) || detection;
  const activation = byType("landmark_mismatch_recovery_activated").at(-1);
  const autonomousAssessment = byType("autonomous_recovery_assessed").at(-1);
  const questions = byType("dialogue_help_requested");
  const answers = byType("dialogue_help_answered");
  const factUpdates = byType("dialogue_facts_updated");
  const validations = byType("dialogue_execution_validated");
  const requeryEvents = byType("dialogue_requery_executed");
  const latestFact = factUpdates.at(-1);
  const latestValidation = validations.at(-1);
  const injection = start.instruction_injection || {};
  const injectionDetail = injection.injection || {};
  return {
    injection_applied: Boolean(injection.applied),
    injection_id: injectionDetail.injection_id || injection.injection_id || "",
    mismatch_type: injectionDetail.mismatch_type || "",
    original_instruction: injection.original_instruction || injectionDetail.original_instruction || start.instruction || "",
    effective_instruction: injection.effective_instruction || injectionDetail.modified_instruction || start.instruction || "",
    original_landmark: injectionDetail.original_landmark || injection.original_landmark || "",
    injected_landmark: injectionDetail.injected_landmark || injection.injected_landmark || detection?.landmark || "",
    observation_count: observations.length,
    negative_evidence_count: Number(detection?.negative_evidence_count || 0),
    source_count: Number(detection?.source_count || detection?.negative_sources?.length || 0),
    location_count: Number(detection?.location_count || detection?.negative_locations?.length || 0),
    detected: Boolean(detection),
    recovery_active: Boolean(activation),
    question_count: questions.length,
    questions: questions.map((question, index) => ({
      step: Number(question.step),
      question: question.question || "",
      answer: answers[index]?.answer || ""
    })),
    ask_step: Number(questions[0]?.step ?? -1),
    ask_trigger: {
      negative_evidence_count: Number(triggerDetection?.negative_evidence_count || 0),
      evidence_threshold: Number(triggerDetection?.evidence_threshold || 0),
      source_count: Number(triggerDetection?.negative_sources?.length || 0),
      required_sources: Number(triggerDetection?.required_sources || 0),
      location_count: Number(triggerDetection?.negative_locations?.length || 0),
      required_locations: Number(triggerDetection?.required_locations || 0),
      completed_autonomous_actions: autonomousAssessment?.completed_actions || [],
      unresolved_evidence_gap: autonomousAssessment?.unresolved_evidence_gap || ""
    },
    fact_status: latestFact?.fact_status || "none",
    replacement_landmark: latestFact?.instruction_patch?.replacement_landmark || "",
    validation_outcome: latestValidation?.outcome || latestValidation?.next_action || "pending",
    next_action: latestValidation?.next_action || "",
    requery_count: requeryEvents.length,
    replay_disabled: byType("decision_replay_disabled").length > 0
  };
}

function mergeEpisodeMetrics(run, metricsByEpisode) {
  run.episodes.forEach((episode) => {
    const metrics = metricsByEpisode[episode.id];
    if (!metrics) return;
    episode.success = Boolean(metrics.success);
    episode.oracle_success = Boolean(metrics.oracle_success);
    episode.spl = Number(metrics.spl || 0);
    episode.ndtw = Number(metrics.ndtw || 0);
    episode.sdtw = Number(metrics.sdtw || 0);
    episode.steps = Number(metrics.steps_taken || episode.steps || 0);
    episode.path_length = Number(metrics.path_length || 0);
    episode.distance_to_goal = Number(metrics.distance_to_goal || 0);
  });
  run.run.health = calculateRunHealth(run.episodes);
}

function buildTargetSubtasks(events, targetEvents, stepStates, actionEvents, transform, stepToPathIndex, imageRoot, episodeId, imageRecords = []) {
  const languageEvents = events.filter((event) => event.event === TRACE_EVENT.LANGUAGE_DECISION);
  const visionEvents = events.filter((event) => event.event === TRACE_EVENT.VISION_DECISION);
  const depthEvents = events.filter((event) => event.event === "bbox_depth_pixel_selected");
  const finalStep = Number(stepStates.at(-1)?.step || 0);
  return targetEvents.map((targetEvent, index) => {
    const startStep = Number(targetEvent.step);
    const endStep = Number(targetEvents[index + 1]?.step ?? finalStep);
    const vision = findClosestPriorEvent(visionEvents, startStep, startStep);
    const previousTargetStep = Number(targetEvents[index - 1]?.step ?? -Infinity);
    const language = findClosestPriorEvent(languageEvents, startStep, previousTargetStep);
    const depth = findClosestPriorEvent(depthEvents, startStep, startStep);
    const segmentStates = stepStates.filter((event) => Number(event.step) >= startStep && Number(event.step) <= endStep);
    const segmentActions = actionEvents.filter((event) => Number(event.step) >= startStep && Number(event.step) < endStep);
    const visionData = vision?.bbox || {};
    const paddedStep = String(startStep).padStart(4, "0");
    const episodeImageRoot = `${imageRoot}/${encodeURIComponent(episodeId)}`;
    const imageRecord = findClosestImageRecord(imageRecords, startStep);
    return {
      id: index + 1,
      start_step: startStep,
      end_step: endStep,
      path_start_index: findClosestPathIndex(startStep, stepToPathIndex),
      path_end_index: findClosestPathIndex(endStep, stepToPathIndex),
      target: visionData.target || "Projected visual target",
      action: visionData.action || language?.decision?.action || "NAVIGATE",
      direction: language?.decision?.direction || "",
      progress: visionData.progress || language?.decision?.progress_analysis || "",
      language_cot: language?.decision?.reasoning || "",
      language_progress: language?.decision?.progress_analysis || "",
      vision_cot: visionData.reasoning || "",
      bbox: [visionData.x1, visionData.y1, visionData.x2, visionData.y2].every(Number.isFinite)
        ? [visionData.x1, visionData.y1, visionData.x2, visionData.y2] : null,
      pixel: targetEvent.pixel || null,
      depth_m: Number(depth?.selected_depth_m || 0),
      traversable: Boolean(targetEvent.traversable),
      target_map: targetEvent.target_map,
      chart_target: transform(mapPoint(targetEvent.target_map)),
      planner_action: targetEvent.planner_action,
      actions: countActions(segmentActions),
      action_count: segmentActions.length,
      trace_steps: Math.max(0, endStep - startStep),
      distance_m: calculateMapDistance(segmentStates),
      images: {
        bbox: `${episodeImageRoot}/bbox_step${paddedStep}.png`,
        combined: `${episodeImageRoot}/combined_step${paddedStep}.png`,
        views: imageRecord?.views || null,
        source_run_id: imageRecord?.source_run_id || "",
        source_kind: imageRecord?.source_kind || "",
        source_step: imageRecord?.step ?? null
      },
      detection_snapshot_available: !visionData._decision_replay,
      panorama_snapshot_available: Boolean(imageRecord?.views)
    };
  });
}

function findClosestImageRecord(records, targetStep) {
  if (!records.length) return null;
  const prior = [...records]
    .filter((record) => Number(record.step) <= targetStep)
    .sort((left, right) => Number(right.step) - Number(left.step))[0];
  if (prior && targetStep - Number(prior.step) <= 12) return prior;
  const following = records
    .filter((record) => Number(record.step) > targetStep)
    .sort((left, right) => Number(left.step) - Number(right.step))[0];
  return following && Number(following.step) - targetStep <= 3
    ? following : null;
}

function findClosestPriorEvent(events, step, minimumStep = -Infinity) {
  return [...events].reverse().find((event) => Number(event.step) <= step && Number(event.step) >= minimumStep);
}

function calculateMapDistance(states) {
  return states.slice(1).reduce((distance, event, index) => {
    const previous = states[index].agent_map;
    const current = event.agent_map;
    return distance + Math.hypot(current[0] - previous[0], current[1] - previous[1]) * 0.05;
  }, 0);
}

function validPoint(point) {
  return Array.isArray(point) && point.length >= 2 && point.every(Number.isFinite);
}

function mapPoint([row, column]) {
  return [Number(column), Number(row)];
}

function createChartTransform(points) {
  if (!points.length) return ([x, y]) => [x, y];
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
  const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];
  const scale = Math.min(610 / Math.max(maxX - minX, 1), 275 / Math.max(maxY - minY, 1));
  const offsetX = (760 - (maxX - minX) * scale) / 2;
  const offsetY = (370 - (maxY - minY) * scale) / 2;
  return ([x, y]) => [
    Number((offsetX + (x - minX) * scale).toFixed(2)),
    Number((offsetY + (y - minY) * scale).toFixed(2))
  ];
}

function findClosestPathIndex(step, stepToPathIndex) {
  if (stepToPathIndex.has(step)) return stepToPathIndex.get(step);
  const steps = [...stepToPathIndex.keys()];
  if (!steps.length) return 0;
  const closest = steps.reduce((best, current) =>
    Math.abs(current - step) < Math.abs(best - step) ? current : best
  );
  return stepToPathIndex.get(closest);
}

function describeDecision(event) {
  const decision = event.decision || event.bbox || {};
  const action = decision.action || "DECISION";
  const detail = decision.direction || decision.target || decision.progress || "";
  return detail ? `${action} · ${detail}` : action;
}

function countActions(events) {
  const counts = { forward: 0, left: 0, right: 0, stop: 0 };
  const actionKeys = { MOVE_FORWARD: "forward", TURN_LEFT: "left", TURN_RIGHT: "right", STOP: "stop" };
  events.forEach((event) => {
    const key = actionKeys[event.action_name];
    if (key) counts[key] += 1;
  });
  return counts;
}

function calculateRunHealth(episodes) {
  if (!episodes.length) return 0;
  const successRate = episodes.filter((episode) => episode.success).length / episodes.length;
  const averageNdtw = episodes.reduce((sum, episode) => sum + episode.ndtw, 0) / episodes.length;
  return Math.round((successRate * 0.6 + averageNdtw * 0.4) * 100);
}

function formatDuration(seconds) {
  const safeSeconds = Math.max(0, Math.round(Number(seconds) || 0));
  const hours = String(Math.floor(safeSeconds / 3600)).padStart(2, "0");
  const minutes = String(Math.floor((safeSeconds % 3600) / 60)).padStart(2, "0");
  const remainder = String(safeSeconds % 60).padStart(2, "0");
  return `${hours}:${minutes}:${remainder}`;
}
