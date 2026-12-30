"""Assemble portable, offline test evidence. No services or external assets."""

from __future__ import annotations

import json
import re
from base64 import b64encode
from html import escape
from pathlib import Path

from sentinel.gate import EXPECTED, problems

ASSETS = Path(__file__).with_name("viewer")


def read_run(folder: Path, mode: str) -> dict:
    directory = folder / mode
    payload = json.loads((directory / "run.json").read_text(encoding="utf-8"))
    if payload["mode"] != mode or payload["schema"] != 1:
        raise ValueError("Evidence does not match the requested run")
    for row in payload["cases"]:
        if filename := row.pop("screenshot", None):
            if not re.fullmatch(r"UI-\d{2}\.png", filename) or filename != f"{row['id']}.png":
                raise ValueError("Expected a browser capture for this case only.")
            raw = (directory / filename).read_bytes()
            if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Expected a PNG screenshot.")
            row["screenshot"] = "data:image/png;base64," + b64encode(raw).decode("ascii")
    payload["problems"] = problems(payload)
    payload["expected_failures"] = sorted(EXPECTED[mode])
    return payload


def render(runs: list[dict]) -> str:
    markup = (ASSETS / "index.html").read_text(encoding="utf-8")
    styles = (ASSETS / "style.css").read_text(encoding="utf-8")
    script = (ASSETS / "report.js").read_text(encoding="utf-8")
    raw = json.dumps(runs, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    fallback = "".join(
        "<tr>"
        + "".join(
            f"<td>{escape(str(value))}</td>"
            for value in (run["mode"], row["id"], row["title"], row["status"], row["duration_ms"])
        )
        + "</tr>"
        for run in runs
        for row in run["cases"]
    )
    return (
        markup.replace("/* CSS */", styles)
        .replace("/* JS */", script)
        .replace("<!-- RESULTS -->", fallback)
        .replace("/* DATA */", raw)
    )


def assemble(folder: Path, modes: list[str]) -> tuple[Path, list[str]]:
    runs = [read_run(folder, mode) for mode in modes]
    errors = [f"{run['mode']}: {msg}" for run in runs for msg in run["problems"]]
    output = folder / "report.html"
    output.write_text(render(runs), encoding="utf-8")
    return output, errors
