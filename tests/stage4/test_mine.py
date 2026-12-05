import asyncio
import unittest

from harbor.returns.provider import RefundGateway, StockDesk
from harbor.returns.service import RefundPending, ReturnError, ReturnsService

def _sample_quote(cents=1000, qty=1):
    return {
        "lines": [
            {"sku": "SKU-1", "quantity": qty, "tax_class": "standard", "gross_cents": cents, "net_cents": cents},
        ],
        "discount_cents": 0,
        "tax_cents": 0,
        "shipping_cents": 0,
        "total_cents": cents,
        "points": cents // 100,
    }

class TestHL401Returns(unittest.IsolatedAsyncioTestCase):
    async def test_partial_returns_with_indivisible_paid_amount(self):
        quote = {
            "lines": [
                {"sku": "ROPE-1", "quantity": 3, "tax_class": "standard", "gross_cents": 50, "net_cents": 50},
            ],
            "discount_cents": 0,
            "tax_cents": 0,
            "shipping_cents": 0,
            "total_cents": 50,
            "points": 0,
        }
        service = ReturnsService(RefundGateway(), StockDesk(), [])
        service.record_sale("o-1", "pay-1", quote)

        r1 = await service.request_return("r-1", "o-1", "ROPE-1", 1)
        r2 = await service.request_return("r-2", "o-1", "ROPE-1", 1)
        r3 = await service.request_return("r-3", "o-1", "ROPE-1", 1)

        self.assertEqual([r1["refund_cents"], r2["refund_cents"], r3["refund_cents"]], [17, 16, 17])
        self.assertEqual(r1["refund_cents"] + r2["refund_cents"] + r3["refund_cents"], 50)

    async def test_multi_sku_order_refunds_shipping_once_and_allocates_tax(self):
        quote = {
            "lines": [
                {"sku": "SKU-A", "quantity": 3, "tax_class": "standard", "gross_cents": 100, "net_cents": 100},
                {"sku": "SKU-B", "quantity": 1, "tax_class": "standard", "gross_cents": 200, "net_cents": 200},
                {"sku": "GIFT-10", "quantity": 1, "tax_class": "exempt", "gross_cents": 1000, "net_cents": 1000},
            ],
            "discount_cents": 0,
            "tax_cents": 25,
            "shipping_cents": 599,
            "total_cents": 1924,
            "points": 3,
        }
        service = ReturnsService(RefundGateway(), StockDesk(), [])
        service.record_sale("o-2", "pay-2", quote)

        quote["shipping_cents"] = 0
        quote["lines"][0]["net_cents"] = 9999

        rb = await service.request_return("r-b", "o-2", "SKU-B", 1)
        self.assertEqual(rb["refund_cents"], 217)

        ra1 = await service.request_return("r-a1", "o-2", "SKU-A", 1)
        ra2 = await service.request_return("r-a2", "o-2", "SKU-A", 2)
        self.assertEqual(ra1["refund_cents"], 36)
        self.assertEqual(ra2["refund_cents"], 72 + 599)
        self.assertEqual(rb["refund_cents"] + ra1["refund_cents"] + ra2["refund_cents"], 924)

class TestHL402ToHL405(unittest.IsolatedAsyncioTestCase):
    # --- HL-402: Claims ---
    async def test_hl402_concurrent_returns_cannot_overclaim(self):
        gateway, desk = RefundGateway(), StockDesk()
        service = ReturnsService(gateway, desk, [])
        service.record_sale("o-1", "pay-1", _sample_quote())

        results = await asyncio.gather(
            service.request_return("r-1", "o-1", "SKU-1", 1),
            service.request_return("r-2", "o-1", "SKU-1", 1),
            return_exceptions=True,
        )

        self.assertEqual(sum(isinstance(r, dict) for r in results), 1)
        self.assertEqual(sum(isinstance(r, ReturnError) for r in results), 1)
        self.assertEqual(len(gateway.refunds), 1)

    async def test_hl402_pending_return_keeps_units_claimed(self):
        gateway = RefundGateway(script=["lost_request", "lost_request", "lost_request"])
        service = ReturnsService(gateway, StockDesk(), [])
        service.record_sale("o-1", "pay-1", _sample_quote())

        with self.assertRaises(RefundPending):
            await service.request_return("r-1", "o-1", "SKU-1", 1)

        with self.assertRaises(ReturnError):
            await service.request_return("r-2", "o-1", "SKU-1", 1)

    # --- HL-403: Return IDs, lookup, and no double refunds ---
    async def test_hl403_lost_reply_uses_lookup_and_avoids_double_refund(self):
        gateway = RefundGateway(script=["lost_reply", "lost_reply", "lost_reply"])
        desk = StockDesk()
        service = ReturnsService(gateway, desk, [])
        service.record_sale("o-1", "pay-1", _sample_quote())

        res = await service.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(res["refund_cents"], 1000)
        self.assertEqual(len(gateway.refunds), 1)

        # Repeating the same return_id never refunds again
        res2 = await service.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(res2["refund_cents"], 1000)
        self.assertEqual(len(gateway.refunds), 1)

    async def test_hl403_same_return_id_different_args_raises(self):
        service = ReturnsService(RefundGateway(), StockDesk(), [])
        service.record_sale("o-1", "pay-1", _sample_quote(qty=2))
        await service.request_return("r-1", "o-1", "SKU-1", 1)

        with self.assertRaises(ReturnError):
            await service.request_return("r-1", "o-1", "SKU-1", 2)

    # --- HL-404: Restock after confirmation and exactly once ---
    async def test_hl404_restock_only_after_refund_and_once(self):
        gateway = RefundGateway(script=["lost_request", "lost_request", "lost_request", "ok"])
        desk = StockDesk()
        service = ReturnsService(gateway, desk, [])
        service.record_sale("o-1", "pay-1", _sample_quote())

        with self.assertRaises(RefundPending):
            await service.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(desk.on_hand.get("SKU-1", 0), 0)

        await service.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(desk.on_hand["SKU-1"], 1)

        await service.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(desk.on_hand["SKU-1"], 1)

    # --- HL-405: Restarts and cancellation ---
    async def test_hl405_restart_resumes_pending_return(self):
        journal = []
        gateway = RefundGateway(script=["lost_request", "lost_request", "lost_request", "ok"])
        desk = StockDesk()

        s1 = ReturnsService(gateway, desk, journal)
        s1.record_sale("o-1", "pay-1", _sample_quote())
        with self.assertRaises(RefundPending):
            await s1.request_return("r-1", "o-1", "SKU-1", 1)

        # Simulate process restart with new ReturnsService using the same journal
        s2 = ReturnsService(gateway, desk, journal)
        res = await s2.request_return("r-1", "o-1", "SKU-1", 1)
        self.assertEqual(res["refund_cents"], 1000)
        self.assertEqual(len(gateway.refunds), 1)
        self.assertEqual(desk.on_hand["SKU-1"], 1)

    async def test_hl405_cancellation_lets_sent_refund_finish(self):
        gateway, desk = RefundGateway(), StockDesk()
        service = ReturnsService(gateway, desk, [])
        service.record_sale("o-1", "pay-1", _sample_quote())

        task = asyncio.create_task(service.request_return("r-1", "o-1", "SKU-1", 1))
        await asyncio.sleep(0)
        task.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await task

        # Give the background work a chance to finish refund + restock
        for _ in range(5):
            await asyncio.sleep(0)
        self.assertEqual(len(gateway.refunds), 1)
        self.assertEqual(desk.on_hand["SKU-1"], 1)

if __name__ == "__main__":
    unittest.main()