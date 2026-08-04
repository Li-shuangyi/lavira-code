// HERO: a live evidence lens overlays model intent directly on the real observation.
const state = { data: null, runs: [], experiments: [], experimentData: null, experimentMetric: "successes", selectedRunId: null, selectedId: null, filter: "all", activeSubtaskIndex: null, imageMode: "combined", observationDirection: "forward", currentView: "overview", replayTimer: null };
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function loadDataSource() {
  try {
    const response = await fetch("/api/runs");
    if (!response.ok) throw new Error("Cannot discover artifact runs");
    state.runs = (await response.json()).runs || [];
    if (!state.runs.length) {
      renderRunOptions();
      initializeDashboard({
        run: {
          name: "NO ARTIFACT RUNS",
          split: "unavailable",
          source_type: "empty",
          health: 0
        },
        episodes: []
      });
      $("#runLoadStatus").textContent = "NO RUNS";
      return;
    }
    renderRunOptions();
    await selectRun(state.runs[0].run.name);
  } catch (dataSourceError) {
    console.warn("Artifact discovery failed, falling back to configured data.", dataSourceError);
    try {
      initializeDashboard(await loadConfiguredRun("./trace-data-source.json"));
      return;
    } catch (configuredError) {
      console.warn("Configured data loading failed, falling back to demo data.", configuredError);
    }
    const response = await fetch("./demo-data.json");
    if (!response.ok) throw new Error("No dashboard data available");
    initializeDashboard(await response.json());
  }
}

function renderRunOptions() {
  const select = $("#runSelect");
  if (!state.runs.length) {
    select.innerHTML = `<option value="">artifacts/runs is empty</option>`;
    select.disabled = true;
    return;
  }
  select.disabled = false;
  const grouped = new Map();
  state.runs.forEach((item) => {
    const experimentId = item.run.experiment_id || "UNREGISTERED";
    if (!grouped.has(experimentId)) grouped.set(experimentId, []);
    grouped.get(experimentId).push(item);
  });
  select.innerHTML = [...grouped.entries()].map(([experimentId, runs]) => {
    const options = runs.map((item) => {
    const available = item.available || {};
    const source = available.trace ? "TRACE" : available.metrics ? "METRICS" : "EMPTY";
      return `<option value="${escapeAttribute(item.run.run_id || item.run.name)}">${escapeText(item.run.run_id || item.run.name)} · ${source}</option>`;
    }).join("");
    return `<optgroup label="${escapeAttribute(experimentId)}">${options}</optgroup>`;
  }).join("");
}

async function selectRun(runId) {
  $("#runLoadStatus").textContent = "LOADING";
  const data = await loadConfiguredRun(`/api/runs/${encodeURIComponent(runId)}`);
  state.selectedRunId = runId;
  $("#runSelect").value = runId;
  initializeDashboard(data);
  $("#runLoadStatus").textContent = data.run?.source_type === "episode_trace.jsonl" ? "TRACE + METRICS" : "METRICS";
}

async function loadExperimentSources() {
  const response = await fetch("/api/experiments");
  if (!response.ok) throw new Error("Cannot discover experiment aggregates");
  state.experiments = (await response.json()).experiments || [];
  const select = $("#experimentSelect");
  const grouped = Map.groupBy(
    state.experiments,
    (experiment) => experiment.experiment_type || "unclassified"
  );
  select.innerHTML = state.experiments.length
    ? [...grouped.entries()].map(([experimentType, experiments]) =>
      `<optgroup label="${escapeAttribute(experimentTypeLabel(experimentType))}">${experiments.map((experiment) =>
        `<option value="${escapeAttribute(experiment.experiment_id)}">${escapeText(experiment.experiment_id)} · ${escapeText(experiment.status)} · ${experiment.canonical_runs} runs</option>`
      ).join("")}</optgroup>`
    ).join("")
    : `<option value="">No aggregate artifacts</option>`;
  select.disabled = !state.experiments.length;
  if (state.experiments.length) await selectExperiment(state.experiments[0].experiment_id);
  else $("#experimentLoadStatus").textContent = "NO DATA";
}

function renderEpisodeComparison(cohort) {
  const panel = $("#episodeComparisonPanel");
  const conditionTarget = $("#episodeComparisonConditions");
  const body = $("#episodeComparisonBody");
  if (!panel || !conditionTarget || !body) return;
  const rows = cohort.episodes || [];
  const conditionOrder = cohort.condition_order || Object.keys(cohort.conditions || {});
  panel.hidden = !rows.length;
  if (!rows.length) return;
  $("#episodeComparisonTitle").textContent = cohort.title || "当前实验的 Episode 对照";
  $("#episodeComparisonCount").textContent = `${rows.length} paired units`;
  $("#episodeComparisonNote").textContent = cohort.note || "逐行显示当前实验相关条件的成功与失败。";
  const labels = Object.fromEntries(conditionOrder.map((condition) => {
    const source = cohort.conditions?.[condition]?.experiment_id;
    return [condition, `${conditionLabel(condition, cohort.conditions?.[condition])}${source ? ` · ${source}` : ""}`];
  }));
  $("#episodeComparisonHead").innerHTML = `<th>配对单元</th>${conditionOrder.map((condition) => `<th>${escapeText(labels[condition])}</th>`).join("")}<th>首末条件对比</th>`;
  conditionTarget.innerHTML = conditionOrder.map((condition) => {
    const item = cohort.conditions?.[condition] || {};
    return `<div class="cohort-condition ${condition}"><span>${labels[condition]}</span><strong>${item.successes || 0}/${item.n || 0}</strong><small>Success ${(Number(item.success_rate || 0) * 100).toFixed(1)}% · mean SPL ${Number(item.mean_spl || 0).toFixed(3)}</small></div>`;
  }).join("");
  body.innerHTML = rows.map((row) => `<tr>
    <td><b>${row.replicate == null ? "" : `R${row.replicate} · `}EP ${escapeText(row.episode_id)}</b><small>${escapeText(row.unit_id)}</small></td>
    ${conditionOrder.map((condition) => renderCohortResult(row[condition])).join("")}
    <td><span class="paired-outcome ${cohortOutcome(row, conditionOrder)}">${cohortOutcome(row, conditionOrder).toUpperCase()}</span></td>
  </tr>`).join("");
  $$('[data-run-link]').forEach((button) => button.addEventListener('click', async () => {
    await selectRun(button.dataset.runLink); switchView("runs");
  }));
}

function renderCohortResult(result = {}) {
  const success = Boolean(result.success);
  return `<td class="episode-result ${success ? "success" : "failure"}"><b>${success ? "SUCCESS" : "FAILED"}</b><small>SPL ${Number(result.spl || 0).toFixed(3)}</small>${result.run_id ? `<button class="paired-run-link" data-run-link="${escapeAttribute(result.run_id)}">${escapeText(result.run_id)}</button>` : ""}</td>`;
}

function cohortOutcome(row, conditionOrder) {
  const delta = Number(row[conditionOrder.at(-1)]?.success || 0) - Number(row[conditionOrder[0]]?.success || 0);
  return delta > 0 ? "win" : delta < 0 ? "loss" : "tie";
}

