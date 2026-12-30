"""Black-box scenarios. All concurrent clients make separate HTTP connections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

pytestmark = pytest.mark.contract


@pytest.mark.case("API-01", "Return an exact quote without reserving inventory", "HTTP")
def test_quote_contract(api, expect):
    before = api.stock()
    result = api.ask("/api/quote", {"items": {"tray": 1, "pad": 2}})
    expect("HTTP status", result.status, 200)
    expect(
        "Monetary fields in cents",
        result.data,
        {"subtotal": 5350, "discount": 0, "shipping": 0, "total": 5350},
    )
    expect("Stock after quote", api.stock(), before)


@pytest.mark.case("API-02", "Reject invalid quantities and untrusted totals", "HTTP")
def test_validation(api, expect):
    invalid = [
        ({"items": {}}, "EMPTY_CART"),
        ({"items": {"pen": 1}}, "UNKNOWN_ITEM"),
        ({"items": {"pad": 1}, "total": 1}, "INVALID_PAYLOAD"),
        ({"items": {"pad": 1}, "promo": "TEN"}, "INVALID_PROMO"),
        ({"items": {"pad": 1}, "promo": 42}, "INVALID_PROMO"),
        *(({"items": {"pad": q}}, "INVALID_QUANTITY") for q in (True, "1", 0, -1, 1.1, 100)),
    ]
    for i, (body, error) in enumerate(invalid, 1):
        result = api.ask("/api/orders", body, key="validation-01")
        expect(f"Invalid cart {i:02d}", [result.status, result.data.get("error")], [422, error])
    expect("Remaining journals", api.stock()["pad"], 5)


@pytest.mark.case("API-03", "Reject malformed JSON and unexpected request formats", "HTTP")
def test_envelope(api, expect):
    cases = [
        ({"raw": b"{"}, 400, "INVALID_JSON"),
        ({"raw": b'{"items":{"pad":1,"pad":2}}'}, 400, "INVALID_JSON"),
        ({"raw": b"{} ", "media_type": "text/plain"}, 415, "JSON_ONLY"),
        ({"raw": b"x" * 8193}, 413, "BODY_TOO_LARGE"),
        ({"raw": b"{}", "origin": "http://127.0.0.1:0"}, 403, "INVALID_ORIGIN"),
    ]
    for request, code, error in cases:
        result = api.ask("/api/quote", wait_for_rejection=code in (403, 413, 415), **request)
        expect(error, [result.status, result.data.get("error")], [code, error])


@pytest.mark.case("API-04", "Replay an order without a second stock write", "HTTP")
def test_replay(api, expect):
    first = api.buy({"pad": 1, "tray": 1}, "checkout-01", "desk15")
    again = api.buy({"tray": 1, "pad": 1}, "checkout-01", " DESK15 ")
    expect("Initial request", first.status, 201)
    expect("Repeated request", again.status, 200)
    expect("Order identity", again.data["order"], first.data["order"])
    expect("Replay flag", again.data["replayed"], True)
    expect("Exactly one inventory adjustment", api.stock(), {"pad": 4, "tray": 2, "lamp": 1})


@pytest.mark.case("API-05", "Keep a request key bound to its original cart", "HTTP")
def test_payload_conflict(api, expect):
    api.buy({"tray": 1}, "stable-key")
    conflict = api.buy({"pad": 1}, "stable-key")
    expect(
        "Key used for a different payload",
        [conflict.status, conflict.data.get("error")],
        [409, "KEY_REUSED"],
    )
    expect("Second item untouched", api.stock()["pad"], 5)


@pytest.mark.case("API-06", "Reject a stale order atomically across all lines", "HTTP")
def test_multiline_commit(api, expect):
    basket = {"pad": 1, "lamp": 1}
    expect("Available at quote time", api.ask("/api/quote", {"items": basket}).status, 200)
    api.buy({"lamp": 1}, "other-buyer")
    stale = api.buy(basket, "first-buyer")
    expect("Stale commit", [stale.status, stale.data.get("error")], [409, "INSUFFICIENT_STOCK"])
    expect("Untouched cart line", api.stock()["pad"], 5)
    expect("No oversell", api.stock()["lamp"], 0)


def race(action, size=6):
    gateway = Barrier(size, timeout=8)

    def participant(index):
        gateway.wait()
        return action(index)

    with ThreadPoolExecutor(max_workers=size) as pool:
        return list(pool.map(participant, range(size)))


@pytest.mark.case("API-07", "Race six buyers for the final lamp", "HTTP")
def test_last_item_race(api, expect):
    attempts = race(lambda i: api.buy({"lamp": 1}, f"shopper-{i}"))
    expect("HTTP outcomes, sorted", sorted(r.status for r in attempts), [201] + [409] * 5)
    expect("Final inventory", api.stock()["lamp"], 0)


@pytest.mark.case("API-08", "Collapse simultaneous retries into one receipt", "HTTP")
def test_retry_race(api, expect):
    attempts = race(lambda _: api.buy({"pad": 1}, "same-order"))
    expect("HTTP outcomes, sorted", sorted(r.status for r in attempts), [200] * 5 + [201])
    expect("Distinct order IDs", len({r.data["order"] for r in attempts}), 1)
    expect("Final inventory", api.stock()["pad"], 4)


@pytest.mark.case("API-09", "Require a well-formed order key", "HTTP")
def test_key_shape(api, expect):
    for label, key in [
        ("Missing", None),
        ("Short", "k"),
        ("Invalid character", "space in key"),
        ("Long", "a" * 81),
    ]:
        response = api.ask("/api/orders", {"items": {"tray": 1}}, key=key)
        expect(label, [response.status, response.data.get("error")], [400, "INVALID_KEY"])
    expect("Inventory after rejected orders", api.stock()["tray"], 3)


@pytest.mark.case("API-10", "Receipt replays survive a sell-out", "HTTP")
def test_retry_after_sell_out(api, expect):
    first = api.buy({"lamp": 1}, "lamp-order")
    repeat = api.buy({"lamp": 1}, "lamp-order")
    expect("Available inventory", api.stock()["lamp"], 0)
    expect("Replay accepted", repeat.status, 200)
    expect("Receipt ID", repeat.data["order"], first.data["order"])
