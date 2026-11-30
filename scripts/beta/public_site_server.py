#!/usr/bin/env python3
"""Serve only a verified public jems front-door bundle. No application/API authority.

The existing private preview server remains unchanged. Deployment must use its own
role-free identity, reviewed load-balancer ingress and exact manifest/image.
"""
from __future__ import annotations

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import threading
from urllib.parse import urlsplit

PAGES = {"/": "index.html", "/about": "about.html", "/privacy": "privacy.html", "/terms": "terms.html", "/contact": "contact.html"}
ASSETS = {
    "entry.css", "robots.txt", "sitemap.xml", "welcome-assets/jems-logo.svg",
    "welcome-assets/fonts/jems/Nunito-Variable.woff", "welcome-assets/fonts/jems/Inter-Variable.woff",
    "welcome-assets/art/mind-your-jems/scene-sky.webp", "welcome-assets/art/mind-your-jems/rock-expressions.webp",
    "welcome-assets/art/mind-your-jems/miner-poses.webp", "welcome-assets/art/mind-your-jems/cart-empty.webp",
    "welcome-assets/jems-art/spot_first_idea.webp",
}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
    "Permissions-Policy": "microphone=(), camera=(), geolocation=(), payment=()",
    "Strict-Transport-Security": "max-age=31536000",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store, max-age=0",
}


class PublicHTTPServer(ThreadingHTTPServer):
    """Bound socket time and concurrency even before a complete HTTP request."""
    request_queue_size = 32

    def __init__(self, *args: object, **kwargs: object) -> None:
        self.slots = threading.BoundedSemaphore(64)
        super().__init__(*args, **kwargs)

    def process_request(self, request: object, client_address: object) -> None:
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request: object, client_address: object) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request: object, client_address: object) -> None:
        # A disconnected browser must not turn request context into a traceback.
        return


def load_bundle(directory: Path, *, allow_dirty: bool = False) -> tuple[dict, dict[str, bytes]]:
    root = directory.resolve(strict=True)
    if directory.is_symlink() or not root.is_dir():
        raise ValueError("PUBLIC_ROOT_INVALID")
    manifest_path = root / "public-site.json"
    if manifest_path.is_symlink() or manifest_path.stat().st_size > 32768:
        raise ValueError("PUBLIC_MANIFEST_INVALID")
    manifest = json.loads(manifest_path.read_bytes())
    if (set(manifest) != {"version", "kind", "source", "dirty", "publicOrigin", "hubOrigin", "wwwOrigin", "sourceInputsDigest", "files"}
            or manifest["version"] != 1 or manifest["kind"] != "jems-public-front-door"
            or not isinstance(manifest["dirty"], bool) or (manifest["dirty"] and not allow_dirty)
            or not re.fullmatch(r"[a-f0-9]{40}", manifest["source"])
            or not re.fullmatch(r"[a-f0-9]{64}", manifest["sourceInputsDigest"])
            or not re.fullmatch(r"https://(?!www\.)[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)+", manifest["publicOrigin"])):
        raise ValueError("PUBLIC_MANIFEST_INVALID")
    host = urlsplit(manifest["publicOrigin"]).hostname
    if manifest["hubOrigin"] != "https://app." + host or manifest["wwwOrigin"] != "https://www." + host:
        raise ValueError("PUBLIC_HOSTS_INVALID")
    expected = set(PAGES.values()) | ASSETS
    records = manifest["files"]
    if not isinstance(records, list) or len(records) != len(expected):
        raise ValueError("PUBLIC_FILE_LIST_INVALID")
    payloads: dict[str, bytes] = {}
    for record in records:
        if (not isinstance(record, dict) or set(record) != {"path", "sha256", "bytes"}
                or record["path"] not in expected or record["path"] in payloads
                or type(record["bytes"]) is not int or not 0 < record["bytes"] <= 4 * 1024 * 1024
                or not re.fullmatch(r"[a-f0-9]{64}", record["sha256"])):
            raise ValueError("PUBLIC_FILE_RECORD_INVALID")
        path = root / record["path"]
        if any(parent.is_symlink() for parent in [path, *path.parents] if parent.is_relative_to(root)) or not path.is_file():
            raise ValueError("PUBLIC_FILE_INVALID")
        if path.stat().st_size != record["bytes"]:
            raise ValueError("PUBLIC_FILE_SIZE_INVALID")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("PUBLIC_FILE_INTEGRITY_INVALID")
        if path.suffix == ".html" and re.search(rb"<(?:script|form|iframe|object|embed)\b|\son\w+\s*=", data, re.I):
            raise ValueError("PUBLIC_DOCUMENT_NOT_STATIC")
        payloads[record["path"]] = data
    if sum(map(len, payloads.values())) > 16 * 1024 * 1024:
        raise ValueError("PUBLIC_BUNDLE_TOO_LARGE")
    actual = {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file() or path.is_symlink()}
    if actual != expected | {"public-site.json"}:
        raise ValueError("PUBLIC_UNEXPECTED_FILES")
    return manifest, payloads


def handler(manifest: dict, payloads: dict[str, bytes], *, local_review: bool = False) -> type[BaseHTTPRequestHandler]:
    canonical = urlsplit(manifest["publicOrigin"]).hostname
    www = urlsplit(manifest["wwwOrigin"]).hostname

    class PublicHandler(BaseHTTPRequestHandler):
        server_version = "jems"
        sys_version = ""

        def setup(self) -> None:
            self.request.settimeout(5)
            super().setup()

        def log_message(self, format: str, *args: object) -> None:
            # No URLs, query strings, headers, identifiers or request bodies.
            return

        def reply(self, status: int, data: bytes = b"", content_type: str = "text/plain; charset=utf-8", location: str | None = None) -> None:
            self.send_response(status)
            for name, value in HEADERS.items():
                self.send_header(name, value)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if location:
                self.send_header("Location", location)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_POST(self) -> None:
            self.reply(405)

        do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = do_POST

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            # Reject duplicate host headers and alternate ingress names.
            hosts = self.headers.get_all("Host")
            loopback = local_review and hosts is not None and len(hosts) == 1 and re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", hosts[0])
            if hosts not in ([canonical], [www]) and not loopback:
                return self.reply(404)
            if len(self.path) > 2048:
                return self.reply(404)
            try:
                target = urlsplit(self.path)
            except ValueError:
                return self.reply(400)
            if target.scheme or target.netloc or "%" in target.path or "\\" in target.path:
                return self.reply(404)
            name = PAGES.get(target.path) or target.path.lstrip("/")
            if name not in payloads or (target.path not in PAGES and name not in ASSETS):
                return self.reply(404)
            if self.headers["Host"] == www or target.query:
                return self.reply(308, location=manifest["publicOrigin"] + target.path)
            mime = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".xml": "application/xml"}.get(Path(name).suffix)
            self.reply(200, payloads[name], mime or mimetypes.guess_type(name)[0] or "application/octet-stream")

    return PublicHandler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("/site"))
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    parser.add_argument("--local-review", action="store_true", help="Allow dirty source only on an explicitly loopback-bound review server")
    args = parser.parse_args()
    if args.local_review and args.host not in {"127.0.0.1", "::1"}:
        raise SystemExit("LOCAL_REVIEW_REQUIRES_LOOPBACK")
    manifest, payloads = load_bundle(args.directory, allow_dirty=args.local_review)
    PublicHTTPServer((args.host, args.port), handler(manifest, payloads, local_review=args.local_review)).serve_forever()


if __name__ == "__main__":
    main()
