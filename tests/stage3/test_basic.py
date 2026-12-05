
import asyncio
import unittest
import gc
from pathlib import Path

from harbor.checkout.catalog import Catalog
from harbor.checkout.quote import QuoteService
from harbor.dispatch.gateway import PaymentGateway, GatewayTimeout
from harbor.dispatch.service import DispatchService, OrderConflict
from harbor.dispatch.warehouse import Warehouse

CATALOG = Path(__file__).resolve().parents[2] / "data" / "catalog.csv"


def build(script=(), lamps=5):
    quotes = QuoteService(Catalog.from_csv(CATALOG))
    warehouse = Warehouse({"LAMP-LED": {"on_hand": lamps}})
    gateway = PaymentGateway(script)
    return DispatchService(quotes, warehouse, gateway), warehouse, gateway


class DispatchSmokeTests(unittest.IsolatedAsyncioTestCase):

    async def test_order_succeeds(self):
        service, warehouse, gateway = build()
        await service.place_order("o-1", [("LAMP-LED", 1)])
        self.assertEqual(warehouse.on_hand["LAMP-LED"], 4)
        self.assertEqual(len(gateway.charges), 1)

    async def test_lost_reply_charges_once(self):
        service, _, gateway = build(["lost_reply"])
        await service.place_order("o-1", [("LAMP-LED", 1)])
        self.assertEqual(len(gateway.charges), 1)

    async def test_coupon_price_is_charged(self):
        service, _, gateway = build()
        await service.place_order("o-1", [("LAMP-LED", 2)], "HARBOUR10")
        expected = service.quotes.quote(
            [("LAMP-LED", 2)], "HARBOUR10"
        )["total_cents"]
        self.assertEqual(gateway.charges[0][1], expected)

    async def test_two_buyers_one_lamp(self):
        service, warehouse, _ = build(lamps=1)
        await asyncio.gather(
            service.place_order("o-1", [("LAMP-LED", 1)]),
            service.place_order("o-2", [("LAMP-LED", 1)]),
            return_exceptions=True,
        )
        self.assertEqual(warehouse.on_hand["LAMP-LED"], 0)

    async def test_gateway_timeout_releases_hold(self):
        service, warehouse, _ = build(["lost_request"] * 3, lamps=1)

        with self.assertRaises(GatewayTimeout):
            await service.place_order("o-1", [("LAMP-LED", 1)])

        self.assertNotIn("o-1", warehouse.holds)
        self.assertEqual(await warehouse.read_available("LAMP-LED"), 1)

    async def test_slow_payment_does_not_stall_different_sku(self):
        first_payment_started = asyncio.Event()
        release_first_payment = asyncio.Event()

        class SlowGateway:
            async def charge(self, key, amount_cents):
                if key.startswith("o-A:"):
                    first_payment_started.set()
                    await release_first_payment.wait()
                return f"pay-{key}"

            async def lookup(self, key):
                return None

        quotes = QuoteService(Catalog.from_csv(CATALOG))
        warehouse = Warehouse({
            "LAMP-LED": {"on_hand": 5},
            "FEND-S": {"on_hand": 5},
        })
        gateway = SlowGateway()
        service = DispatchService(quotes, warehouse, gateway)

        task_a = asyncio.create_task(
            service.place_order("o-A", [("LAMP-LED", 1)])
        )

        try:
            await asyncio.wait_for(first_payment_started.wait(), timeout=2)

            task_b = asyncio.create_task(
                service.place_order("o-B", [("FEND-S", 1)])
            )

            await asyncio.wait_for(task_b, timeout=2)
            self.assertFalse(task_a.done())

        finally:
            release_first_payment.set()
            await task_a

    async def test_opposite_sku_order_does_not_deadlock(self):
        quotes = QuoteService(Catalog.from_csv(CATALOG))
        warehouse = Warehouse({
            "LAMP-LED": {"on_hand": 2},
            "FEND-S": {"on_hand": 2},
        })
        gateway = PaymentGateway()
        service = DispatchService(quotes, warehouse, gateway)

        results = await asyncio.wait_for(
            asyncio.gather(
                service.place_order(
                    "o-A", [("LAMP-LED", 1), ("FEND-S", 1)]
                ),
                service.place_order(
                    "o-B", [("FEND-S", 1), ("LAMP-LED", 1)]
                ),
            ),
            timeout=3,
        )

        self.assertEqual(len(results), 2)

    async def test_cancel_before_payment_releases_hold(self):
        service, warehouse, gateway = build(lamps=1)
        payment_started = asyncio.Event()

        async def slow_payment(order_id, amount_cents, submission=None):
            payment_started.set()
            await asyncio.Event().wait()

        service._take_payment = slow_payment

        caller = asyncio.create_task(
            service.place_order("o-before", [("LAMP-LED", 1)])
        )

        await asyncio.wait_for(payment_started.wait(), timeout=2)
        caller.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await caller

        for _ in range(20):
            if "o-before" not in warehouse.holds:
                break
            await asyncio.sleep(0)

        self.assertNotIn("o-before", warehouse.holds)
        self.assertEqual(gateway.charges, [])

    async def test_new_caller_waits_for_abandoned_submission_cleanup(self):
        service, warehouse, gateway = build(lamps=1)

        write_started = asyncio.Event()
        cleanup_started = asyncio.Event()
        release_cleanup = asyncio.Event()

        original_write_hold = warehouse.write_hold
        original_delete_hold = warehouse.delete_hold

        write_calls = 0

        async def slow_write_hold(order_id, wanted):
            nonlocal write_calls
            write_calls += 1

            await original_write_hold(order_id, wanted)

            if write_calls == 1:
                write_started.set()
                await asyncio.Event().wait()

        async def slow_delete_hold(order_id):
            cleanup_started.set()
            await release_cleanup.wait()
            await original_delete_hold(order_id)

        warehouse.write_hold = slow_write_hold
        warehouse.delete_hold = slow_delete_hold

        first_caller = asyncio.create_task(
            service.place_order("o-retry", [("LAMP-LED", 1)])
        )

        try:
            await asyncio.wait_for(write_started.wait(), timeout=2)

            first_caller.cancel()

            with self.assertRaises(asyncio.CancelledError):
                await first_caller

            await asyncio.wait_for(cleanup_started.wait(), timeout=2)

            second_caller = asyncio.create_task(
                service.place_order("o-retry", [("LAMP-LED", 1)])
            )

            await asyncio.sleep(0)
            self.assertFalse(second_caller.done())

            release_cleanup.set()

            result = await asyncio.wait_for(second_caller, timeout=3)

            self.assertEqual(result["order_id"], "o-retry")
            self.assertIn("o-retry", service._completed)
            self.assertNotIn("o-retry", warehouse.holds)
            self.assertEqual(warehouse.on_hand["LAMP-LED"], 0)
            self.assertEqual(len(gateway.charges), 1)

        finally:
            release_cleanup.set()

            if not first_caller.done():
                first_caller.cancel()

    async def test_cancel_after_payment_does_not_stop_submission(self):
        started = asyncio.Event()
        release = asyncio.Event()

        class SlowGateway:
            async def charge(self, key, amount_cents):
                started.set()
                await release.wait()
                return "payment-success"

            async def lookup(self, key):
                return None

        quotes = QuoteService(Catalog.from_csv(CATALOG))
        warehouse = Warehouse({"LAMP-LED": {"on_hand": 1}})
        service = DispatchService(quotes, warehouse, SlowGateway())

        caller = asyncio.create_task(
            service.place_order("o-after", [("LAMP-LED", 1)])
        )

        await asyncio.wait_for(started.wait(), timeout=2)
        caller.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await caller

        release.set()

        for _ in range(100):
            if "o-after" in service._completed:
                break
            await asyncio.sleep(0.01)

        self.assertIn("o-after", service._completed)
        self.assertEqual(warehouse.on_hand["LAMP-LED"], 0)

    async def test_same_order_id_same_total_quantities_is_reused(self):
        service, _, gateway = build()

        first = await service.place_order(
            "o-repeat",
            [("LAMP-LED", 1), ("LAMP-LED", 1)],
        )
        second = await service.place_order(
            "o-repeat",
            [("LAMP-LED", 2)],
        )

        self.assertEqual(first, second)
        self.assertEqual(len(gateway.charges), 1)

    async def test_reused_order_id_with_different_quantities_conflicts(self):
        service, _, gateway = build()

        await service.place_order("o-repeat", [("LAMP-LED", 1)])

        with self.assertRaises(OrderConflict):
            await service.place_order("o-repeat", [("LAMP-LED", 2)])

        self.assertEqual(len(gateway.charges), 1)

    async def test_reused_order_id_with_different_coupon_conflicts(self):
        service, _, gateway = build()

        await service.place_order("o-repeat", [("LAMP-LED", 1)])

        with self.assertRaises(OrderConflict):
            await service.place_order(
                "o-repeat",
                [("LAMP-LED", 1)],
                "HARBOUR10",
            )

        self.assertEqual(len(gateway.charges), 1)

    async def test_inflight_order_with_different_cart_conflicts(self):
        service, _, gateway = build()

        payment_started = asyncio.Event()
        release_payment = asyncio.Event()
        original_take_payment = service._take_payment

        async def slow_payment(order_id, amount_cents, submission=None):
            payment_started.set()
            await release_payment.wait()
            return await original_take_payment(
                order_id, amount_cents, submission
            )

        service._take_payment = slow_payment

        first_caller = asyncio.create_task(
            service.place_order("o-repeat", [("LAMP-LED", 1)])
        )

        await asyncio.wait_for(payment_started.wait(), timeout=2)

        try:
            with self.assertRaises(OrderConflict):
                await service.place_order(
                    "o-repeat", [("LAMP-LED", 2)]
                )
        finally:
            release_payment.set()

        first_result = await first_caller

        self.assertEqual(first_result["order_id"], "o-repeat")
        self.assertEqual(len(gateway.charges), 1)

    async def test_cancel_during_hold_write_releases_hold(self):
        service, warehouse, _ = build(lamps=1)

        write_started = asyncio.Event()
        allow_write_to_finish = asyncio.Event()

        original_write_hold = warehouse.write_hold

        async def slow_write_hold(order_id, wanted):
            await original_write_hold(order_id, wanted)
            write_started.set()
            await allow_write_to_finish.wait()

        warehouse.write_hold = slow_write_hold

        task = asyncio.create_task(
            service.place_order(
                "o-cancel",
                [("LAMP-LED", 1)],
            )
        )

        await asyncio.wait_for(write_started.wait(), timeout=2)
        task.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertNotIn("o-cancel", warehouse.holds)

    async def test_unexpected_payment_error_releases_hold(self):
        service, warehouse, _ = build(lamps=1)

        async def failing_payment(order_id, amount_cents, submission=None):
            raise RuntimeError("Unexpected payment error")

        service._take_payment = failing_payment

        with self.assertRaises(RuntimeError):
            await service.place_order(
                "o-runtime",
                [("LAMP-LED", 1)],
            )

        self.assertNotIn("o-runtime", warehouse.holds)
        self.assertEqual(
            await warehouse.read_available("LAMP-LED"),
            1,
        )

    async def test_commit_failure_after_payment_keeps_hold(self):
        service, warehouse, _ = build(lamps=1)

        async def successful_payment(order_id, amount_cents, submission=None):
            return "payment-success"

        async def failing_commit(order_id):
            raise RuntimeError("Commit failed")

        service._take_payment = successful_payment
        warehouse.commit_hold = failing_commit

        with self.assertRaises(RuntimeError):
            await service.place_order(
                "o-commit-fail",
                [("LAMP-LED", 1)],
            )

        self.assertIn("o-commit-fail", warehouse.holds)

    async def test_background_task_exception_is_retrieved(self):
        service, _, _ = build(lamps=1)

        started = asyncio.Event()
        release = asyncio.Event()

        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        loop_errors = []

        loop.set_exception_handler(
            lambda loop, context: loop_errors.append(context)
        )

        async def failing_payment(order_id, amount_cents, submission=None):
            submission["payment_started"] = True
            started.set()
            await release.wait()
            raise RuntimeError("Background payment failure")

        service._take_payment = failing_payment

        caller = asyncio.create_task(
            service.place_order("o-background", [("LAMP-LED", 1)])
        )

        try:
            await asyncio.wait_for(started.wait(), timeout=2)

            caller.cancel()

            with self.assertRaises(asyncio.CancelledError):
                await caller

            release.set()

            for _ in range(100):
                if not service._inflight:
                    break
                await asyncio.sleep(0)

            await asyncio.sleep(0)
            gc.collect()
            await asyncio.sleep(0)

            self.assertFalse(
                any(
                    "Task exception was never retrieved"
                    in context.get("message", "")
                    for context in loop_errors
                )
            )

        finally:
            release.set()
            loop.set_exception_handler(previous_handler)


if __name__ == "__main__":
    unittest.main()
