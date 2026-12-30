"""Independent oracle: decimal USD math vs. the production integer-cent routine."""

from decimal import ROUND_HALF_UP, Decimal
from itertools import product

import pytest

from store.domain import Basket, price

pytestmark = pytest.mark.unit


@pytest.mark.case("RULE-01", "Round a half-cent discount upwards", "Rules")
def test_discount_tie(expect, mode):
    quote = price(Basket.parse({"items": {"pad": 1}, "promo": "DESK15"}), mode)
    expect("Discount in cents", quote.discount, 188)
    expect("Total in cents", quote.total, 1462)


@pytest.mark.case("RULE-02", "Apply the shipping threshold after discounts", "Rules")
def test_shipping(expect, mode):
    cart = {"items": {"pad": 4}}
    full = price(Basket.parse(cart), mode)
    reduced = price(Basket.parse({**cart, "promo": "DESK15"}), mode)
    expect("Shipping on a $50.00 subtotal", full.shipping, 0)
    expect("Shipping on $42.50 after savings", reduced.shipping, 400)
    expect("Reduced total in cents", reduced.total, 4650)


@pytest.mark.case("RULE-03", "Compare every in-stock basket with a decimal oracle", "Rules")
def test_basket_matrix(expect, mode):
    mismatches = []
    count = 0
    for pad, tray, lamp, promo in product(range(6), range(4), range(2), ("", "DESK15")):
        if pad + tray + lamp == 0:
            continue
        items = {k: v for k, v in (("pad", pad), ("tray", tray), ("lamp", lamp)) if v}
        subtotal = Decimal("12.50") * pad + Decimal("28.50") * tray + Decimal("65.00") * lamp
        saving = (subtotal * Decimal("0.15")).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        net = subtotal - saving if promo else subtotal
        wanted = int(100 * (net if net >= 50 else (net + 4)))
        basket = Basket.parse({"items": items, "promo": promo})
        if price(basket, mode).total != wanted:
            mismatches.append((items, promo))
        count += 1
    expect("Non-empty baskets across both coupon states", count, 94)
    expect("Totals differing from Decimal oracle", len(mismatches), 0)


@pytest.mark.case("RULE-04", "Normalize equivalent cart payloads", "Rules")
def test_normalization(expect):
    left = Basket.parse({"items": {"pad": 1, "tray": 2}, "promo": " desk15 "})
    right = Basket.parse({"items": {"tray": 2, "pad": 1}, "promo": "DESK15"})
    expect("Stable request identity across field order and promo casing", left == right, True)
