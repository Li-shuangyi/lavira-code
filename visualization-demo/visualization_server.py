#!/usr/bin/env python3
"""Serve the LaViRA dashboard locally and expose a safe shutdown endpoint."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import threading
import webbrowser
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HOST = "127.0.0.1"
PORT = 4173
PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parent
RUNS_ROOT = PROJECT_ROOT / "artifacts" / "runs"
EXPERIMENTS_ROOT = PROJECT_ROOT / "artifacts" / "experiments"
DASHBOARD_URL = os.environ.get(
    "LAVIRA_DASHBOARD_URL",
    f"http://{HOST}:{PORT}/visualization-demo/",
)


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def load_experiment_protocol(experiment_id: str) -> dict:
    for path in (PROJECT_ROOT / "experiment_protocols").glob("*.json"):
        protocol = _read_json(path)
        if protocol and protocol.get("protocol_id") == experiment_id:
            return protocol
    return {}


def _run_status_command(command: list[str]) -> str:
    try:
        return subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _active_run_id(process_output: str) -> str | None:
    match = re.search(
        r"(?:--exp_name\s+|LAVIRA_EXP_NAME=)([A-Za-z0-9._-]+)",
        process_output,
    )
    return match.group(1) if match else None


def _treatment_status(manifest: dict | None, run_id: str | None) -> dict:
    protocol_id = (manifest or {}).get("execution", {}).get("protocol_id")
    protocol = None
    if protocol_id:
        for path in (PROJECT_ROOT / "experiment_protocols").glob("*.json"):
            candidate = _read_json(path)
            if candidate and candidate.get("protocol_id") == protocol_id:
                protocol = candidate
                break
    contract = (protocol or {}).get("treatment_contract")
    experiment_id = protocol_id or ""
    return {
        "protocol_id": protocol_id,
        "planned": contract,
        "actual": _read_json(RUNS_ROOT / run_id / "treatment_delivery.json")
        if run_id else None,
        "gate": _read_json(
            EXPERIMENTS_ROOT / experiment_id / "treatment_gate.json"
        ) if experiment_id else None,
    }


def build_night_status(command_runner=_run_status_command) -> dict:
    runtime_root = REPO_ROOT / "harness" / "runtime"
    service_text = command_runner([
        "systemctl", "--user", "show", "mis-vln-codex-night.service",
        "--property=ActiveState,SubState,MainPID",
    ])
    service = dict(
        line.split("=", 1) for line in service_text.splitlines() if "=" in line
    )
    process_text = command_runner(["ps", "-eo", "pid,etimes,args"])
    process_lines = [
        line.strip() for line in process_text.splitlines()
        if any(marker in line for marker in (
            "run_mp.py", "debug_r2r_episode.sh", "codex exec",
        ))
        and "visualization_server.py" not in line
    ]
    run_id = _active_run_id("\n".join(process_lines))
    latest_event = None
    if run_id:
        trace_path = RUNS_ROOT / run_id / "traces" / "episode_trace.jsonl"
        try:
            lines = [line for line in trace_path.read_text(encoding="utf-8").splitlines() if line]
            latest_event = json.loads(lines[-1]) if lines else None
        except (OSError, json.JSONDecodeError):
            pass
    gpu_text = command_runner([
        "nvidia-smi", "--query-gpu=index,memory.used,memory.total,utilization.gpu",
        "--format=csv,noheader,nounits",
    ])
    journal = command_runner([
        "journalctl", "--user", "-u", "mis-vln-codex-night.service",
        "-n", "60", "--no-pager", "--output=short-iso",
    ])
    service_active = service.get("ActiveState") == "active"
    manifest = _read_json(runtime_root / "active-night-run.json")
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "state": "background" if service_active else (
            "foreground" if process_lines else "idle"
        ),
        "mode": _read_json(runtime_root / "agent-mode.json"),
        "manifest": manifest,
        "checkpoint": _read_json(runtime_root / "night-checkpoint.json"),
        "latest_report": _read_json(runtime_root / "latest-report.json"),
        "service": {
            "active": service_active,
            "state": service.get("ActiveState", "unknown"),
            "substate": service.get("SubState", "unknown"),
            "pid": service.get("MainPID", "0"),
        },
        "active_run": {
            "run_id": run_id,
            "processes": process_lines,
            "latest_event": latest_event,
        },
        "treatment": _treatment_status(manifest, run_id),
        "gpu": [line.strip() for line in gpu_text.splitlines() if line.strip()],
        "journal": journal.splitlines(),
    }


def _project_url(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    relative = path.resolve().relative_to(project_root.resolve())
    return "/" + relative.as_posix()


def build_run_image_index(
    run_dir: Path,
    project_root: Path = PROJECT_ROOT,
    source_run_id: str | None = None,
) -> dict[str, list[dict]]:
    index: dict[str, list[dict]] = {}
    images_root = run_dir / "images"
    if not images_root.is_dir():
        return index
    for waypoint_dir in images_root.glob("*/waypoints/waypoint_*_step*"):
        episode_id = waypoint_dir.parent.parent.name
        try:
            waypoint_text, step_text = waypoint_dir.name.split("_step", 1)
            waypoint_id = int(waypoint_text.removeprefix("waypoint_"))
            step = int(step_text)
        except ValueError:
            continue
        views = {}
        for direction in ("forward", "left", "behind", "right"):
            candidates = sorted(waypoint_dir.glob(f"{direction}_*deg.png"))
            if candidates:
                views[direction] = _project_url(
                    candidates[0], project_root
                )
        if views:
            index.setdefault(episode_id, []).append(
                {
                    "step": step,
                    "waypoint_id": waypoint_id,
                    "views": views,
                    "source_run_id": source_run_id or run_dir.name,
                    "source_kind": (
                        "replay_source" if source_run_id else "current_run"
                    ),
                }
            )
    for records in index.values():
        records.sort(key=lambda item: (item["step"], item["waypoint_id"]))
    return index


def _decision_replay_run_dir(manifest: dict) -> Path | None:
    run_metadata = manifest.get("run", {})
    source_run_id = run_metadata.get("source_run_id")
    if (
        isinstance(source_run_id, str)
        and source_run_id
        and (RUNS_ROOT / source_run_id).is_dir()
    ):
        return RUNS_ROOT / source_run_id
    source_path = run_metadata.get("decision_replay_source")
    if isinstance(source_path, str) and source_path:
        candidate = Path(source_path)
        if not candidate.is_absolute():
            candidate = PROJECT_ROOT / candidate
        for parent in candidate.resolve().parents:
            if parent.parent == RUNS_ROOT.resolve():
                return parent
    return None


def build_run_source(
    run_dir: Path,
    project_root: Path = PROJECT_ROOT,
) -> dict:
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    trace_path = run_dir / "traces" / "episode_trace.jsonl"
    metrics_candidates = sorted(
        (run_dir / "metrics").glob("stats_ep_ckpt_*.json")
    )
    run_metadata = manifest.get("run", {})
    run_id = manifest.get("run_id", run_dir.name)
    experiment_id = manifest.get("experiment_id")
    if not experiment_id or experiment_id == run_id:
        experiment_id = run_metadata.get("protocol_id", "UNREGISTERED")
    source = {
        "run": {
            "name": run_id,
            "run_id": run_id,
            "experiment_id": experiment_id,
            "split": run_metadata.get("split", "val_unseen"),
            "generated_at": manifest.get("created_at", ""),
            "image_root": _project_url(run_dir / "images", project_root),
            "manifest_url": _project_url(manifest_path, project_root),
            "run_type": run_metadata.get("run_type", "unknown"),
            "image_index": build_run_image_index(
                run_dir, project_root
            ),
        },
        "traces": (
            [_project_url(trace_path, project_root)]
            if trace_path.is_file()
            else []
        ),
    }
    if not source["run"]["image_index"]:
        replay_run_dir = _decision_replay_run_dir(manifest)
        if replay_run_dir is not None:
            source["run"]["image_index"] = build_run_image_index(
                replay_run_dir,
                project_root,
                source_run_id=replay_run_dir.name,
            )
    if metrics_candidates:
        source["metrics"] = [
            _project_url(metric_path, project_root)
            for metric_path in metrics_candidates
        ]
    return source


def discover_runs(
    runs_root: Path = RUNS_ROOT,
    project_root: Path = PROJECT_ROOT,
) -> list[dict]:
    if not runs_root.is_dir():
        return []
    runs = []
    for manifest_path in runs_root.glob("*/manifest.json"):
        try:
            source = build_run_source(manifest_path.parent, project_root)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        source["available"] = {
            "trace": bool(source["traces"]),
            "metrics": bool(source.get("metrics")),
            "images": (manifest_path.parent / "images").is_dir(),
        }
        runs.append(source)
    return sorted(
        runs,
        key=lambda item: (
            item["run"].get("generated_at", ""),
            item["run"]["name"],
        ),
        reverse=True,
    )


def normalize_experiment_summary(summary: dict) -> dict:
    normalized = dict(summary)
    records = summary.get("records")
    if not isinstance(records, list):
        return normalized
    normalized.setdefault("canonical_runs", summary.get("completed_runs", len(records)))
    normalized.setdefault("maximum_claim", summary.get("claim_boundary"))
    paired = summary.get("paired_mechanism_vs_frozen_injected") or summary.get("paired_mechanism_vs_injected", {})
    normalized.setdefault("primary", {
        "paired_wins": paired.get("wins", 0),
        "paired_losses": paired.get("losses", 0),
        "paired_ties": paired.get("ties", 0),
        "success_delta_mechanism_minus_injected": paired.get(
            "success_difference",
            float(paired.get("wins", 0)) - float(paired.get("losses", 0)),
        ),
    })
    if "interpretation" not in normalized and summary.get("status") == "complete":
        normalized["interpretation"] = (
            "positive_signal"
            if paired.get("success_difference", 0) > 0 and paired.get("wins", 0) > paired.get("losses", 0)
            else "no_positive_signal"
        )
    if not isinstance(normalized.get("paired_episode_results"), dict):
        paired_results = {}
        for record in records:
            episode_id = str(record["episode_id"])
            unit_id = (
                f"r{record['replicate']}-ep{episode_id}"
                if "replicate" in record else episode_id
            )
            paired_results.setdefault(unit_id, {})[record["condition"]] = {
                **record.get("metrics", {}),
                "run_id": record.get("run_id"),
            }
        normalized["paired_episode_results"] = paired_results
    if not isinstance(normalized.get("condition_summary"), dict):
        metrics = [record.get("metrics", {}) for record in records]
        n = len(metrics)
        normalized["condition_summary"] = {"mechanism": {
            "n": n,
            "successes": sum(float(item.get("success", 0)) for item in metrics),
            "mean_spl": sum(float(item.get("spl", 0)) for item in metrics) / n if n else 0,
            "mean_ndtw": sum(float(item.get("ndtw", 0)) for item in metrics) / n if n else 0,
            "mean_steps_taken": sum(float(item.get("steps_taken", 0)) for item in metrics) / n if n else 0,
        }}
    return normalized


def attach_experiment_contract(summary: dict, protocol: dict) -> dict:
    enriched = dict(summary)
    enriched.setdefault("experiment_type", protocol.get("experiment_type", "unclassified"))
    enriched.setdefault("title", protocol.get("title"))
    enriched.setdefault("evaluation_contract", protocol.get("evaluation_contract"))
    enriched.setdefault("comparison_contract", protocol.get("comparison_contract"))
    contract = protocol.get("comparison_contract") or protocol.get("evaluation_contract") or {}
    declared_conditions = contract.get("conditions", {})
    if isinstance(enriched.get("condition_summary"), dict):
        enriched["condition_summary"] = {
            condition: {
                **metrics,
                **({"label": declared_conditions[condition]["label"]}
                   if declared_conditions.get(condition, {}).get("label") else {}),
                **({"role": declared_conditions[condition]["role"]}
                   if declared_conditions.get(condition, {}).get("role") else {}),
            }
            for condition, metrics in enriched["condition_summary"].items()
        }
    return enriched


def build_episode_comparison(summary: dict) -> dict | None:
    paired = summary.get("paired_episode_results")
    conditions = summary.get("condition_summary")
    if not isinstance(paired, dict) or not isinstance(conditions, dict):
        return None
    sources = summary.get("condition_sources", {})
    condition_order = list(conditions)
    lifecycle_by_run = {}
    for record in summary.get("records", []):
        lifecycle = record.get("treatment", {}).get("lifecycle") or record.get("lifecycle", {})
        lifecycle_by_run[record.get("run_id")] = lifecycle
    episodes = []
    for unit_id, results in paired.items():
        if "-ep" in unit_id and unit_id.startswith("r"):
            prefix, episode_id = unit_id.split("-ep", 1)
            replicate = int(prefix[1:])
        else:
            episode_id = unit_id
            replicate = None
        row = {"unit_id": unit_id, "replicate": replicate, "episode_id": episode_id}
        for condition in condition_order:
            result = results.get(condition, {})
            lifecycle = lifecycle_by_run.get(result.get("run_id"), {})
            row[condition] = {
                **result,
                "experiment_id": sources.get(condition, {}).get("source_protocol"),
                "opportunity": bool(lifecycle.get("opportunity") or lifecycle.get("mismatch_opportunity")),
                "activation": bool(lifecycle.get("activation") or lifecycle.get("mismatch_activated")),
            }
        episodes.append(row)
    source_text = ", ".join(
        f"{condition}={source['source_protocol']}:{source['source_condition']}"
        for condition, source in sources.items()
    )
    return {
        "title": f"{summary.get('protocol_id', 'Experiment')} · paired evidence",
        "note": (
            f"来源由实验契约固定：{source_text}。"
            if source_text else "按注册序列逐单元配对。"
        ),
        "condition_order": condition_order,
        "conditions": conditions,
        "episodes": episodes,
    }


def discover_experiments(
    experiments_root: Path = EXPERIMENTS_ROOT,
) -> list[dict]:
    if not experiments_root.is_dir():
        return []
    experiments = []
    for summary_path in experiments_root.glob("*/summary.json"):
        try:
            raw_summary = json.loads(summary_path.read_text(encoding="utf-8"))
            experiment_id = str(
                raw_summary.get("protocol_id") or summary_path.parent.name
            )
            summary = normalize_experiment_summary(attach_experiment_contract(
                raw_summary, load_experiment_protocol(experiment_id)
            ))
        except (OSError, json.JSONDecodeError):
            continue
        if not (
            isinstance(summary.get("condition_summary"), dict)
            and isinstance(summary.get("paired_episode_results"), dict)
        ):
            continue
        experiments.append(
            {
                "experiment_id": str(
                    summary.get("protocol_id") or summary_path.parent.name
                ),
                "experiment_type": summary.get("experiment_type", "unclassified"),
                "status": summary.get("status", "unknown"),
                "interpretation": summary.get(
                    "interpretation", "unreported"
                ),
                "canonical_runs": summary.get("canonical_runs", 0),
            }
        )
    return sorted(
        experiments,
        key=lambda item: item["experiment_id"],
        reverse=True,
    )


def build_experiment_source(experiment_dir: Path) -> dict:
    raw_summary = json.loads(
        (experiment_dir / "summary.json").read_text(encoding="utf-8")
    )
    experiment_id = str(raw_summary.get("protocol_id") or experiment_dir.name)
    summary = normalize_experiment_summary(attach_experiment_contract(
        raw_summary, load_experiment_protocol(experiment_id)
    ))
    trials_path = experiment_dir / "trials.jsonl"
    trials = []
    if trials_path.is_file():
        for line in trials_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                trials.append(json.loads(line))
    elif isinstance(summary.get("records"), list):
        trials = [
            {
                "episode_id": (
                    f"r{record['replicate']}-ep{record['episode_id']}"
                    if "replicate" in record else str(record["episode_id"])
                ),
                "condition": record["condition"],
                "run_id": record.get("run_id"),
                **record.get("lifecycle", {}),
            }
            for record in summary["records"]
        ]
    source = {"summary": summary, "trials": trials}
    comparison = build_episode_comparison(summary)
    if comparison:
        source["episode_comparison"] = comparison
    return source


class DashboardRequestHandler(SimpleHTTPRequestHandler):
    server_version = "LaViRADashboard/1.0"

    def end_headers(self) -> None:
        # The dashboard data source changes between experiments. Prevent an
        # already-open browser tab from retaining an older manifest or script.
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_POST(self) -> None:
        if self.path != "/__shutdown__" or self.client_address[0] != HOST:
            self.send_error(404)
            return
        response = json.dumps({"status": "stopping"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def do_GET(self) -> None:
        request_path = unquote(urlparse(self.path).path)
        if request_path == "/api/night-status":
            self._send_json(build_night_status())
            return
        if request_path == "/api/runs":
            self._send_json({"runs": discover_runs()})
            return
        if request_path == "/api/experiments":
            self._send_json({"experiments": discover_experiments()})
            return
        if request_path.startswith("/api/experiments/"):
            experiment_id = request_path.removeprefix("/api/experiments/")
            if "/" in experiment_id or experiment_id in {"", ".", ".."}:
                self.send_error(400, "Invalid experiment ID")
                return
            try:
                source = build_experiment_source(
                    EXPERIMENTS_ROOT / experiment_id
                )
            except FileNotFoundError:
                self.send_error(404, "Experiment not found")
                return
            except (OSError, json.JSONDecodeError):
                self.send_error(422, "Invalid experiment artifacts")
                return
            self._send_json(source)
            return
        if request_path.startswith("/api/runs/"):
            run_id = request_path.removeprefix("/api/runs/")
            if "/" in run_id or run_id in {"", ".", ".."}:
                self.send_error(400, "Invalid run ID")
                return
            run_dir = RUNS_ROOT / run_id
            try:
                source = build_run_source(run_dir)
            except FileNotFoundError:
                self.send_error(404, "Run not found")
                return
            except (OSError, ValueError, json.JSONDecodeError):
                self.send_error(422, "Invalid run manifest")
                return
            self._send_json(source)
            return
        super().do_GET()

    def _send_json(self, payload: dict) -> None:
        response = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, message_format: str, *args: object) -> None:
        print(f"[dashboard] {self.address_string()} — {message_format % args}")


def port_is_active() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.25)
        return probe.connect_ex((HOST, PORT)) == 0


def main() -> None:
    if port_is_active():
        print(f"Dashboard server is already running: {DASHBOARD_URL}")
        webbrowser.open(DASHBOARD_URL)
        return

    handler = partial(DashboardRequestHandler, directory=str(PROJECT_ROOT))
    server = ThreadingHTTPServer((HOST, PORT), handler)
    server.daemon_threads = True
    print(f"LaViRA dashboard: {DASHBOARD_URL}")
    print("Use the red “停止服务” button in the page to stop this server.")
    threading.Timer(0.4, webbrowser.open, args=(DASHBOARD_URL,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("Dashboard server stopped.")


if __name__ == "__main__":
    main()
