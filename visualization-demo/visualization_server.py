#!/usr/bin/env python3
"""Serve the LaViRA dashboard locally and expose a safe shutdown endpoint."""

from __future__ import annotations

import json
import socket
import threading
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HOST = "127.0.0.1"
PORT = 4173
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUNS_ROOT = PROJECT_ROOT / "artifacts" / "runs"
DASHBOARD_URL = f"http://{HOST}:{PORT}/visualization-demo/"


def _project_url(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    relative = path.resolve().relative_to(project_root.resolve())
    return "/" + relative.as_posix()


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
        },
        "traces": (
            [_project_url(trace_path, project_root)]
            if trace_path.is_file()
            else []
        ),
    }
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
        if request_path == "/api/runs":
            self._send_json({"runs": discover_runs()})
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