async function selectExperiment(experimentId) {
  $("#experimentLoadStatus").textContent = "LOADING";
  const response = await fetch(`/api/experiments/${encodeURIComponent(experimentId)}`);
  if (!response.ok) throw new Error(`Cannot load ${experimentId}`);
  state.experimentData = await response.json();
  $("#experimentSelect").value = experimentId;
  renderExperiment();
  $("#experimentLoadStatus").textContent = "AGGREGATED";
}

function renderExperiment() {
  const summary = state.experimentData?.summary || {};
  const lifecycle = summary.mechanism_lifecycle || {};
  const primary = summary.primary || {};
  const conditions = summary.condition_summary || {};
  const claim = summary.maximum_claim || "No registered claim boundary.";
  const protocolId = summary.protocol_id || "UNREGISTERED";
  const experimentType = summary.experiment_type || "unclassified";
  $("#currentExperimentType").textContent = experimentTypeLabel(experimentType);
  const interpretation = String(summary.interpretation || "unreported").replaceAll("_", " ");
  const positive = summary.interpretation === "positive_signal";
  $("#experimentRunCount").textContent = `${summary.canonical_runs || 0} canonical runs`;
  $("#experimentVerdict").innerHTML = `
    <div><span>${escapeText(protocolId)} · ${escapeText(experimentTypeLabel(experimentType))}</span><strong>${escapeText(interpretation.toUpperCase())}</strong></div>
    <p>${escapeText(claim)}</p>
    <dl>
      <div><dt>STATUS</dt><dd>${escapeText(summary.status || "unknown")}</dd></div>
      <div><dt>PAIRED</dt><dd>${primary.paired_wins || 0}W / ${primary.paired_losses || 0}L / ${primary.paired_ties || 0}T</dd></div>
      <div><dt>SUCCESS Δ</dt><dd>${formatSigned(primary.success_delta_mechanism_minus_injected || 0)}</dd></div>
    </dl>
    <i class="${positive ? "positive" : "caution"}">${positive ? "POSITIVE EVIDENCE" : "EVIDENCE LIMIT"}</i>`;
  renderConditionChart(conditions);
  renderEpisodeComparison(state.experimentData?.episode_comparison || {});
  renderEventStatistics(summary);
  $("#eventStatistics").closest(".panel").hidden = experimentType !== "mechanism_comparison";
  renderProjectOverview(summary);
  $("#claimBoundary").innerHTML = `
    <div class="claim-callout"><span>MAXIMUM CLAIM</span><p>${escapeText(claim)}</p></div>
    <div class="claim-facts">
      <div><b>✓</b><p>本实验记录了 ${summary.canonical_runs || 0} 次运行的描述性结果与错误处理事件。</p></div>
      <div><b>×</b><p>固定样本上的单次运行不能估计模型方差，也不能证明总体导航效果提升。</p></div>
    </div>`;
}

function renderProjectOverview(summary) {
  const conditions = summary.condition_summary || {};
  const primary = summary.primary || {};
  const lifecycle = summary.mechanism_lifecycle || {};
  const interpretation = String(summary.interpretation || "unreported").replaceAll("_", " ");
  $("#overviewDashboard").innerHTML = `
    <article class="overview-study">
      <div class="overview-study-heading">
        <div><span>${escapeText(summary.protocol_id || "UNREGISTERED")}</span><h3>实验类型 · ${escapeText(experimentTypeLabel(summary.experiment_type))}</h3></div>
        <b>${escapeText(summary.status || "unknown")}</b>
      </div>
      <div class="overview-study-result">
        <strong>${escapeText(interpretation.toUpperCase())}</strong>
        <p>${Object.keys(summary.paired_episode_results || {}).length} paired units · ${summary.canonical_runs || 0} runs · ${Object.keys(conditions).map((condition) => escapeText(conditionLabel(condition, conditions[condition]))).join(" / ")}</p>
      </div>
      <div class="overview-condition-summary">
        ${Object.entries(conditions).map(([condition, item]) => renderOverviewCondition(conditionLabel(condition, item), item)).join("")}
      </div>
      <div class="overview-study-footer">
        <span>Paired result <b>${primary.paired_wins || 0}W / ${primary.paired_losses || 0}L / ${primary.paired_ties || 0}T</b></span>
        <span>Detection opportunities <b>${lifecycle.opportunity_runs || 0}</b></span>
        <span>Recovery activations <b>${lifecycle.activated_runs || 0}</b></span>
      </div>
    </article>
    <div class="overview-path">
      <button data-overview-target="experiments"><span>01</span><b>实验结果</b><small>条件指标、逐 Episode 对照、事件统计与结论</small></button>
      <button data-overview-target="runs"><span>02</span><b>Run 检查器</b><small>单次运行的轨迹、指标和决策事件</small></button>
    </div>`;
  $$("[data-overview-target]").forEach((button) =>
    button.addEventListener("click", () => switchView(button.dataset.overviewTarget))
  );
}

function renderOverviewCondition(label, condition = {}) {
  return `<div><span>${escapeText(label)}</span><strong>${condition.successes || 0}/${condition.n || 0}</strong><small>success · mean SPL ${Number(condition.mean_spl || 0).toFixed(3)}</small></div>`;
}

function experimentTypeLabel(experimentType) {
  return {
    mechanism_comparison: "机制对比",
    code_version_comparison: "代码版本对比",
    failure_localization: "失败定位",
    unclassified: "未分类"
  }[experimentType] || experimentType;
}

function conditionLabel(condition, item = {}) {
  return item.label || {
    normal: "Normal",
    injected: "Injected",
    mechanism: "Injected + Recovery",
    pre_refactor_normal: "Pre-refactor",
    post_refactor_normal: "Post-refactor"
  }[condition] || condition.replaceAll("_", " ");
}

function renderConditionChart(conditions) {
  const metric = state.experimentMetric;
  const config = {
    successes: { label: "successful episodes", maximum: Math.max(...Object.values(conditions).map((item) => Number(item.n || 0)), 1), format: (value, item) => `${value}/${item.n || 0}` },
    mean_spl: { label: "mean SPL", maximum: 1, format: (value) => value.toFixed(3) },
    mean_ndtw: { label: "mean nDTW", maximum: 1, format: (value) => value.toFixed(3) },
    mean_steps_taken: { label: "mean steps", maximum: Math.max(...Object.values(conditions).map((item) => Number(item.mean_steps_taken || 0)), 1), format: (value) => value.toFixed(1) }
  }[metric];
  $("#conditionChart").innerHTML = Object.entries(conditions).flatMap(([condition, item]) => {
    const value = Number(item[metric] || 0);
    const width = Math.max(2, value / config.maximum * 100);
    const source = item.experiment_id ? ` · ${item.experiment_id}` : "";
    return [`<div class="condition-row ${condition}">
      <div><span>${escapeText(conditionLabel(condition, item) + source)}</span><small>n=${item.n || 0}</small></div>
      <div class="condition-track"><i style="width:${width}%"></i></div>
      <strong>${config.format(value, item)}</strong>
    </div>`];
  }).join("") + `<p>${escapeText(config.label)}</p>`;
}

