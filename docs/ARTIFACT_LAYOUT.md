# Experiment Artifact Layout

Every execution writes to one directory identified by its run ID:

```text
artifacts/runs/<run-id>/
├── manifest.json
├── traces/
│   └── episode_trace.jsonl
├── metrics/
│   ├── stats_ep_ckpt_*.json
│   └── model_usage_stats_*.json
├── images/
│   ├── <episode-id>/
│   └── maps/
├── logs/
│   ├── console.log
│   ├── main.log
│   └── worker_<rank>.log
├── checkpoints/
├── tensorboard/
└── video/
```

`run_mp.py` owns this layout. Evaluation scripts select the run ID,
but individual modules must not construct root-level output paths.

An experiment groups one or more runs without duplicating raw outputs:

```text
artifacts/experiments/<experiment-id>/
├── protocol.json
├── trials.jsonl
├── summary.json
└── summary.md
```

Each schema-v2 run manifest has distinct `run_id` and `experiment_id` fields.
Older manifests remain readable: `run.protocol_id` supplies the experiment
group and the directory name supplies the run ID.

## Examples

```text
artifacts/runs/debug-ep312-0728-170000/traces/episode_trace.jsonl
artifacts/runs/debug-ep312-0728-170000/images/312/
artifacts/runs/debug-ep312-0728-170000/logs/console.log
```

Decision replay should reference:

```text
artifacts/runs/<source-run-id>/traces/episode_trace.jsonl
```

The whole run can be retained, archived, or removed as one directory.
Project-level experiment claims remain indexed in
`../../experiments/registry.md`.

The local dashboard discovers runs from `manifest.json` automatically and
groups its run selector by experiment ID:

```bash
.venv/bin/python visualization-demo/visualization_server.py
```

Its run selector reads traces, all worker metric files, and episode images from
the selected run. Mis-VLN traces also populate the recovery lifecycle view:
controlled injection, accumulated evidence, Ask turns, patch status,
validation outcome, and re-query count.
