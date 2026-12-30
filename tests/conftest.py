"""Pytest lifecycle, disposable shop and dedicated browser sessions."""

from __future__ import annotations

import json
import os
import platform
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pytest

from store.domain import Fault
from store.server import running
from tests.client import API

RUN = pytest.StashKey[dict]()
CASE = pytest.StashKey[dict]()


def pytest_addoption(parser):
    group = parser.getgroup("checkout")
    group.addoption("--fault", default="clean", choices=[f.value for f in Fault])
    group.addoption("--record", action="store_true", help="Write local JSON + failure screenshots.")


def pytest_sessionstart(session):
    config = session.config
    config.stash[RUN] = {
        "schema": 1,
        "mode": config.getoption("--fault"),
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "platform": platform.system(),
        "pytest": pytest.__version__,
        "selenium": version("selenium"),
        "browser": "",
        "cases": [],
    }
    config._sentinel_started = time.perf_counter()


def pytest_collection_finish(session):
    """Require a record for every selected scenario after all -k/-m deselection."""
    if not session.config.getoption("--record"):
        return
    untracked = [
        item.nodeid
        for item in session.items
        if item.get_closest_marker("report") is None and item.get_closest_marker("case") is None
    ]
    if untracked:
        # Fault runs already expect exit 1. Use a distinct exit before any test
        # runs so an untracked assertion can never hide behind a known mismatch.
        raise pytest.UsageError(
            "--record requires @pytest.mark.case on every selected non-report test.\n"
            + "\n".join(untracked)
        )


def pytest_runtest_setup(item):
    marker = item.get_closest_marker("case")
    if marker:
        code, title, layer = marker.args
        row = {
            "id": code,
            "nodeid": item.nodeid,
            "title": title,
            "layer": layer,
            "status": "passed",
            "checks": [],
            "duration_ms": 0,
        }
        item.stash[CASE] = row
        item.config.stash[RUN]["cases"].append(row)


@pytest.fixture
def expect(request):
    """Make the same value comparison visible to both pytest and the report."""

    def verify(label, actual, expected):
        row = request.node.stash[CASE]
        row["checks"].append(
            {"label": label, "actual": actual, "expected": expected, "ok": actual == expected}
        )
        if actual != expected:
            pytest.fail(f"{label}: expected {expected!r}, observed {actual!r}", pytrace=False)

    return verify


@pytest.fixture
def mode(request) -> Fault:
    return Fault(request.config.getoption("--fault"))


@pytest.fixture
def shop(mode):
    with running(mode) as url:
        yield url


@pytest.fixture
def api(shop):
    return API(shop)


def _browser(request, mobile=False):
    """Headless ChromeDriver supplies a clean, disposable user data directory."""
    from selenium import webdriver

    os.environ.setdefault("SE_AVOID_STATS", "true")
    options = webdriver.ChromeOptions()
    for flag in (
        "--headless=new",
        "--window-size=1440,1024",
        "--disable-background-networking",
        "--no-first-run",
        "--lang=en-US",
    ):
        options.add_argument(flag)
    if mobile:
        options.add_experimental_option(
            "mobileEmulation", {"deviceMetrics": {"width": 390, "height": 844, "pixelRatio": 1.0}}
        )
    driver = webdriver.Chrome(options=options)
    try:
        request.config.stash[RUN]["browser"] = "Chrome " + driver.capabilities["browserVersion"]
        driver.set_page_load_timeout(12)
        driver.set_script_timeout(5)
        yield driver
    finally:
        driver.quit()


@pytest.fixture(scope="session")
def desktop(request):
    yield from _browser(request)


@pytest.fixture(scope="session")
def mobile(request):
    yield from _browser(request, mobile=True)


def evidence_dir(config) -> Path:
    return config.rootpath / "artifacts" / config.getoption("--fault")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if CASE not in item.stash:
        return report
    row = item.stash[CASE]
    row["duration_ms"] += round(report.duration * 1000, 2)
    if report.skipped:
        row["status"] = "skipped"
    elif report.failed:
        mismatch = any(not c["ok"] for c in row["checks"])
        row["status"] = "failed" if call.when == "call" and mismatch else "error"
        if row["status"] == "error":
            row["error"] = f"{call.when} · {call.excinfo.typename if call.excinfo else 'unknown'}"
        driver = item.funcargs.get("desktop") or item.funcargs.get("mobile")
        if driver is not None and item.config.getoption("--record") and call.when == "call":
            directory = evidence_dir(item.config)
            directory.mkdir(parents=True, exist_ok=True)
            # Only the controlled fixture page can appear in a capture.
            try:
                if driver.current_url == item.funcargs.get("shop", "") + "/":
                    filename = row["id"] + ".png"
                    (directory / filename).write_bytes(driver.get_screenshot_as_png())
                    row["screenshot"] = filename
            except Exception as exc:  # Never replace the original failure with a capture error.
                row["capture_error"] = type(exc).__name__
    return report


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if not config.getoption("--record"):
        return
    run = config.stash[RUN]
    run["duration_ms"] = round((time.perf_counter() - config._sentinel_started) * 1000)
    run["exit"] = int(exitstatus)
    for case in run["cases"]:
        case["duration_ms"] = round(case["duration_ms"], 2)
    directory = evidence_dir(config)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "run.json").write_text(
        json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