function renderEventStatistics(summary) {
  const lifecycle = summary.mechanism_lifecycle || {};
  const mechanismRuns = Number(summary.condition_summary?.mechanism?.n || 0);
  const opportunities = Number(lifecycle.opportunity_runs || 0);
  const activations = Number(lifecycle.activated_runs || 0);
  const statistics = [
    ["Injected + Recovery runs", mechanismRuns, "启用第一类错误处理的运行"],
    ["Valid detection opportunities", opportunities, "轨迹中出现了可检验错误 landmark"],
    ["Recovery activations", activations, "观测证据达到阈值并启动恢复"]
  ];
  $("#eventStatistics").innerHTML = statistics.map(([label, value, description]) => {
    return `<div class="event-stat">
      <strong>${value}</strong><div><span>${escapeText(label)}</span><small>${escapeText(description)}</small></div>
    </div>`;
  }).join("");
  const rate = opportunities ? activations / opportunities * 100 : 0;
  $("#funnelNote").textContent = `在 ${opportunities} 次有效检测机会中，${activations} 次启动恢复（${rate.toFixed(1)}%）。这是事件发生率，不是导航成功率。`;
}

function renderPairedExperimentTable(summary, trials) {
  const trialIndex = new Map(trials.map((trial) => [`${trial.episode_id}:${trial.condition}`, trial]));
  const rows = Object.entries(summary.paired_episode_results || {}).sort(([left], [right]) => Number(left) - Number(right));
  const hasLegacy = rows.some(([, results]) => results.legacy_mechanism);
  $("#pairedTableHead").innerHTML = `<th>Episode</th><th>Normal run</th><th>Injected run</th>${hasLegacy ? "<th>EXP-009 mechanism</th>" : ""}<th>${hasLegacy ? "EXP-024 mechanism" : "Mechanism run"}</th><th>Success 对照</th><th>检测机会</th><th>启动恢复</th>`;
  $("#pairedTableBody").innerHTML = rows.map(([episodeId, results]) => {
    const injectedSuccess = Number(results.injected?.success || 0);
    const mechanismSuccess = Number(results.mechanism?.success || 0);
    const delta = mechanismSuccess - injectedSuccess;
    const outcome = delta > 0 ? "win" : delta < 0 ? "loss" : "tie";
    const mechanismTrial = trialIndex.get(`${episodeId}:mechanism`) || {};
    return `<tr>
      <td><b>#${escapeText(episodeId)}</b></td>
      ${["normal", "injected", ...(hasLegacy ? ["legacy_mechanism"] : []), "mechanism"].map((condition) =>
        renderExperimentResultCell(results[condition], trialIndex.get(`${episodeId}:${condition}`))
      ).join("")}
      <td><span class="paired-outcome ${outcome}">${outcome.toUpperCase()} ${formatSigned(delta)}</span></td>
      <td>${mechanismTrial.mismatch_opportunity ? "●" : "—"}</td>
      <td>${mechanismTrial.mismatch_activated ? "●" : "—"}</td>
    </tr>`;
  }).join("");
  $$("[data-run-link]").forEach((button) => button.addEventListener("click", async () => {
    await selectRun(button.dataset.runLink);
    switchView("runs");
  }));
}

function renderExperimentResultCell(result = {}, trial = {}) {
  const success = Boolean(result.success);
  const runId = trial.run_id || trial.canonical_run_id || "";
  return `<td><span class="result-dot ${success ? "success" : "failure"}"></span><b>${success ? "SUCCESS" : "FAILED"}</b><small>SPL ${Number(result.spl || 0).toFixed(3)}</small>${runId ? `<button class="paired-run-link" data-run-link="${escapeAttribute(runId)}">${escapeText(runId)}</button>` : ""}</td>`;
}

function formatSigned(value) {
  const number = Number(value || 0);
  return `${number > 0 ? "+" : ""}${number}`;
}

function initializeDashboard(data) {
  state.data = normalizeData(data);
  state.selectedId = state.data.episodes[0]?.id || null;
  state.activeSubtaskIndex = null;
  renderSummary();
  renderEpisodeOptions();
  renderResultsTable();
  renderEpisode();
  $("#dataStatus").textContent = state.data.run?.name || "local JSON";
}

function normalizeData(data) {
  if (data.episodes) return data;
  const entries = Object.entries(data).map(([id, metrics]) => ({
    id, instruction: "该指标文件未记录导航指令",
    success: Boolean(metrics.success), spl: metrics.spl || 0, ndtw: metrics.ndtw || 0,
    sdtw: metrics.sdtw || 0, steps: metrics.steps_taken || 0,
    path_length: metrics.path_length || 0, distance_to_goal: metrics.distance_to_goal || 0,
    oracle_success: Boolean(metrics.oracle_success), vlm_calls: null, actions: null,
    path: [], targets: [], decisions: [], subtasks: [], trace_available: false
  }));
  const successRate = entries.filter((episode) => episode.success).length / Math.max(entries.length, 1);
  const averageNdtw = entries.reduce((sum, episode) => sum + Number(episode.ndtw || 0), 0) / Math.max(entries.length, 1);
  return {
    run: { name: "imported metrics", health: Math.round((successRate * .6 + averageNdtw * .4) * 100), source_type: "episode_metrics" },
    episodes: entries
  };
}

function visibleEpisodes() {
  const query = $("#searchInput").value.trim().toLowerCase();
  return state.data.episodes.filter((episode) => {
    const resultMatch = state.filter === "all" || (state.filter === "success" ? episode.success : !episode.success);
    return resultMatch && (!query || `${episode.id} ${episode.instruction}`.toLowerCase().includes(query));
  });
}

function renderSummary() {
  const episodes = state.data.episodes;
  const successful = episodes.filter((episode) => episode.success);
  const average = (key, list = episodes) => list.length ? list.reduce((sum, item) => sum + Number(item[key] || 0), 0) / list.length : 0;
  $("#healthScore").textContent = state.data.run?.health ?? Math.round(average("ndtw") * 100);
  $("#successRate").textContent = `${(successful.length / Math.max(episodes.length, 1) * 100).toFixed(1)}%`;
  $("#averageSpl").textContent = average("spl").toFixed(2);
  $("#averageSteps").textContent = Math.round(average("steps"));
  $("#successSpark").innerHTML = episodes.map((episode) => `<i style="height:${episode.success ? 24 : 9}px"></i>`).join("");
  $("#runSplit").textContent = String(state.data.run?.split || "unknown").replaceAll("_", " ").toUpperCase();
  $("#episodeTotal").textContent = `${episodes.length} episode${episodes.length === 1 ? "" : "s"}`;
  const finalMetric = $(".summary-metric:nth-child(5)");
  if (state.data.run?.source_type === "episode_metrics") {
    finalMetric.querySelector("span").textContent = "平均 nDTW";
    finalMetric.querySelector("strong").textContent = average("ndtw").toFixed(3);
  } else {
    finalMetric.querySelector("span").textContent = "评测耗时";
    finalMetric.querySelector("strong").textContent = state.data.run?.duration || "—";
  }
  const health = Number(state.data.run?.health || 0);
  $("#healthLabel").textContent = health >= 80 ? "表现稳定" : health >= 60 ? "需要关注" : "建议排查";
}

