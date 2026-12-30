"""Acceptance checks exercise rendered controls on both viewport sizes."""

import json

import pytest
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

pytestmark = pytest.mark.browser


def test_shortlist_lab(open_demo):
    with open_demo("shortlist-lab", "tr[data-row]") as view:
        view.has("h1", "Job pipeline")
        view.see("#query").send_keys("Morrow")
        view.count("tr[data-row]", 1)
        view.has("tr[data-row]", "QA Automation Engineer")
        view.click("tr[data-row] [data-select]")
        evidence = "#modal [data-evidence]" if view.screen == "mobile" else "#brief [data-evidence]"
        view.click(evidence)
        view.has("#modal-title", "Match evidence")
        view.has("#modal", "QA Automation Engineer")
        view.check_dialog()
        view.click('#modal [aria-label="Close dialog"]')
        view.count("#modal[open]", 0)
        view.click('nav [data-view="board"]')
        view.has("h1", "Application board")
        view.see("article[data-ticket]")
        view.click('nav [data-view="agenda"]')
        view.has("h1", "Agenda")


def test_checkout_sentinel(open_demo):
    with open_demo("checkout-sentinel", "#details h3") as view:
        view.click('button[data-mode="clean"]')
        view.has("#gate", "Baseline passed")
        view.count("#list [data-case]", 20)
        view.click('button[data-mode="rounding"]')
        view.click('[data-filter="issues"]')
        view.count("#list [data-case]", 3)
        view.click('[data-case="UI-01"]')
        view.has("#details", "UI-01")
        view.has("#details .diff .good", "$14.62")
        view.has("#details .diff .bad", "$14.63")
        view.click("#expand")
        view.see("#zoom[open] #large")
        view.check_dialog()
        view.click("#close")
        view.count("#zoom[open]", 0)


def test_parcel_proof(open_demo):
    with open_demo("parcel-proof", "#metrics [data-key]") as view:
        delivered = '[data-key="delivered"] strong'
        view.has(delivered, "221")
        view.click("#stepNote")
        view.has("#detailTitle", "PP-43003")
        view.check_dialog()
        view.click("#closeDetail")
        view.click('[data-run="1"]')
        view.has(delivered, "223")
        view.click('[data-run="2"]')
        view.has(delivered, "221")
        snapshot = view.see("#metrics").text
        view.click('[data-run="3"]')
        view.has("#stepNote", "Exact replay")
        assert view.see("#metrics").text == snapshot
        view.click("#stepNote")
        view.has("#detailTitle", "Import ledger")
        view.has("#detailBody", "Rows added")
        view.check_dialog()
        view.click("#closeDetail")


def test_signal_triage(open_demo):
    with open_demo("signal-triage", 'h1 [data-action="cases"]') as view:
        view.has("h1", "Checkout interruptions")
        view.click('h1 [data-action="cases"]')
        view.click('[data-id="leases"]')
        view.has("h1", "New devices offline")
        view.has("#content", "DHCP")
        view.click('nav [data-tab="Evidence"]')
        view.check_width()
        sample = view.see('button.client-link[data-action="sample"]')
        client = sample.text
        assert client
        sample.click()
        view.has("#panel[open] #panel-title", client)
        view.check_dialog()
        view.click("#close")
        view.count("#panel[open]", 0)


def _check_threshold_swap(view):
    """The tuned threshold belongs to the build even when it becomes the baseline."""
    candidate = "#bars .barline:first-child .fraction"
    baseline = "#bars .barline:last-child .fraction"
    view.click("#tune")
    view.see("#coverage").send_keys(Keys.END)
    view.has("#cov", "100%")
    view.check_dialog()
    view.click("#settings button.primary")
    original_note = "Candidate coverage threshold runs at 100%."
    view.has("#context", original_note)
    view.has(candidate, "25 / 40")
    view.has(baseline, "23 / 40")
    view.click('[data-do="swap"]')
    view.has(candidate, "23 / 40")
    view.has(baseline, "25 / 40")
    view.has("#context", "Baseline coverage threshold runs at 100%.")
    view.click('nav [data-tab="play"]')
    view.has("#answers article:first-child .kicker", "100%")
    view.has("#answers article:last-child .kicker", " 0%")
    view.click('nav [data-tab="compare"]')
    view.click('[data-do="swap"]')
    view.has(candidate, "25 / 40")
    view.has(baseline, "23 / 40")
    view.has("#context", original_note)


def _check_import(view, tmp_path):
    """All abstentions should pass the 10 unknowns and fail the 30 known questions."""
    rows = [
        {"id": f"Q{i:02}", "mode": "abstain", "text": "", "citations": []} for i in range(1, 41)
    ]
    batch = tmp_path / "abstain.json"
    batch.write_text(json.dumps({"suite": "lamp-house.v1", "outputs": rows}), encoding="utf-8")
    view.click('[data-do="import"]')
    view.check_dialog()
    view.see("#predictions").send_keys(str(batch))
    view.click('[data-do="read"]')
    view.has("#rate strong", "25%")
    view.has("#gate", "Hold")
    view.has("#bars .barline:first-child .fraction", "10 / 40")
    assert not view.see('[data-do="swap"]').is_enabled()


def test_citebench(open_demo, tmp_path):
    with open_demo("citebench", "#rate") as view:
        view.has("#rate", "95%")
        view.has("#gate", "Ready")
        Select(view.see("#candidate")).select_by_value("partial")
        view.has("#rate", "87.5%")
        view.has("#gate", "Hold")
        view.click('[data-filter="Regressed"]')
        view.click('[data-case="Q05"]')
        view.has("#detail", "Q05")
        view.has("#detail", "Wrong source")
        view.check_width()
        Select(view.see("#candidate")).select_by_value("indexed")
        view.has("#rate", "95%")
        view.has("#gate", "Ready")
        view.click('nav [data-tab="play"]')
        field = view.see("#question")
        field.clear()
        field.send_keys("When is the card hold released after inspection?")
        view.click("#query-form button.primary")
        view.has("#answers", "3 business days")
        view.click('nav [data-tab="library"]')
        view.see("#article-search").send_keys("deposit")
        view.has("#articles", "$120")
        view.click('nav [data-tab="compare"]')
        _check_threshold_swap(view)
        _check_import(view, tmp_path)
