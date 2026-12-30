"""A narrow black-box client. It accepts only the fixture's loopback address."""

import json
import re
from dataclasses import dataclass
from http.client import HTTPConnection
from select import select


def fixture_port(url: str) -> int:
    match = re.fullmatch(r"http://127\.0\.0\.1:(\d{1,5})", url)
    if not match or not 0 < int(match[1]) <= 65535:
        raise ValueError("Expected the local shop fixture.")
    return int(match[1])


@dataclass(frozen=True)
class Result:
    status: int
    data: dict


class API:
    def __init__(self, url: str):
        self.port = fixture_port(url)

    def ask(
        self,
        path: str,
        body: object = None,
        *,
        key: str | None = None,
        raw: bytes | None = None,
        media_type: str = "application/json",
        origin: str | None = None,
        wait_for_rejection: bool = False,
    ) -> Result:
        headers = {"Content-Type": media_type}
        if key:
            headers["Idempotency-Key"] = key
        if origin:
            headers["Origin"] = origin
        if body is not None:
            raw = json.dumps(body).encode()
        conn = HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            if wait_for_rejection:
                # Model a body still in transit when the server rejects the headers.
                # Wait for actual socket readiness instead of guessing a delay.
                assert raw is not None
                headers["Content-Length"] = str(len(raw))
                conn.request("POST", path, headers=headers)
                if not select([conn.sock], [], [], 4)[0]:
                    raise AssertionError("Expected rejection before the request body arrived")
                conn.send(raw)
            else:
                conn.request("GET" if raw is None else "POST", path, body=raw, headers=headers)
            response = conn.getresponse()
            return Result(response.status, json.loads(response.read()))
        finally:
            conn.close()

    def stock(self) -> dict[str, int]:
        return {p["sku"]: p["stock"] for p in self.ask("/api/catalog").data["products"]}

    def buy(self, items: dict, key: str, promo: str = "") -> Result:
        return self.ask("/api/orders", {"items": items, "promo": promo}, key=key)
