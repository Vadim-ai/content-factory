#!/usr/bin/env python3
"""Локальный веб-интерфейс конвейера E.Car v2 для офисной рабочей станции.

Запуск (доступен сотрудникам в локальной сети офиса):
  python3 conveyor_v2/ui/server.py --host 0.0.0.0 --port 8787
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from conveyor_v2.metrics import compute_metrics
from conveyor_v2.pipeline import check_importer_cache, orchestrator_check

INDEX_HTML = Path(__file__).resolve().parent / "index.html"


class Handler(BaseHTTPRequestHandler):
    kam_hours = 24.0

    def _send_json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, html: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(html)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_html(INDEX_HTML.read_bytes())
        elif parsed.path == "/api/metrics":
            qs = parse_qs(parsed.query)
            hrs = float(qs.get("kam_hours", [self.kam_hours])[0])
            self._send_json(compute_metrics(kam_hours=hrs))
        elif parsed.path == "/api/orchestrator":
            qs = parse_qs(parsed.query)
            hrs = float(qs.get("kam_hours", [self.kam_hours])[0])
            self._send_json(orchestrator_check(kam_inactive_hours=hrs))
        elif parsed.path == "/api/cache":
            qs = parse_qs(parsed.query)
            brand = (qs.get("brand") or [""])[0]
            model = (qs.get("model") or [None])[0]
            if not brand:
                self._send_json({"error": "Укажите параметр ?brand=..."}, status=400)
            else:
                self._send_json(check_importer_cache(brand, model))
        elif parsed.path == "/api/health":
            self._send_json({"ok": True, "service": "ecar-conveyor-v2-ui", "lan_ip": get_lan_ip(), "port": self.server.server_port})
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/check-now":
            self._send_json({"ok": True, "metrics": compute_metrics(kam_hours=self.kam_hours)})
        elif parsed.path == "/api/shutdown":
            self._send_json({"ok": True, "status": "shutting_down"})
            import threading
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self._send_json({"error": "Not found"}, status=404)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[UI] {self.address_string()} - {fmt % args}\n")


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="E.Car Conveyor v2 Local Office UI")
    parser.add_argument("--host", default="0.0.0.0", help="Хост (0.0.0.0 для доступа в офисной сети)")
    parser.add_argument("--port", type=int, default=8787, help="Порт (по умолчанию 8787)")
    parser.add_argument("--kam-hours", type=float, default=24.0, help="Порог напоминания KAM (часы)")
    args = parser.parse_args()

    Handler.kam_hours = args.kam_hours
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    lan_ip = get_lan_ip()
    print(f"E.Car Conveyor v2 UI запущен:")
    print(f"  Локально:   http://127.0.0.1:{args.port}")
    print(f"  В офисе:    http://{lan_ip}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлен.")
        server.server_close()


if __name__ == "__main__":
    main()
