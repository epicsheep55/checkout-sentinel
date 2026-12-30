"""Browser scenarios exercise the UI and occasionally corroborate it with the API."""

import pytest

from tests.pages import Storefront

pytestmark = pytest.mark.browser


@pytest.fixture
def page(shop, desktop):
    return Storefront(desktop, shop)


@pytest.mark.case("UI-01", "Show the correct discount at a half-cent boundary", "Browser")
def test_coupon_rounding(page, expect):
    page.add("pad").apply("desk15")
    expect("Journal subtotal", page.read("subtotal"), "$12.50")
    expect("Shipping below threshold", page.read("shipping"), "$4.00")
    expect("Total after 15% discount", page.read("total"), "$14.62")
    expect("Discount displayed", page.read("discount"), "\N{MINUS SIGN}$1.88")


@pytest.mark.case("UI-02", "Keep the receipt stable after a customer retries", "Browser")
def test_receipt_replay(page, api, expect):
    page.add("tray").use("place")
    original = page.read("order")
    expect("Original receipt", original, "FS-0001")
    expect("Original amount", page.read("paid"), "$32.50")
    page.use("replay")
    expect("Receipt after retry", page.read("order"), original)
    expect("Server acknowledged the replay", page.read("replay-state"), "Replayed")
    expect("Stock after two requests", api.stock()["tray"], 2)


@pytest.mark.case("UI-03", "Recover when the last item sells during checkout", "Browser")
def test_stale_cart(page, api, expect):
    page.add("pad").add("lamp")
    expect("Initial quote", page.read("total"), "$77.50")
    expect("Another buyer takes the lamp", api.buy({"lamp": 1}, "someone-else").status, 201)
    page.use("place")
    expect("Checkout after the last lamp sells", page.read("bag-title"), "Your bag")
    expect("Both lines remain editable", page.read("count"), "2")
    expect(
        "Error explains the next step",
        page.read("error"),
        "Stock just changed. Remove unavailable items and try again.",
    )
    expect("Stale checkout disabled", page.enabled("place"), False)
    page.use("minus-lamp").use("place")
    expect("Remaining journal order", page.read("paid"), "$16.50")


@pytest.mark.case("UI-04", "Remove the final line and disable checkout", "Browser")
def test_quantity_controls(page, expect):
    expect("Checkout initially disabled", page.enabled("place"), False)
    page.add("tray").use("plus-tray")
    expect("Bag count", page.read("count"), "2")
    expect("Line quantity", page.read("qty-tray"), "2")
    expect("Shipping threshold reached", page.read("shipping"), "Free")
    page.use("minus-tray").use("minus-tray")
    expect("Checkout disabled on empty bag", page.enabled("place"), False)
    expect("Cleared total", page.read("total"), "$0.00")


@pytest.mark.case("UI-05", "Correct and remove a coupon using the keyboard", "Browser")
def test_coupon_correction(page, expect):
    page.add("pad").use("plus-pad").apply("BAD")
    expect("Inline validation", page.read("error"), "That code is not valid. Try DESK15.")
    expect("Stale quote invalidated", page.enabled("place"), False)
    page.apply("DESK15")
    expect("New total", page.read("total"), "$25.25")
    page.use("remove")
    expect("Original qualification restored", page.read("total"), "$29.00")


@pytest.mark.case("UI-06", "Complete checkout on a 390 px viewport", "Browser")
def test_narrow_screen(mobile, shop, expect):
    page = Storefront(mobile, shop)
    expect("Viewport and document widths", page.viewport(), [390, 390])
    page.add("lamp").use("place")
    expect("Receipt total", page.read("paid"), "$65.00")
    expect("No receipt overflow", page.viewport(), [390, 390])
    page.use("again")
    expect("Sold-out control blocked", page.enabled("add-lamp"), False)
    expect("Sold-out label", page.read("add-lamp"), "Sold out")
