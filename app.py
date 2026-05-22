from __future__ import annotations

import argparse
import json
import mimetypes
import re
import socket
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from eagles_news.collector import DATA_DIR, NEWS_JSON, collect


ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/api/news":
            self.send_json(load_news())
            return
        if parsed.path == "/api/collect":
            records, errors, daily_path = collect()
            self.send_json(
                {
                    "count": len(records),
                    "errors": errors,
                    "daily_path": str(daily_path),
                    "items": records,
                }
            )
            return
        if parsed.path.startswith("/static/"):
            target = STATIC_DIR / parsed.path.removeprefix("/static/")
            if target.is_file() and target.resolve().is_relative_to(STATIC_DIR.resolve()):
                content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                self.send_file(target, content_type)
                return
        self.send_error(404, "Not found")

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_headers_for_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        self.send_error(404, "Not found")

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def send_json(self, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, content_type: str) -> None:
        body = path.read_bytes()
        self.send_headers_for_file(path, content_type)
        self.wfile.write(body)

    def send_headers_for_file(self, path: Path, content_type: str) -> None:
        body_size = path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(body_size))
        self.end_headers()


def load_news() -> list[dict[str, object]]:
    if not NEWS_JSON.exists():
        return []
    with NEWS_JSON.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def lan_urls(port: int) -> list[str]:
    ips = set()
    try:
        hostnames = {socket.gethostname(), socket.getfqdn()}
        for hostname in hostnames:
            for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = info[4][0]
                if ip.startswith(("10.", "172.", "192.168.")):
                    ips.add(ip)
    except socket.gaierror:
        pass

    try:
        output = subprocess.check_output(["ifconfig"], text=True, stderr=subprocess.DEVNULL)
        for ip in re.findall(r"\binet (10\.\d+\.\d+\.\d+|172\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+)\b", output):
            ips.add(ip)
    except (OSError, subprocess.SubprocessError):
        pass
    return [f"http://{ip}:{port}" for ip in sorted(ips)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Eagles news web app.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind address. Use 0.0.0.0 for phone access on the same Wi-Fi.")
    parser.add_argument("--port", default=DEFAULT_PORT, type=int, help="Port to listen on.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    DATA_DIR.mkdir(exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Eagles news app: http://127.0.0.1:{args.port}", flush=True)
    if args.host == "0.0.0.0":
        for url in lan_urls(args.port):
            print(f"Phone on same Wi-Fi: {url}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
