"""Takes goods back and refunds what was paid for them."""

import asyncio
import copy
import uuid

from harbor.checkout.discounts import allocate
from harbor.checkout.money import round_half_up
from harbor.checkout.tax import tax_for
from harbor.returns.provider import RefundTimeout

REFUND_ATTEMPTS = 3
GIFT_CARD_PREFIX = "GIFT-"


class ReturnError(Exception):
    pass


class RefundPending(Exception):
    """The refund is not confirmed yet. Send the same return again later."""


class ReturnsService:
    def __init__(self, gateway, stock_desk, journal):
        """journal is a list of dicts that survives restarts. Only append to it."""
        self.gateway = gateway
        self.stock_desk = stock_desk
        self.journal = journal
        self._inflight: dict[str, asyncio.Task] = {}

    def _find(self, kind, field, value):
        return next((e for e in self.journal if e["type"] == kind and e[field] == value), None)

    def _tax_breakdown(self, quote):
        class_nets = {}

        for line in quote["lines"]:
            tc = line["tax_class"]
            class_nets[tc] = class_nets.get(tc, 0) + line["net_cents"]

        calculated = {
            tc: tax_for([(tc, net)])
            for tc, net in class_nets.items()
        }

        recorded_total = quote["tax_cents"]
        calculated_total = sum(calculated.values())

        if recorded_total == calculated_total:
            return calculated

        if calculated_total == 0:
            if recorded_total == 0:
                return calculated
            if len(calculated) == 1:
                return {next(iter(calculated)): recorded_total}
            raise ValueError("cannot allocate recorded tax across tax classes")

        shares = allocate(
            recorded_total,
            list(calculated.values()),
        )

        return dict(zip(calculated.keys(), shares))

    def record_sale(self, order_id, payment_id, quote) -> None:
        if self._find("sale", "order_id", order_id) is None:
            saved_quote = copy.deepcopy(quote)
            saved_quote["tax_by_class"] = self._tax_breakdown(saved_quote)

            self.journal.append({
                "type": "sale",
                "order_id": order_id,
                "payment_id": payment_id,
                "quote": saved_quote,
            })

    def _claimed(self, order_id, sku) -> int:
        return sum(e["quantity"] for e in self.journal
                    if e["type"] == "claim" and e["order_id"] == order_id and e["sku"] == sku)

    def _paid_for(self, quote, sku) -> int:
        products = {}
        for line in quote["lines"]:
            if line["sku"].startswith(GIFT_CARD_PREFIX):
                continue
            entry = products.setdefault(line["sku"], {"net": 0, "tax_class": line["tax_class"]})
            entry["net"] += line["net_cents"]

        tc = products[sku]["tax_class"]
        class_skus = [s for s, p in products.items() if p["tax_class"] == tc]
        class_net = sum(line["net_cents"] for line in quote["lines"] if line["tax_class"] == tc)
        if "tax_by_class" in quote:
            class_tax = quote["tax_by_class"].get(tc, 0)
        else:
            class_tax = 0 if quote["tax_cents"] == 0 else tax_for([(tc, class_net)])
        tax_shares = allocate(class_tax, [products[s]["net"] for s in class_skus])
        return products[sku]["net"] + tax_shares[class_skus.index(sku)]

    async def request_return(self, return_id, order_id, sku, quantity) -> dict:
        claim = self._find("claim", "return_id", return_id)
        if claim is not None:
            if (claim["order_id"], claim["sku"], claim["quantity"]) != (order_id, sku, quantity):
                raise ReturnError("return ID already used for something else")
            done = self._find("done", "return_id", return_id)
            if done is not None:
                return {"return_id": return_id, "order_id": order_id, "refund_cents": done["amount_cents"]}
        else:
            sale = self._find("sale", "order_id", order_id)
            if sale is None:
                raise ReturnError("unknown order")
            lines = [line for line in sale["quote"]["lines"] if line["sku"] == sku]
            if not lines or sku.startswith(GIFT_CARD_PREFIX):
                raise ReturnError("this cannot be returned")
            bought = sum(line["quantity"] for line in lines)
            before = self._claimed(order_id, sku)
            if quantity <= 0 or before + quantity > bought:
                raise ReturnError("bad quantity")

            paid = self._paid_for(sale["quote"], sku)
            amount = round_half_up(paid * (before + quantity), bought) - round_half_up(paid * before, bought)

            total_goods = sum(line["quantity"] for line in sale["quote"]["lines"]
                                if not line["sku"].startswith(GIFT_CARD_PREFIX))
            total_claimed = sum(e["quantity"] for e in self.journal
                                if e["type"] == "claim" and e["order_id"] == order_id)
            if total_claimed + quantity == total_goods:
                amount += sale["quote"]["shipping_cents"]

            claim = {
                "type": "claim",
                "return_id": return_id,
                "order_id": order_id,
                "sku": sku,
                "quantity": quantity,
                "amount_cents": amount,
                "refund_key": uuid.uuid4().hex,
                "restock_key": uuid.uuid4().hex,
            }
            self.journal.append(claim)

        task = self._inflight.get(return_id)
        if task is None:
            task = asyncio.create_task(self._execute(claim))
            self._inflight[return_id] = task
            task.add_done_callback(lambda _: self._inflight.pop(return_id, None))
        return await asyncio.shield(task)

    async def _execute(self, claim) -> dict:
        return_id = claim["return_id"]
        sale = self._find("sale", "order_id", claim["order_id"])

        if self._find("refunded", "return_id", return_id) is None:
            if claim["amount_cents"] > 0:
                await self._send_refund(claim["refund_key"], sale["payment_id"], claim["amount_cents"])
            self.journal.append({"type": "refunded", "return_id": return_id})

        if self._find("done", "return_id", return_id) is None:
            await self.stock_desk.restock(claim["restock_key"], claim["sku"], claim["quantity"])
            self.journal.append({
                "type": "done",
                "return_id": return_id,
                "order_id": claim["order_id"],
                "sku": claim["sku"],
                "quantity": claim["quantity"],
                "amount_cents": claim["amount_cents"],
            })

        return {"return_id": return_id, "order_id": claim["order_id"], "refund_cents": claim["amount_cents"]}

    async def _send_refund(self, refund_key, payment_id, amount_cents) -> None:
        for _ in range(REFUND_ATTEMPTS):
            try:
                await self.gateway.refund(refund_key, payment_id, amount_cents)
                return
            except RefundTimeout:
                pass
        if await self.gateway.lookup(refund_key) is not None:
            return
        raise RefundPending(refund_key)