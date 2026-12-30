"""A loopback-only HTTP fixture. The only resources served are listed below."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic
from typing import Any

from store.domain import Basket, Fault, Problem, Shop

STATIC = Path(__file__).with_name("web")
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/shop.js": ("shop.js", "text/javascript; charset=utf-8"),
    "/objects.svg": ("objects.svg", "image/svg+xml"),
}
MAX_BODY = 8192


def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise Problem("INVALID_JSON", 400)
    return dict(pairs)


class Server(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, port: int = 0, fault: Fault = Fault.CLEAN):
        super().__init__(("127.0.0.1", port), Handler)
        self.shop = Shop(fault)
        self.url = f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 5

    def log_message(self, *_args) -> None:
        pass  # No query strings, request bodies or client data in development logs.

    def _send(self, status: int, data: bytes, mime: str) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, body: dict) -> None:
        self._send(status, json.dumps(body).encode(), "application/json; charset=utf-8")

    def _trusted(self) -> bool:
        origin = self.headers.get("Origin")
        if self.headers.get("Host") != self.server.url.removeprefix("http://") or (
            origin and origin != self.server.url
        ):
            self._json(403, {"error": "INVALID_ORIGIN"})
            return False
        return True

    def do_GET(self) -> None:
        if not self._trusted():
            return
        if self.path == "/api/catalog":
            self._json(
                200,
                {"products": self.server.shop.catalog(), "mode": self.server.shop.fault.value},
            )
        elif self.path in ASSETS:
            file, mime = ASSETS[self.path]
            self._send(200, (STATIC / file).read_bytes(), mime)
        else:
            self._json(404, {"error": "NOT_FOUND"})

    def _cart(self) -> Basket:
        if self.headers.get_content_type() != "application/json":
            raise Problem("JSON_ONLY", 415)
        if (
            self.headers.get("Transfer-Encoding")
            or len(self.headers.get_all("Content-Length", [])) != 1
        ):
            raise Problem("INVALID_LENGTH", 400)
        length = self.headers.get("Content-Length", "")
        if not length.isascii() or not length.isdigit() or len(length) > 8:
            raise Problem("INVALID_LENGTH", 400)
        size = int(length)
        if size > MAX_BODY:
            raise Problem("BODY_TOO_LARGE", 413)
        try:
            raw = self.rfile.read(size)
            self._body_read = True
            if len(raw) != size:
                raise Problem("INVALID_LENGTH", 400)
            return Basket.parse(json.loads(raw.decode(), object_pairs_hook=reject_duplicates))
        except (ValueError, RecursionError) as exc:
            raise Problem("INVALID_JSON", 400) from exc

    def _drain_rejected_body(self) -> None:
        # The final response is already on the wire. Closing a socket with
        # incoming data can reset it before the client receives that response.
        # Discard a bounded amount of late data without ever parsing it.
        self.close_connection = True
        remaining = 2 * MAX_BODY
        deadline = monotonic() + 1
        with suppress(OSError):
            while remaining and (budget := deadline - monotonic()) > 0:
                self.connection.settimeout(budget)
                chunk = self.rfile.read1(min(remaining, MAX_BODY))
                if not chunk:
                    break
                remaining -= len(chunk)

    def do_POST(self) -> None:
        self._body_read = False
        try:
            if not self._trusted():
                return
            if self.path == "/api/quote":
                self._json(200, asdict(self.server.shop.quote(self._cart())))
            elif self.path == "/api/orders":
                receipt, replay = self.server.shop.checkout(
                    self._cart(), self.headers.get("Idempotency-Key")
                )
                self._json(200 if replay else 201, {**asdict(receipt), "replayed": replay})
            else:
                self._json(404, {"error": "NOT_FOUND"})
        except Problem as exc:
            self._json(exc.status, {"error": exc.code})
        finally:
            if not self._body_read:
                self._drain_rejected_body()


@contextmanager
def running(fault: Fault = Fault.CLEAN) -> Iterator[str]:
    """Every scenario receives its own server, memory and OS-assigned port."""
    with Server(fault=fault) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.025}, daemon=True)
        worker.start()
        try:
            yield server.url
        finally:
            server.shutdown()
            worker.join()


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the fictional Fold Supply checkout.")
    parser.add_argument("--port", type=int, default=8312)
    parser.add_argument("--fault", choices=list(Fault), default=Fault.CLEAN, type=Fault)
    args = parser.parse_args()
    with Server(port=args.port, fault=args.fault) as server:
        print(f"Fold Supply | {args.fault} | {server.url} | Ctrl+C to stop", flush=True)
        with suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