function renderEpisodeOptions() {
  const episodes = visibleEpisodes();
  if (!episodes.some((episode) => episode.id === state.selectedId)) state.selectedId = episodes[0]?.id || null;
  $("#episodeSelect").innerHTML = episodes.map((episode) => `<option value="${episode.id}">#${episode.id}</option>`).join("");
  $("#episodeSelect").value = state.selectedId;
}

function renderResultsTable() {
  const episodes = state.data.episodes;
  $("#resultsCount").textContent = `${episodes.length} episodes`;
  $("#resultsTableBody").innerHTML = episodes.map((episode) => `
    <tr data-episode-id="${escapeAttribute(episode.id)}" class="${episode.id === state.selectedId ? "selected" : ""}">
      <td><button class="episode-link" data-episode-id="${escapeAttribute(episode.id)}">#${escapeText(episode.id)}</button></td>
      <td><span class="table-result ${episode.success ? "success" : "failure"}">${episode.success ? "SUCCESS" : "FAILED"}</span></td>
      <td>${Number(episode.steps).toFixed(0)}</td>
      <td>${Number(episode.distance_to_goal).toFixed(2)} m</td>
      <td>${Number(episode.spl).toFixed(3)}</td>
      <td>${Number(episode.ndtw).toFixed(3)}</td>
      <td>${Number(episode.sdtw).toFixed(3)}</td>
    </tr>`).join("");
  $$(".episode-link").forEach((button) => button.addEventListener("click", () => selectEpisode(button.dataset.episodeId)));
}

function selectedEpisode() {
  return state.data.episodes.find((episode) => episode.id === state.selectedId);
}

function renderEpisode() {
  const episode = selectedEpisode();
  if (!episode) {
    renderEmptyTrajectory();
    $("#instructionText").textContent = "选择一个包含 trace 或 metrics 的 experiment run。";
    $("#episodeStatus").textContent = "NO DATA";
    $("#episodeStatus").className = "status-badge";
    renderRecoveryLifecycle({});
    return;
  }
  const hasTrace = episode.trace_available !== false && Boolean(episode.path?.length);
  $("#instructionText").textContent = episode.instruction;
  renderTaskBrief(episode);
  $("#episodeStatus").textContent = episode.success ? "SUCCESS" : "FAILED";
  $("#episodeStatus").className = `status-badge ${episode.success ? "success" : "failure"}`;
  const subtask = episode.subtasks?.[state.activeSubtaskIndex];
  $("#trajectoryFocus").textContent = subtask
    ? `TARGET ${String(subtask.id).padStart(2, "0")} · STEP ${subtask.start_step} → ${subtask.end_step}`
    : "FULL EPISODE";
  $("#trajectoryFocus").classList.toggle("active", Boolean(subtask));
  $("#scoreTitle").textContent = subtask ? `Target ${subtask.id} 指标` : "核心指标";
  $("#actionTitle").textContent = subtask ? `Target ${subtask.id} 动作` : "动作构成";
  $("#replayButton").disabled = !hasTrace;
  $("#replayButton").innerHTML = hasTrace ? "<span>▶</span> 回放轨迹" : "<span>—</span> 无轨迹数据";
  renderTrajectoryMetrics(episode, subtask);
  renderTrajectory(episode);
  renderScores(episode, subtask);
  renderActions(subtask || episode);
  renderInsights(episode);
  renderRecoveryLifecycle(episode);
  renderSubtasks(episode);
  renderTargetImage(episode, subtask);
}

function renderTaskBrief(episode) {
  const recovery = episode.recovery;
  const container = $("#taskBrief");
  if (!container) return;
  const effectiveInstruction = recovery?.effective_instruction || episode.instruction;
  if (!recovery?.injection_applied) {
    container.innerHTML = `
      <div class="task-brief-copy">
        <span>执行指令</span>
        <p>${escapeText(effectiveInstruction)}</p>
      </div>
      <span class="task-mode baseline">BASELINE</span>`;
    return;
  }
  container.innerHTML = `
    <div class="task-brief-copy">
      <span>原始任务</span>
      <p>${escapeText(recovery.original_instruction || "—")}</p>
      <span>模型实际收到 · CONTROLLED INJECTION</span>
      <p class="effective-instruction">${highlightInjectedLandmark(effectiveInstruction, recovery.injected_landmark)}</p>
    </div>
    <div class="injection-summary">
      <span class="task-mode injected">INJECTED</span>
      <b>${escapeText(recovery.original_landmark || "—")} → ${escapeText(recovery.injected_landmark || "—")}</b>
      <small>${escapeText(recovery.injection_id || recovery.mismatch_type || "controlled landmark mismatch")}</small>
    </div>`;
}

function highlightInjectedLandmark(instruction, landmark) {
  const escapedInstruction = escapeText(instruction);
  if (!landmark) return escapedInstruction;
  const escapedLandmark = escapeText(landmark);
  return escapedInstruction.replace(escapedLandmark, `<mark>${escapedLandmark}</mark>`);
}

function renderRecoveryLifecycle(episode) {
  const recovery = episode.recovery;
  const container = $("#recoveryLifecycle");
  if (!recovery) {
    container.innerHTML = `<div class="recovery-empty">该 run 没有 Mis-VLN lifecycle trace。</div>`;
    return;
  }
  const status = recovery.validation_outcome !== "pending"
    ? recovery.validation_outcome
    : recovery.recovery_active ? "RECOVERING" : recovery.detected ? "DETECTED" : "OBSERVING";
  const landmark = recovery.injected_landmark
    ? `${escapeText(recovery.original_landmark || "—")} → ${escapeText(recovery.injected_landmark)}`
    : "未注入 landmark mismatch";
  const dialogue = recovery.questions.length
    ? recovery.questions.map((turn, index) => `<li><b>Q${index + 1}</b><span>${escapeText(turn.question)}</span><small>STEP ${turn.step} · ${escapeText(turn.answer || "等待回答")}</small></li>`).join("")
    : `<li class="quiet">尚未触发 Ask</li>`;
  const trigger = recovery.ask_trigger || {};
  const whyToAsk = recovery.question_count ? `
    <div class="ask-reason">
      <div class="ask-reason-heading"><span>WHY ASK · STEP ${recovery.ask_step}</span><b>Mismatch quorum reached</b></div>
      <div class="ask-equation">
        <span><b>${trigger.negative_evidence_count}/${trigger.evidence_threshold}</b> negative evidence</span>
        <i>+</i><span><b>${trigger.source_count}/${trigger.required_sources}</b> evidence sources</span>
        <i>+</i><span><b>${trigger.location_count}/${trigger.required_locations}</b> locations</span>
        <strong>→ ASK</strong>
      </div>
      <p>已完成 ${escapeText((trigger.completed_autonomous_actions || []).join("、") || "自主检查")}；仍无法仅凭 geometry 判断正确 landmark，必须向人确认语义事实。</p>
    </div>` : "";
  container.innerHTML = `
    <div class="recovery-state">
      <span class="recovery-status">${escapeText(String(status).toUpperCase())}</span>
      <strong>${landmark}</strong>
      <small>${recovery.injection_applied ? `INJECTED AT EPISODE START · ${escapeText(recovery.injection_id || "CONTROLLED INJECTION")}` : "BASELINE / NO INJECTION"}</small>
    </div>
    <div class="evidence-grid">
      <div><b>${recovery.negative_evidence_count}</b><span>negative evidence</span></div>
      <div><b>${recovery.source_count}</b><span>sources</span></div>
      <div><b>${recovery.location_count}</b><span>locations</span></div>
      <div><b>${recovery.requery_count}</b><span>re-query</span></div>
    </div>
    ${whyToAsk}
    <ol class="dialogue-turns">${dialogue}</ol>
    <div class="recovery-footer">
      <span>PATCH <b>${escapeText(recovery.fact_status)}</b></span>
      <span>NEXT <b>${escapeText(recovery.next_action || "—")}</b></span>
      <span>REPLAY <b>${recovery.replay_disabled ? "released" : "active / n.a."}</b></span>
    </div>`;
}

