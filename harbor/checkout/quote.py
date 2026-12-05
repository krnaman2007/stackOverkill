"""Builds the price quote a customer sees before paying."""

from harbor.checkout.discounts import allocate, bulk_discount, coupon_discount
from harbor.checkout.tax import tax_for
from copy import deepcopy

SHIPPING_CENTS = 599
FREE_SHIPPING_OVER_CENTS = 5000
GIFT_CARD_PREFIX = "GIFT-"


class QuoteService:
    _cache: dict = {}

    def _apply_bulk(self, goods) -> None:
        groups = {}

        for line in goods:
            groups.setdefault(line["sku"], []).append(line)

        for lines in groups.values():
            quantity = sum(line["quantity"] for line in lines)

            if quantity < 10:
                continue

            gross = sum(line["gross_cents"] for line in lines)
            unit_price = gross // quantity
            discount = bulk_discount(unit_price, quantity)

            shares = allocate(discount, [line["gross_cents"] for line in lines])

            for line, share in zip(lines, shares):
                line["net_cents"] -= share

    def __init__(self, catalog):
        self.catalog = catalog
        self._cache: dict = {}
        self._cache_revision = catalog.revision

    def quote(self, cart, coupon=None) -> dict:
        """cart is a list of (sku, quantity) pairs."""
        if self.catalog.revision != self._cache_revision:
            self._cache.clear()
            self._cache_revision = self.catalog.revision

        cart = tuple(tuple(line) for line in cart)
        key = (self.catalog.revision, cart, coupon)

        if key not in self._cache:
            self._cache[key] = self._build(cart, coupon)
        return deepcopy(self._cache[key])

    def _build(self, cart, coupon) -> dict:
        lines = []
        for sku, quantity in cart:
            if quantity <= 0:
                raise ValueError("quantity must be positive")
            product = self.catalog.get(sku)
            gross = product.price_cents * quantity
            lines.append(
                {
                    "sku": sku,
                    "quantity": quantity,
                    "tax_class": product.tax_class,
                    "gross_cents": gross,
                    "net_cents": gross,
                }
            )

        goods = [line for line in lines if not line["sku"].startswith(GIFT_CARD_PREFIX)]
        self._apply_bulk(goods)
        if coupon is not None:
            weights = [line["net_cents"] for line in goods]
            discount = coupon_discount(coupon, sum(weights))
            for line, share in zip(goods, allocate(discount, weights)):
                line["net_cents"] -= share

        merchandise = sum(line["net_cents"] for line in goods)
        shipping = 0 if not goods or merchandise > FREE_SHIPPING_OVER_CENTS else SHIPPING_CENTS
        tax = tax_for((line["tax_class"], line["net_cents"]) for line in lines)
        net = sum(line["net_cents"] for line in lines)
        return {
            "lines": lines,
            "discount_cents": sum(line["gross_cents"] for line in lines) - net,
            "tax_cents": tax,
            "shipping_cents": shipping,
            "total_cents": net + tax + shipping,
            "points": merchandise // 100,
        }
