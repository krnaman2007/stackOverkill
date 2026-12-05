
"""Takes an order from cart to paid."""

import copy
import uuid
import asyncio

from harbor.dispatch.gateway import GatewayTimeout, PaymentDeclined
from harbor.inventory.reservations import OutOfStock

PAYMENT_ATTEMPTS = 3


class OrderConflict(Exception):
    """An order ID was reused for a different cart or coupon."""


class DispatchService:
    def __init__(self, quotes, warehouse, gateway):
        self.quotes = quotes
        self.warehouse = warehouse
        self.gateway = gateway
        self._completed = {}
        self._completed_requests = {}
        self._sku_locks = {}
        self._inflight = {}

    def _request_key(self, cart, coupon):
        quantities = {}

        for sku, quantity in cart:
            quantities[sku] = quantities.get(sku, 0) + quantity

        return (tuple(sorted(quantities.items())), coupon)

    @staticmethod
    def _consume_task_exception(task):
        if not task.cancelled():
            task.exception()

    async def place_order(self, order_id, cart, coupon=None):
        request_key = self._request_key(cart, coupon)

        while True:
            if order_id in self._completed:
                if self._completed_requests[order_id] != request_key:
                    raise OrderConflict(order_id)

                return copy.deepcopy(self._completed[order_id])

            submission = self._inflight.get(order_id)

            if submission is not None:
                if submission["request_key"] != request_key:
                    raise OrderConflict(order_id)

                if submission["abandoned"]:
                    old_task = submission["task"]
                    await asyncio.wait({old_task})
                    continue

            if submission is None:
                submission = {
                    "callers": 0,
                    "payment_started": False,
                    "abandoned": False,
                    "task": None,
                    "request_key": request_key,
                }
                self._inflight[order_id] = submission
                submission["task"] = asyncio.create_task(
                    self._submit_order(order_id, cart, coupon, submission)
                )
                submission["task"].add_done_callback(
                    self._consume_task_exception
                )

            break

        task = submission["task"]
        submission["callers"] += 1

        try:
            return copy.deepcopy(await asyncio.shield(task))
        finally:
            submission["callers"] -= 1

            if (
                submission["callers"] == 0
                and not submission["payment_started"]
                and not task.done()
            ):
                submission["abandoned"] = True
                task.cancel()

    async def _submit_order(self, order_id, cart, coupon, submission):
        hold_created = False
        payment_succeeded = False

        try:
            quote = self.quotes.quote(cart, coupon)

            wanted = {}
            for sku, quantity in cart:
                wanted[sku] = wanted.get(sku, 0) + quantity

            hold_created = True
            await self._hold(order_id, wanted)

            payment_id = await self._take_payment(
                order_id,
                quote["total_cents"],
                submission,
            )
            payment_succeeded = True

            await self.warehouse.commit_hold(order_id)

            receipt = {
                "order_id": order_id,
                "payment_id": payment_id,
                "charged_cents": quote["total_cents"],
            }

            self._completed[order_id] = receipt
            self._completed_requests[order_id] = submission["request_key"]

            return receipt

        finally:
            if hold_created and not payment_succeeded:
                await self.warehouse.delete_hold(order_id)

            if self._inflight.get(order_id) is submission:
                self._inflight.pop(order_id, None)

    async def _hold(self, order_id, wanted) -> None:
        locks = [
            self._sku_locks.setdefault(sku, asyncio.Lock())
            for sku in sorted(wanted)
        ]

        acquired = []
        try:
            for lock in locks:
                await lock.acquire()
                acquired.append(lock)

            for sku, quantity in wanted.items():
                if quantity > await self.warehouse.read_available(sku):
                    raise OutOfStock(sku)

            await self.warehouse.write_hold(order_id, wanted)

        finally:
            for lock in reversed(acquired):
                lock.release()

    async def _take_payment(self, order_id, amount_cents, submission=None):
        key = f"{order_id}:{uuid.uuid4().hex}"

        for attempt in range(PAYMENT_ATTEMPTS):
            try:
                if attempt == 0 and submission is not None:
                    submission["payment_started"] = True

                return await self.gateway.charge(key, amount_cents)

            except GatewayTimeout:
                if attempt == PAYMENT_ATTEMPTS - 1:
                    payment_id = await self.gateway.lookup(key)
                    if payment_id is not None:
                        return payment_id
                    raise
