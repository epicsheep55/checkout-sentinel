"""Opt-in smoke tests for the static demo exports of adjacent projects."""

from __future__ import annotations

import os
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

CHECKOUT = Path(__file__).resolve().parents[2]
PROJECTS = ("shortlist-lab", "checkout-sentinel", "signal-triage", "citebench", "parcel-proof")
SCREENS = {"desktop": (1440, 940), "mobile": (390, 844)}


def pytest_addoption(parser):
    group = parser.getgroup("offline project previews")
    group.addoption("--captures", type=Path, help="Optional PNG output folder")
    group.addoption("--require-all", action="store_true", help="Fail on missing sibling demos")


def demo_path(project: str):
    if project not in PROJECTS:
        raise ValueError(project)
    root = CHECKOUT if project == "checkout-sentinel" else CHECKOUT.parent / project
    page = root / "docs" / "index.html"
    if page.resolve() != page:
        raise ValueError(f"Expected an ordinary demo file for {project}")
    return page


@contextmanager
def static_demo(project: str):
    """Serve one immutable export on a random loopback port, with no path mapping."""
    content = demo_path(project).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def handle(self):
            # Chrome may cancel speculative loopback connections on navigation.
            with suppress(ConnectionResetError, BrokenPipeError):
                super().handle()

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            if self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if self.path != "/":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(content)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture(scope="session", params=SCREENS)
def browser(request):
    os.environ.setdefault("SE_AVOID_STATS", "true")
    options = webdriver.ChromeOptions()
    for flag in (
        "--headless=new",
        "--disable-background-networking",
        "--no-first-run",
        "--lang=en-US",
        "--window-size=1440,1030",
        "--force-device-scale-factor=1",
    ):
        options.add_argument(flag)
    screen = request.param
    w, h = SCREENS[screen]
    options.add_experimental_option(
        "mobileEmulation",
        {
            "deviceMetrics": {
                "width": w,
                "height": h,
                "pixelRatio": 1,
                "touch": screen == "mobile",
                "mobile": screen == "mobile",
            }
        },
    )
    # ChromeDriver creates and disposes of a fresh profile. No existing browser is attached.
    with webdriver.Chrome(options=options) as driver:
        driver.set_page_load_timeout(15)
        driver.set_script_timeout(6)
        yield driver, screen


class View:
    def __init__(self, driver, screen):
        self.driver = driver
        self.screen = screen
        self.wait = WebDriverWait(driver, 5, poll_frequency=0.10)

    def see(self, selector):
        return self.wait.until(
            ec.visibility_of_element_located((By.CSS_SELECTOR, selector)), selector
        )

    def click(self, selector):
        self.wait.until(ec.element_to_be_clickable((By.CSS_SELECTOR, selector)), selector).click()

    def has(self, selector, text):
        self.wait.until(
            ec.text_to_be_present_in_element((By.CSS_SELECTOR, selector), text),
            f"Expected {text!r} in {selector}",
        )

    def count(self, selector, n):
        self.wait.until(
            lambda d: len(d.find_elements(By.CSS_SELECTOR, selector)) == n,
            f"Expected {n} matches for {selector}",
        )

    def check_width(self):
        width, height, visible, document = self.driver.execute_script(
            "return [innerWidth,innerHeight,document.documentElement.clientWidth,"
            "document.documentElement.scrollWidth]"
        )
        assert (width, height) == SCREENS[self.screen], (
            f"Expected a {SCREENS[self.screen]} viewport, got {(width, height)}"
        )
        assert document <= visible, (
            f"Page overflows the viewport by {document - visible} CSS pixels"
        )

    def check_dialog(self):
        # Top-layer dialogs can be clipped even when the document itself fits.
        self.see("dialog[open]")
        self.wait.until(
            lambda d: d.execute_script("""
              const dialog = document.querySelector('dialog[open]');
              if (!dialog) return false;
              const { left, right } = dialog.getBoundingClientRect();
              return left >= -0.5 && right <= innerWidth + 0.5;
            """),
            "Dialog extends beyond the viewport",
        )
        self.check_render()

    def check_render(self):
        self.driver.execute_async_script("""
          const done = arguments[0];
          document.fonts.ready.then(() =>
            requestAnimationFrame(() => requestAnimationFrame(() => done(true)))
          );
        """)
        images = "[...document.images].filter(i => i.currentSrc && i.getClientRects().length)"
        self.wait.until(
            lambda d: d.execute_script(f"return {images}.every(i => i.complete)"),
            "Visible image still loading",
        )
        broken = self.driver.execute_script(
            f"return {images}.filter(i => !i.naturalWidth).map(i => i.currentSrc.slice(0,100))"
        )
        assert not broken, f"Missing or invalid visible image: {broken}"
        self.check_width()
        errors = [e["message"] for e in self.driver.get_log("browser") if e["level"] == "SEVERE"]
        assert not errors, errors


@pytest.fixture
def open_demo(browser, request):
    driver, screen = browser
    captures = request.config.getoption("--captures")

    @contextmanager
    def enter(name, rendered):
        if not demo_path(name).is_file():
            problem = f"Missing sibling export: {name}/docs/index.html"
            if request.config.getoption("--require-all"):
                pytest.fail(problem)
            pytest.skip(problem)
        with static_demo(name) as url:
            suffix = "" if screen == "desktop" else "-mobile"
            if captures:
                captures.mkdir(parents=True, exist_ok=True)
            driver.get_log("browser")
            driver.get(url)
            try:
                view = View(driver, screen)
                view.see(rendered)
                view.check_render()
                assert driver.current_url == url
                if captures:
                    (captures / f"{name}{suffix}.png").write_bytes(driver.get_screenshot_as_png())
                yield view
                view.check_render()
            except Exception as exc:
                # Preserve the original assertion even if a browser has crashed.
                with suppress(Exception):
                    for event in driver.get_log("browser"):
                        if event["level"] == "SEVERE":
                            exc.add_note(event["message"])
                    if captures and driver.current_url.split("#")[0] == url:
                        (captures / f"{name}{suffix}-failure.png").write_bytes(
                            driver.get_screenshot_as_png()
                        )
                raise

    return enter