function renderTrajectoryMetrics(episode, subtask) {
  const labels = subtask
    ? ["SEGMENT LENGTH", "TARGET DEPTH", "TRACE STEPS", "ACTIONS"]
    : ["PATH LENGTH", "GOAL DIST.", "STEPS", episode.trace_available === false ? "TRACE" : "VLM TARGETS"];
  [$("#pathMetricLabel"), $("#goalMetricLabel"), $("#stepMetricLabel"), $("#callMetricLabel")]
    .forEach((element, index) => element.textContent = labels[index]);
  $("#pathLength").textContent = `${Number(subtask?.distance_m ?? episode.path_length).toFixed(2)} m`;
  $("#goalDistance").textContent = subtask ? `${Number(subtask.depth_m).toFixed(2)} m` : `${Number(episode.distance_to_goal).toFixed(2)} m`;
  $("#stepCount").textContent = subtask?.trace_steps ?? episode.steps;
  $("#vlmCalls").textContent = episode.trace_available === false
    ? "未记录"
    : subtask?.action_count ?? episode.subtasks?.length ?? episode.vlm_calls;
}

function renderEmptyTrajectory() {
  $("#trajectoryChart").innerHTML = `<text x="380" y="185" text-anchor="middle" fill="#77817f" font-size="13">没有符合筛选条件的 Episode</text>`;
}

function renderTrajectory(episode) {
  const svg = $("#trajectoryChart");
  if (!episode.path?.length) {
    svg.innerHTML = `<g class="metrics-only-state">
      <rect x="22" y="23" width="710" height="321" rx="2" fill="#eef1eb" stroke="#cbd1c8"/>
      <text x="377" y="166" text-anchor="middle" fill="#172326" font-size="18" font-family="Manrope" font-weight="700">本次运行未记录轨迹</text>
      <text x="377" y="198" text-anchor="middle" fill="#77817f" font-size="12" font-family="DM Sans">统计指标可正常查看；重新运行时启用 TRACE.ENABLED 可生成轨迹。</text>
      <text x="377" y="231" text-anchor="middle" fill="#526eff" font-size="11" font-family="DM Sans" font-weight="700">METRICS-ONLY · EPISODE ${escapeText(episode.id)}</text>
    </g>`;
    $("#nodeTooltip").style.display = "none";
    return;
  }
  const path = episode.path;
  const points = path.map(([x, y]) => `${x},${y}`).join(" ");
  const activeSubtask = episode.subtasks?.[state.activeSubtaskIndex];
  const focusPoints = activeSubtask
    ? path.slice(activeSubtask.path_start_index, activeSubtask.path_end_index + 1).map(([x, y]) => `${x},${y}`).join(" ")
    : "";
  const grid = Array.from({ length: 14 }, (_, i) => `<path d="M${i * 60} 0V370 M0 ${i * 45}H760"/>`).join("");
  const rooms = `<path d="M22 23H243V115H337V28H732V173H650V344H391V301H217V348H25Z" class="room"/>
    <path d="M243 24V115M337 28V172M24 170H218M218 115V301M391 172V301M650 173H731" class="wall"/>`;
  const areaLabels = `<g class="area-labels"><text x="64" y="51">START AREA</text><text x="555" y="53">TARGET ZONE</text><text x="250" y="327">OBSERVED SPACE</text></g>`;
  const targets = (episode.targets || []).map(([x, y], index) => {
    const subtask = episode.subtasks?.[index];
    const snapshotClass = subtask?.detection_snapshot_available ? "has-detection" : "replay-target";
    return `<g class="target ${snapshotClass} ${index === state.activeSubtaskIndex ? "active" : ""}" data-subtask-index="${index}" tabindex="0" role="button" aria-label="Waypoint ${index + 1}, step ${subtask?.start_step ?? "unknown"}"><circle cx="${x}" cy="${y}" r="12"/><circle cx="${x}" cy="${y}" r="4"/><text x="${x + 10}" y="${y - 10}">${index + 1}</text></g>`;
  }).join("");
  const decisions = (episode.decisions || []).map((decision, index) => {
    const [x, y] = path[Math.min(decision.index, path.length - 1)];
    return `<circle class="decision-node" cx="${x}" cy="${y}" r="6" data-label="${escapeAttribute(decision.label)}" data-step="${decision.step ?? decision.index}" style="--delay:${index * 80}ms"/>`;
  }).join("");
  const askStep = Number(episode.recovery?.ask_step);
  const askMarker = Number.isFinite(askStep) && askStep >= 0
    ? (() => {
        const askIndex = findClosestEpisodePathIndex(episode, askStep);
        const [x, y] = path[Math.min(askIndex, path.length - 1)];
        const trigger = episode.recovery?.ask_trigger || {};
        return `<g class="ask-marker" transform="translate(${x} ${y})" aria-label="Ask triggered at step ${askStep}">
          <circle r="15"/><text y="4" text-anchor="middle">?</text>
          <g class="ask-label"><rect x="18" y="-24" width="186" height="37" rx="4"/><text x="26" y="-9">ASK · STEP ${askStep}</text><text class="ask-evidence-label" x="26" y="5">${trigger.negative_evidence_count} negative · ${trigger.source_count} sources · ${trigger.location_count} locations</text></g>
        </g>`;
      })()
    : "";
  svg.innerHTML = `<style>
    .grid path{stroke:#cbd1c8;stroke-width:.55;opacity:.55}.room{fill:#eef1eb;stroke:#aeb8ae;stroke-width:1.4}.wall{fill:none;stroke:#aeb8ae;stroke-width:4}
    .area-labels{font:700 7px DM Sans;letter-spacing:1.5px;fill:#9aa49d}.route-back{fill:none;stroke:#fff;stroke-width:10;stroke-linecap:round;stroke-linejoin:round}
    .route{fill:none;stroke:#172326;stroke-width:4;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1200;stroke-dashoffset:0;opacity:${activeSubtask ? .2 : 1}}
    .focus-route{fill:none;stroke:#526eff;stroke-width:7;stroke-linecap:round;stroke-linejoin:round}.target{cursor:pointer}.target circle:first-child{fill:#ff795922;stroke:#ff7959;stroke-width:1}.target circle:last-child{fill:#ff7959}
    .target text{font:700 9px DM Sans;fill:#a83e27}.target.replay-target circle:first-child{stroke-dasharray:3 3}.target.active circle:first-child{fill:#526eff33;stroke:#526eff;stroke-width:3}.target.active circle:last-child{fill:#526eff}
    .decision-node{fill:#526eff;stroke:#fff;stroke-width:3;cursor:pointer;animation:pop .35s both;animation-delay:var(--delay)}
    .ask-marker circle{fill:#172326;stroke:#b9f04b;stroke-width:4}.ask-marker>text{fill:#b9f04b;font:800 13px Manrope}.ask-label rect{fill:#172326}.ask-label text{fill:#fff;font:800 9px DM Sans;letter-spacing:.5px}.ask-label .ask-evidence-label{fill:#b9f04b;font-size:8px;letter-spacing:0}
    .start{fill:#b9f04b;stroke:#172326;stroke-width:3}.finish{fill:#172326;stroke:#b9f04b;stroke-width:5}
    @keyframes pop{from{r:0}to{r:6}} body.dark & .room{fill:#26312e}
  </style><g class="grid">${grid}</g>${rooms}${areaLabels}<polyline class="route-back" points="${points}"/><polyline ${focusPoints ? "" : "id=\"activeRoute\""} class="route" points="${points}"/>${focusPoints ? `<polyline id="activeRoute" class="focus-route" points="${focusPoints}"/>` : ""}${targets}${decisions}${askMarker}
  <circle class="start" cx="${path[0][0]}" cy="${path[0][1]}" r="8"/><circle class="finish" cx="${path.at(-1)[0]}" cy="${path.at(-1)[1]}" r="8"/>`;
  bindDecisionTooltips();
  $$(".target").forEach((target) => {
    const select = () => selectSubtask(Number(target.dataset.subtaskIndex));
    target.addEventListener("click", select);
    target.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") select();
    });
  });
}

