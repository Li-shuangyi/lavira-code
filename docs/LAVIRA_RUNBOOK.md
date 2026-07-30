# LaViRA Local Runbook

Status: **current — 2026-07-29**

Repository:

```text
/home/lishuangyi/Mis-VLN/lavira-code
```

All executions must use the canonical Run layout under
`artifacts/runs/<run-id>/`. See [ARTIFACT_LAYOUT.md](ARTIFACT_LAYOUT.md).

## 1. Preflight

```bash
cd /home/lishuangyi/Mis-VLN/lavira-code
source ./activate_env.sh
nvidia-smi
```

The project expects `.env.r2r`. Create it from the example when missing:

```bash
cp .env.r2r.example .env.r2r
```

Required model variables:

```text
LA_API_KEY
LA_BASE_URL
LA_MODEL_NAME
VA_API_KEY
VA_BASE_URL
VA_MODEL_NAME
```

Do not print `.env.r2r` or copy secrets into logs, manifests, reports, or
commits.

## 2. Single-episode diagnostic run

Default controlled episode:

```bash
./eval_scripts/debug_r2r_episode.sh 312
```

Another episode:

```bash
./eval_scripts/debug_r2r_episode.sh <episode-id>
```

Extra config overrides follow the episode ID:

```bash
./eval_scripts/debug_r2r_episode.sh 312 \
  TASK_CONFIG.ENVIRONMENT.MAX_EPISODE_STEPS 500 \
  INJECTION.ENABLED True \
  INJECTION.CONFIG_PATH injection_configs/episode_312_incorrect_landmark.json
```

Override the generated Run ID:

```bash
LAVIRA_EXP_NAME=<run-id> ./eval_scripts/debug_r2r_episode.sh 312
```

Despite the legacy environment-variable name, `LAVIRA_EXP_NAME` selects the
Run ID. Experiment identity is separate and is supplied through
`LAVIRA_PROTOCOL_ID` when a registered protocol requires it.

The script prints the exact Run root. Inspect:

```text
artifacts/runs/<run-id>/manifest.json
artifacts/runs/<run-id>/logs/console.log
artifacts/runs/<run-id>/traces/episode_trace.jsonl
artifacts/runs/<run-id>/metrics/
artifacts/runs/<run-id>/images/<episode-id>/
```

## 3. Full R2R evaluation

Foreground:

```bash
./eval_scripts/run_r2r.sh
```

The wrapper:

1. loads `.env.r2r`;
2. validates required model variables;
3. removes unsupported `socks://` `ALL_PROXY` values;
4. delegates to `eval_scripts/r2r.sh`;
5. creates one Run root and writes `logs/console.log`.

Do not launch an unbounded or costly GPU/API run without an approved protocol
when the result will support a research claim.

## 4. Registered Run metadata

Registered reconstruction runs set:

```bash
LAVIRA_EXP_NAME=<run-id> \
LAVIRA_PROTOCOL_ID=<experiment-or-protocol-id> \
LAVIRA_TRIAL_INDEX=<trial-index> \
LAVIRA_SOURCE_RUN_ID=<source-run-id> \
./eval_scripts/debug_r2r_episode.sh 312 ...
```

These values are written into `manifest.json`. The Run ID identifies one
execution; the protocol/experiment ID groups related Runs.

## 5. Monitoring

Resolve the exact Run ID from launcher output or `artifacts/runs/`:

```bash
ls -lt artifacts/runs/
tail -100 artifacts/runs/<run-id>/logs/console.log
```

Follow the selected Run:

```bash
tail -f artifacts/runs/<run-id>/logs/console.log
```

Process inspection:

```bash
ps -ef | grep -E '[r]un_mp.py|multiprocessing.spawn|resource_tracker'
nvidia-smi
```

Waiting for a remote model may leave GPU utilization near zero. Determine
progress from the selected Run log and trace rather than GPU utilization alone.

## 6. Safe termination

First resolve the exact owned `run_mp.py` PID:

```bash
ps -ef | grep '[r]un_mp.py'
```

Then request graceful termination:

```bash
kill -TERM <exact-pid>
```

Re-run process inspection before terminating any remaining worker. Never kill
broad Python process groups without resolving ownership.

An interrupted Run remains diagnostic evidence. Do not reuse its Run ID for a
fixed candidate.

## 7. Reading results

Recommended order:

1. `manifest.json` — Run/Experiment identity, paths, source and config;
2. `logs/console.log` — model and runtime diagnostics;
3. `traces/episode_trace.jsonl` — structured causal events;
4. `metrics/stats_ep_ckpt_*.json` — per-episode metrics;
5. `metrics/model_usage_stats_*.json` — model calls and tokens;
6. `images/<episode-id>/` — visual evidence and waypoint frames.

Core navigation metrics:

- `steps_taken`
- `distance_to_goal`
- `success`
- `oracle_success`
- `path_length`
- `spl`
- `ndtw`
- `sdtw`

Mis-VLN failures may additionally contain `terminal_reason` and
`failed_clarification_count`.

## 8. Deterministic replay

Replay source:

```text
artifacts/runs/<source-run-id>/traces/episode_trace.jsonl
```

Relevant overrides:

```text
DECISION_REPLAY.ENABLED True
DECISION_REPLAY.TRACE_PATH <source-trace>
DECISION_REPLAY.MODE full
```

Use `full` for behavioral equivalence without LA/VA model calls. Use
`prefix_until_recovery` only when a registered treatment requires live
post-recovery decisions.

## 9. Dashboard

```bash
.venv/bin/python visualization-demo/visualization_server.py
```

The Dashboard discovers `manifest.json`, groups Runs by Experiment, and reads
their traces, metrics, and images. Dashboard/exporter views are
non-authoritative; canonical storage remains ID-referenced.

## 10. Common failures

### Missing API configuration

Run through `eval_scripts/run_r2r.sh` or
`eval_scripts/debug_r2r_episode.sh`; both validate `.env.r2r`.

### Proxy scheme error

The wrappers remove `socks://` `ALL_PROXY` values unsupported by `httpx`.

### API 401/403/404/429

- 401: invalid key or endpoint pairing;
- 403: model permission missing;
- 404: model identifier or region mismatch;
- 429: rate, token, or account quota.

Do not reinterpret a provider failure as an experimental result.

### CUDA out of memory

Confirm only the intended worker owns GPU memory. Single-episode diagnostics
use one process and GPU 0 by default.

### Missing final aggregate files

Interrupted Runs may retain completed per-episode checkpoints without final
aggregate metrics. Treat missing registered artifacts as missing data; do not
impute them.

## 11. Current mechanism reference

Injection, evidence quorum, dialogue recovery, replay semantics, and R2 Gate
status are summarized in [CURRENT_SYSTEM.md](CURRENT_SYSTEM.md). Historical
mechanism notes and experiment reports live under [archive/](archive/README.md).
