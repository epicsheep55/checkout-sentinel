"""Run the real recorded fixture through the current viewer in disposable Chrome."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select, WebDriverWait

from sentinel.gate import problems
from sentinel.report import render

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.report, pytest.mark.browser]


@pytest.fixture(scope="module")
def viewer():
    # Read only recorded data. Render with current templates and serve exactly one page.
    sample = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    blob = sample.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    runs = json.loads(blob)
    assert [r["mode"] for r in runs] == ["clean", "rounding", "retry", "stock"]
    assert all(not problems(r) for r in runs)
    current = render(runs)
    assert current == sample, "The sample no longer matches the current report templates."
    body = current.encode("utf-8")

    class Report(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Report) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def capture(browser, name):
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    (output / name).write_bytes(browser.get_screenshot_as_png())


def test_inspect_actual_report(desktop, viewer):
    desktop.get(viewer)

    def find(selector):
        return desktop.find_element(By.CSS_SELECTOR, selector)

    assert find(".run[aria-pressed=true]").get_attribute("data-mode") == "rounding"
    assert find(".value.good").text == "$14.62" and find(".value.bad").text == "$14.63"
    WebDriverWait(desktop, 4).until(
        lambda d: d.execute_script("return document.querySelector('#expand img').naturalWidth > 0")
    )
    capture(desktop, "report.png")
    find("#expand").click()
    assert find("#zoom").is_displayed()
    find("#close").send_keys(Keys.ESCAPE)
    WebDriverWait(desktop, 3).until(lambda _d: not find("#zoom").is_displayed())
    for mode, n in [("rounding", 3), ("stock", 3), ("retry", 5), ("clean", 0)]:
        find(f'[data-mode="{mode}"]').click()
        find('[data-filter="issues"]').click()
        assert find("#count").text == str(n)
    find("[data-clear]").click()
    assert find("#count").text == "20"
    Select(find("#layer")).select_by_visible_text("HTTP")
    assert find("#count").text == "10"
    find("#query").send_keys("api-07")
    assert find("#count").text == "1"
    assert "test_last_item_race" in find("#command").text
    assert "lamp" in find("#details h3").text.lower()
    find('[data-peer="stock"]').click()
    assert find('.test[aria-pressed="true"]').get_attribute("data-case") == "API-07"
    assert "--fault stock" in find("#command").text
    assert find(".value.bad").text == "[201,201,201,201,201,201]"
    find('[data-peer="clean"]').click()
    assert find(".detail-head .good").text == "PASSED"


def test_mobile_report(mobile, viewer):
    mobile.get(viewer)
    bounds = "return [innerWidth, document.documentElement.scrollWidth]"
    assert mobile.execute_script(bounds) == [390, 390]
    capture(mobile, "report-mobile.png")
    mobile.find_element(By.CSS_SELECTOR, '[data-mode="retry"]').click()
    mobile.find_element(By.CSS_SELECTOR, '[data-case="API-08"]').click()
    assert mobile.execute_script(bounds) == [390, 390]
    assert "test_retry_race" in mobile.find_element(By.ID, "command").text
    back = mobile.find_element(By.ID, "back")
    assert back.rect["height"] >= 44
    # Touch input needs the center of the actual control in the viewport.
    mobile.execute_script("arguments[0].scrollIntoView({block:'center'})", back)
    wait = WebDriverWait(mobile, 4)
    wait.until(
        lambda d: d.execute_script(
            """
            const b = arguments[0], r = b.getBoundingClientRect();
            return b.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
            """,
            back,
        )
    )
    back.click()
    wait.until(
        lambda d: d.execute_script(
            """
            const row = document.querySelector('#list [aria-pressed="true"]');
            if (!row || row !== document.activeElement || row.dataset.case !== "API-08") return false;
            const r = row.getBoundingClientRect();
            return row.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
            """
        ),
        "Expected focus and a visible touch target on the selected API-08 row",
    )
    assert mobile.switch_to.active_element.get_attribute("data-case") == "API-08"