function findClosestEpisodePathIndex(episode, step) {
  const candidates = episode.subtasks || [];
  if (!candidates.length) return 0;
  const containing = candidates.find((subtask) => step >= subtask.start_step && step <= subtask.end_step);
  if (containing) {
    const duration = Math.max(1, containing.end_step - containing.start_step);
    const progress = Math.min(1, Math.max(0, (step - containing.start_step) / duration));
    return Math.round(containing.path_start_index + (containing.path_end_index - containing.path_start_index) * progress);
  }
  return candidates.reduce((closest, candidate) =>
    Math.abs(candidate.start_step - step) < Math.abs(closest.start_step - step) ? candidate : closest
  ).path_start_index;
}

function escapeAttribute(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
}

function bindDecisionTooltips() {
  const tooltip = $("#nodeTooltip");
  $$(".decision-node").forEach((node) => {
    node.addEventListener("mouseenter", () => {
      const rect = $("#trajectoryChart").getBoundingClientRect();
      tooltip.textContent = `Step ${node.dataset.step} · ${node.dataset.label}`;
      tooltip.style.display = "block";
      tooltip.style.left = `${Number(node.getAttribute("cx")) / 760 * rect.width}px`;
      tooltip.style.top = `${Number(node.getAttribute("cy")) / 370 * rect.height}px`;
    });
    node.addEventListener("mouseleave", () => tooltip.style.display = "none");
  });
}

function renderScores(episode, subtask) {
  const scores = subtask ? [
    ["Distance", Math.min(subtask.distance_m / 10, 1), "#487413", `${subtask.distance_m.toFixed(2)}m`],
    ["Depth", Math.min(subtask.depth_m / 10, 1), "#526eff", `${subtask.depth_m.toFixed(2)}m`],
    ["Traversable", subtask.traversable ? 1 : 0, "#8c5fe8", subtask.traversable ? "YES" : "NO"],
    ["Actions", Math.min(subtask.action_count / 50, 1), "#ff7959", subtask.action_count]
  ] : [
    ["SPL", episode.spl, "#487413"], ["nDTW", episode.ndtw, "#526eff"],
    ["SDTW", episode.sdtw, "#8c5fe8"], ["Success", episode.success ? 1 : 0, "#ff7959"]
  ];
  $("#scoreGrid").innerHTML = scores.map(([label, value, color, displayValue]) => `
    <div class="score-card" style="--score:${Math.max(2, value * 100)}%;--color:${color}">
      <span>${label}</span><strong>${displayValue ?? Number(value).toFixed(label === "Success" ? 0 : 3)}</strong>
      <small>${value >= .6 ? "above median" : value > 0 ? "needs review" : "not achieved"}</small>
    </div>`).join("");
}

function renderActions(episode) {
  if (!episode.actions) {
    $("#actionDonut").style.background = "conic-gradient(#d8ddd5 0 100%)";
    $("#actionDonut").innerHTML = "<div><strong>—</strong><span>未记录</span></div>";
    $("#totalActions").textContent = "trace unavailable";
    $("#actionLegend").innerHTML = `<div><i style="background:#c8cec5"></i><span>动作构成需要 trace 数据</span><b>—</b></div>`;
    return;
  }
  const actions = episode.actions || {};
  const entries = [["forward", "前进", "#487413"], ["left", "左转", "#ff7959"], ["right", "右转", "#526eff"], ["stop", "停止", "#c8cec5"]];
  const total = entries.reduce((sum, [key]) => sum + Number(actions[key] || 0), 0) || episode.steps || 1;
  let cursor = 0;
  const gradients = entries.map(([key,, color]) => {
    const start = cursor; cursor += Number(actions[key] || 0) / total * 100;
    return `${color} ${start}% ${cursor}%`;
  });
  $("#actionDonut").style.background = `conic-gradient(${gradients.join(",")})`;
  $("#actionDonut").innerHTML = `<div><strong>${Math.round((actions.forward || 0) / total * 100)}%</strong><span>前进</span></div>`;
  $("#totalActions").textContent = `${total} actions`;
  $("#actionLegend").innerHTML = entries.map(([key, label, color]) => `<div><i style="background:${color}"></i><span>${label}</span><b>${actions[key] || 0}</b></div>`).join("");
}

function renderInsights(episode) {
  const availabilityInsight = episode.trace_available === false
    ? [["i", "仅包含评测指标", "本次运行未启用 trace；轨迹、动作构成和 VLM 节点不可用。"]]
    : [];
  const insights = availabilityInsight.concat(episode.success
    ? [["↗", "终点收敛良好", `最终距离 ${episode.distance_to_goal.toFixed(2)}m，轨迹已进入成功阈值。`], ["⌁", "路径仍可压缩", `SPL 为 ${episode.spl.toFixed(3)}，转向阶段存在进一步优化空间。`]]
    : [["!", "导航未完成", `${episode.steps} 步后仍距目标 ${episode.distance_to_goal.toFixed(2)}m。`], ["↻", episode.trace_available === false ? "需要结合日志分析" : "疑似重复探索", episode.trace_available === false ? "指标文件不包含动作序列，无法仅凭当前数据判断失败过程。" : "轨迹出现折返，可重点检查目标重投影与卡住恢复。"]]);
  $("#insightsList").innerHTML = insights.map(([icon, title, text]) => `<div class="insight"><span class="insight-icon">${icon}</span><div><strong>${title}</strong><p>${text}</p></div></div>`).join("");
}

