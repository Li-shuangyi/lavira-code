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

HOST = "127.0.0.1"
PORT = 4173
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_URL = f"http://{HOST}:{PORT}/visualization-demo/"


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
