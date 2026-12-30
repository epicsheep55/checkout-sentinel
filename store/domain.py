"""Checkout arithmetic, inventory and retry semantics.

Everything monetary is in integer USD cents. Mutation switches live in one place
so that the suite can be exercised against precisely one defect at a time.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from enum import StrEnum
from threading import Lock


class Fault(StrEnum):
    CLEAN = "clean"
    ROUNDING = "rounding"
    RETRY = "retry"
    STOCK = "stock"


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    description: str
    cents: int
    stock: int


PRODUCTS = (
    Product("pad", "Grid journal", "Linen cover · 96 pages", 1250, 5),
    Product("tray", "Catchall tray", "Powder-coated steel", 2850, 3),
    Product("lamp", "Halo lamp", "Matte enamel · warm LED", 6500, 1),
)
PRICES = {p.sku: p.cents for p in PRODUCTS}


class Problem(Exception):
    """Public, finite rejection codes consumed by the storefront."""

    def __init__(self, code: str, status: int = 422) -> None:
        self.code = code
        self.status = status
        super().__init__(code)


@dataclass(frozen=True)
class Basket:
    lines: tuple[tuple[str, int], ...]
    promo: str = ""

    @classmethod
    def parse(cls, body: object) -> Basket:
        if not isinstance(body, dict) or body.keys() - {"items", "promo"}:
            raise Problem("INVALID_PAYLOAD")
        items = body.get("items")
        if not isinstance(items, dict) or not items:
            raise Problem("EMPTY_CART")
        for sku, count in items.items():
            if sku not in PRICES:
                raise Problem("UNKNOWN_ITEM")
            # In Python, isinstance(True, int) is True. A JSON boolean is not a quantity.
            if type(count) is not int or not 1 <= count <= 99:
                raise Problem("INVALID_QUANTITY")
        promo = body.get("promo", "")
        if not isinstance(promo, str) or promo.strip().upper() not in ("", "DESK15"):
            raise Problem("INVALID_PROMO")
        return cls(tuple(sorted(items.items())), promo.strip().upper())


@dataclass(frozen=True)
class Quote:
    subtotal: int
    discount: int
    shipping: int
    total: int


def price(cart: Basket, fault: Fault = Fault.CLEAN) -> Quote:
    subtotal = sum(PRICES[sku] * count for sku, count in cart.lines)
    # Apply the promotion once to the entire basket. Round half a cent upwards.
    half = 0 if fault is Fault.ROUNDING else 50
    discount = (subtotal * 15 + half) // 100 if cart.promo else 0
    net = subtotal - discount
    shipping = 0 if net >= 5000 else 400
    return Quote(subtotal, discount, shipping, net + shipping)


@dataclass(frozen=True)
class Receipt:
    order: str
    quote: Quote


class Shop:
    """Process-local state. One lock linearizes stock checks, writes and replays."""

    def __init__(self, fault: Fault = Fault.CLEAN) -> None:
        self.fault = fault
        self._lock = Lock()
        self._stock = {product.sku: product.stock for product in PRODUCTS}
        self._receipts: dict[str, tuple[Basket, Receipt]] = {}
        self._sequence = 0

    def catalog(self) -> list[dict]:
        with self._lock:
            return [{**asdict(p), "stock": self._stock[p.sku]} for p in PRODUCTS]

    def _available(self, basket: Basket) -> None:
        if any(self._stock[sku] < count for sku, count in basket.lines):
            raise Problem("INSUFFICIENT_STOCK", 409)

    def quote(self, basket: Basket) -> Quote:
        # Quotes never reserve inventory. Another shopper may buy before submission.
        with self._lock:
            self._available(basket)
            return price(basket, self.fault)

    def checkout(self, cart: Basket, key: str | None) -> tuple[Receipt, bool]:
        if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", key):
            raise Problem("INVALID_KEY", 400)
        with self._lock:
            if key in self._receipts and self.fault is not Fault.RETRY:
                previous, receipt = self._receipts[key]
                if previous != cart:
                    raise Problem("KEY_REUSED", 409)
                # This precedes inventory validation, including after a sell-out.
                return receipt, True
            if self.fault is not Fault.STOCK:
                self._available(cart)
            totals = price(cart, self.fault)
            for sku, count in cart.lines:
                self._stock[sku] -= count
            self._sequence += 1
            receipt = Receipt(f"FS-{self._sequence:04d}", totals)
            self._receipts[key] = (cart, receipt)
            return receipt, False