function renderSubtasks(episode) {
  const subtasks = episode.subtasks || [];
  $("#nodeEpisodeId").textContent = `#${episode.id}`;
  $("#subtaskTabs").innerHTML = subtasks.length ? subtasks.map((subtask, index) => `
    <button class="${index === state.activeSubtaskIndex ? "active" : ""}" data-index="${index}">
      <span>${String(index + 1).padStart(2, "0")}</span>
      <div><b>${escapeText(subtask.target)}</b><small>STEP ${subtask.start_step} → ${subtask.end_step}</small></div>
      <i class="${subtask.detection_snapshot_available ? "" : "replay"}">${subtask.action === "STOP" ? "STOP" : subtask.detection_snapshot_available ? "LIVE VISION QUERY" : "REPLAY DECISION"}</i>
    </button>`).join("") : `<p class="empty-subtasks">当前 Episode 没有记录 visual_target_projected 事件。</p>`;
  $$("#subtaskTabs button").forEach((button) => button.addEventListener("click", () => selectSubtask(Number(button.dataset.index))));
  const subtask = subtasks[state.activeSubtaskIndex];
  $("#resetSubtaskButton").classList.toggle("active", Boolean(subtask));
  if (!subtask) {
    $("#subtaskDetail").innerHTML = `<div class="subtask-placeholder"><span>⌁</span><div><strong>选择一个 VLM target</strong><p>轨迹、指标和动作构成将同步聚焦到对应子任务。</p></div></div>`;
    return;
  }
  $("#subtaskDetail").innerHTML = `
    <div class="target-brief">
      <span class="target-number">TARGET ${String(subtask.id).padStart(2, "0")}</span>
      <div><p class="kicker">SUBTASK GOAL</p><h3>${escapeText(subtask.target)}</h3></div>
      <span class="status-badge ${subtask.traversable ? "success" : "failure"}">${subtask.traversable ? "TRAVERSABLE" : "BLOCKED"}</span>
    </div>
    <div class="decision-evidence">
      <details>
        <summary><span>LA</span><b>Language decision</b><small>${escapeText(subtask.direction || "—")} · ${escapeText(subtask.action)}</small></summary>
        <p>${escapeText(subtask.language_progress || subtask.language_cot || "Not recorded")}</p>
      </details>
      <details>
        <summary><span>VA</span><b>Vision decision</b><small>BBox ${subtask.bbox ? subtask.bbox.join(", ") : "—"} · depth ${subtask.depth_m.toFixed(2)}m</small></summary>
        <p>${escapeText(subtask.progress || subtask.vision_cot || "Not recorded")}</p>
      </details>
    </div>
    <div class="projection-meta">
      <span><b>MAP TARGET</b>${formatPair(subtask.target_map)}</span>
      <span><b>BBOX</b>${subtask.bbox ? subtask.bbox.join(", ") : "—"}</span>
      <span><b>PLANNER</b>action ${subtask.planner_action ?? "—"}</span>
      <span><b>SEGMENT</b>${subtask.action_count} actions · ${subtask.distance_m.toFixed(2)}m</span>
    </div>`;
}

function renderTargetImage(episode, subtask) {
  const image = $("#targetImage");
  const gallery = $("#directionGallery");
  const empty = $("#imageEmpty");
  const views = subtask?.images?.views;
  if (views) {
    image.removeAttribute("src");
    image.hidden = true;
    gallery.hidden = false;
    empty.hidden = true;
    const direction = views[state.observationDirection] ? state.observationDirection : Object.keys(views)[0];
    const bbox = state.imageMode === "bbox" && direction === "forward"
      ? renderDynamicBbox(subtask.bbox, subtask.target) : "";
    gallery.innerHTML = `
      <figure class="observation-main">
        <img src="${escapeAttribute(views[direction])}" alt="${escapeAttribute(direction)} observation">
        ${bbox}
        <figcaption>${escapeText(direction)} · ${state.imageMode === "bbox" ? "dynamic bbox" : "raw rgb"}</figcaption>
      </figure>
      <div class="observation-directions">
        ${["forward", "left", "behind", "right"].flatMap((viewDirection) => views[viewDirection] ? [`
          <button class="${viewDirection === direction ? "active" : ""}" data-observation-direction="${viewDirection}">
            <img src="${escapeAttribute(views[viewDirection])}" alt="${escapeAttribute(viewDirection)} thumbnail">
            <span>${escapeText(viewDirection)}</span>
          </button>`] : []).join("")}
      </div>`;
    $$("[data-observation-direction]").forEach((button) => button.addEventListener("click", () => {
      state.observationDirection = button.dataset.observationDirection;
      renderTargetImage(episode, subtask);
    }));
    const sourceKind = subtask.images.source_kind === "replay_source"
      ? "历史回放来源" : "当前运行";
    $("#imageStep").textContent = `EP ${episode.id} · DECISION ${subtask.start_step} · IMAGE ${subtask.images.source_step}`;
    $("#imageCaption").textContent = state.imageMode === "bbox"
      ? `${sourceKind}：${subtask.images.source_run_id} · BBox 根据 trace 坐标动态叠加。`
      : `${sourceKind}：${subtask.images.source_run_id} · 四方向真实 RGB observation`;
    return;
  }
  gallery.hidden = true;
  gallery.innerHTML = "";
  if (!subtask?.images?.[state.imageMode]) {
    image.removeAttribute("src");
    image.hidden = true;
    empty.hidden = false;
    $("#imageStep").textContent = "";
    $("#imageCaption").textContent = "点击轨迹上的编号节点或下方子任务卡片。";
    return;
  }
  image.hidden = false;
  empty.hidden = true;
  image.onerror = () => {
    if (state.imageMode === "bbox" && views) {
      image.hidden = true;
      gallery.hidden = false;
      gallery.innerHTML = ["forward", "left", "behind", "right"].flatMap((direction) =>
        views[direction]
          ? [`<figure><img src="${escapeAttribute(views[direction])}" alt="${escapeAttribute(direction)} view"><figcaption>${escapeText(direction)}</figcaption></figure>`]
          : []
      ).join("");
      $("#imageCaption").textContent = `本次运行没有独立 BBox 标注图；已显示 ${subtask.images.source_run_id} 保存的四方向真实 RGB。`;
      return;
    }
    image.hidden = true;
    empty.hidden = false;
    empty.textContent = `Episode ${episode.id} · Step ${subtask.start_step} 没有可用 snapshot`;
  };
  image.dataset.fallback = "";
  image.src = subtask.images[state.imageMode];
  $("#imageStep").textContent = `EP ${episode.id} · STEP ${subtask.start_step}`;
  $("#imageCaption").textContent = state.imageMode === "bbox" && !subtask.detection_snapshot_available
    ? `该 waypoint 来自 deterministic replay，没有为本次运行重新生成 BBox snapshot；如加载失败会自动显示 RGB observation。`
    : subtask.target;
}

function renderDynamicBbox(bbox, target) {
  if (!Array.isArray(bbox) || bbox.length !== 4) {
    return `<span class="bbox-unavailable">本次决策没有可用 BBox 坐标</span>`;
  }
  const [x1, y1, x2, y2] = bbox.map(Number);
  const left = Math.max(0, Math.min(100, x1 / 640 * 100));
  const top = Math.max(0, Math.min(100, y1 / 480 * 100));
  const width = Math.max(0, Math.min(100 - left, (x2 - x1) / 640 * 100));
  const height = Math.max(0, Math.min(100 - top, (y2 - y1) / 480 * 100));
  return `<div class="dynamic-bbox" style="left:${left}%;top:${top}%;width:${width}%;height:${height}%"><span>${escapeText(target || "selected target")}</span></div>`;
}

function selectSubtask(index) {
  state.activeSubtaskIndex = index;
  state.observationDirection = "forward";
  renderEpisode();
  switchView("nodes", false);
}

function resetSubtaskFocus() {
  state.activeSubtaskIndex = null;
  renderEpisode();
}

function escapeText(value) {
  const element = document.createElement("div");
  element.textContent = String(value ?? "");
  return element.innerHTML;
}

function formatPair(value) {
  return Array.isArray(value) ? `[${value.map((item) => Number(item).toFixed(0)).join(", ")}]` : "—";
}

function selectEpisode(id) {
  state.selectedId = id;
  state.activeSubtaskIndex = state.currentView === "nodes" && selectedEpisode()?.subtasks?.length ? 0 : null;
  $("#episodeSelect").value = id;
  $$("#resultsTableBody tr").forEach((row) => row.classList.toggle("selected", row.dataset.episodeId === id));
  renderEpisode();
}

function switchView(viewName, resetSelection = true) {
  state.currentView = viewName;
  const showOverview = viewName === "overview";
  const showExperiments = viewName === "experiments";
  const showRuns = viewName === "runs";
  $("#runSummary").hidden = !showRuns;
  $("#overviewView").hidden = !showOverview;
  $("#experimentView").hidden = !showExperiments;
  $("#runView").hidden = !showRuns;
  $("#nodeView").hidden = viewName !== "nodes";
  document.body.dataset.dashboardView = viewName;
  const titles = {
    overview: "Evaluation <span>overview</span>",
    experiments: "Experiment <span>results</span>",
    runs: "Run <span>inspector</span>",
    nodes: "Run <span>decision detail</span>"
  };
  $("#pageTitle").innerHTML = titles[viewName] || titles.overview;
  const activeNavigationView = viewName === "nodes" ? "runs" : viewName;
  $$("[data-view]").forEach((button) => button.classList.toggle("active", button.dataset.view === activeNavigationView));
  if (resetSelection) {
    const episode = selectedEpisode();
    state.activeSubtaskIndex = viewName === "nodes" && episode?.subtasks?.length ? 0 : null;
    if (showRuns || viewName === "nodes") renderEpisode();
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function replayTrajectory() {
  clearTimeout(state.replayTimer);
  const route = $("#activeRoute");
  if (!route) return;
  const length = route.getTotalLength();
  route.style.transition = "none"; route.style.strokeDasharray = length; route.style.strokeDashoffset = length;
  route.getBoundingClientRect();
  route.style.transition = "stroke-dashoffset 3.2s cubic-bezier(.35,.05,.2,1)"; route.style.strokeDashoffset = 0;
  $("#replayButton").innerHTML = "<span>■</span> 回放中";
  state.replayTimer = setTimeout(() => $("#replayButton").innerHTML = "<span>▶</span> 回放轨迹", 3300);
}

$("#episodeSelect").addEventListener("change", (event) => selectEpisode(event.target.value));
$("#replayButton").addEventListener("click", replayTrajectory);
$("#openNodeInspector").addEventListener("click", () => {
  const episode = selectedEpisode();
  state.activeSubtaskIndex = episode?.subtasks?.length ? 0 : null;
  renderEpisode();
  switchView("nodes", false);
});
$("#themeButton").addEventListener("click", () => document.body.classList.toggle("dark"));
$("#stopServerButton").addEventListener("click", async () => {
  if (!window.confirm("确定停止 LaViRA 本地可视化服务吗？")) return;
  const button = $("#stopServerButton");
  button.disabled = true;
  button.innerHTML = "<span></span>正在停止…";
  try {
    const response = await fetch("/__shutdown__", { method: "POST" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    document.body.innerHTML = '<main class="shutdown-screen"><div><span>■</span><h1>服务已停止</h1><p>可以关闭此页面；需要再次查看时，请双击桌面的“LaViRA 数据看板”。</p></div></main>';
  } catch (error) {
    button.disabled = false;
    button.innerHTML = "<span></span>停止服务";
    alert("当前服务不支持网页停止。请先关闭旧的 http.server，再通过桌面图标重新启动。");
  }
});
$("#searchInput").addEventListener("input", () => { renderEpisodeOptions(); state.activeSubtaskIndex = null; renderEpisode(); });
$("#fileInput").addEventListener("change", async (event) => {
  const file = event.target.files[0]; if (!file) return;
  try {
    const text = await file.text();
    const data = file.name.toLowerCase().endsWith(".jsonl")
      ? buildDashboardRun(parseJsonLines(text), { name: file.name })
      : JSON.parse(text);
    initializeDashboard(data);
    $("#dataStatus").textContent = file.name;
  } catch (error) {
    console.error(error);
    alert(`数据解析失败：${error.message}`);
  }
});
$("#resultFilter").addEventListener("click", (event) => {
  if (!event.target.dataset.filter) return;
  state.filter = event.target.dataset.filter;
  $$("#resultFilter button").forEach((button) => button.classList.toggle("active", button === event.target));
  renderEpisodeOptions(); state.activeSubtaskIndex = null; renderEpisode();
});
$("#resetSubtaskButton").addEventListener("click", resetSubtaskFocus);
$("#imageModes").addEventListener("click", (event) => {
  if (!event.target.dataset.mode) return;
  state.imageMode = event.target.dataset.mode;
  $$("#imageModes button").forEach((button) => button.classList.toggle("active", button === event.target));
  renderTargetImage(selectedEpisode(), selectedEpisode()?.subtasks?.[state.activeSubtaskIndex]);
});
$("#experimentSelect").addEventListener("change", (event) => {
  if (!event.target.value) return;
  selectExperiment(event.target.value).catch((error) => {
    console.error(error);
    $("#experimentLoadStatus").textContent = "LOAD FAILED";
  });
});
$("#conditionMetricTabs").addEventListener("click", (event) => {
  if (!event.target.dataset.metric) return;
  state.experimentMetric = event.target.dataset.metric;
  $$("#conditionMetricTabs button").forEach((button) => button.classList.toggle("active", button === event.target));
  renderConditionChart(state.experimentData?.summary?.condition_summary || {});
});
$$("[data-view]").forEach((button) => button.addEventListener("click", () => switchView(button.dataset.view)));
document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") { event.preventDefault(); $("#searchInput").focus(); }
});
loadDataSource();
loadExperimentSources().catch((error) => {
  console.error(error);
  $("#experimentLoadStatus").textContent = "UNAVAILABLE";
});
$("#runSelect").addEventListener("change", (event) => {
  if (!event.target.value) return;
  selectRun(event.target.value).catch((error) => {
    console.error(error);
    $("#runLoadStatus").textContent = "LOAD FAILED";
  });
});
