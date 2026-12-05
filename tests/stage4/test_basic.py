import unittest
from pathlib import Path

from harbor.checkout.catalog import Catalog
from harbor.checkout.quote import QuoteService
from harbor.returns.provider import RefundGateway, StockDesk
from harbor.returns.service import ReturnsService
from unittest.mock import patch

CATALOG = Path(__file__).resolve().parents[2] / "data" / "catalog.csv"


class ReturnsSmokeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.quote = QuoteService(Catalog.from_csv(CATALOG)).quote([("TEA-TIN", 3)])
        self.gateway, self.desk = RefundGateway(), StockDesk()
        self.service = ReturnsService(self.gateway, self.desk, [])
        self.service.record_sale("o-1", "pay-1", self.quote)

    async def test_full_return_in_one_go_restocks(self):
        await self.service.request_return("r-1", "o-1", "TEA-TIN", 3)
        self.assertEqual(self.desk.on_hand["TEA-TIN"], 3)

    async def test_returns_in_pieces_add_up(self):
        refunds = [await self.service.request_return(f"r-{i}", "o-1", "TEA-TIN", 1) for i in range(3)]
        self.assertEqual(sum(r["refund_cents"] for r in refunds), self.quote["total_cents"])

    async def test_refund_uses_original_sale_tax_after_rate_change(self):
        original_total = self.quote["total_cents"]

        with patch("harbor.checkout.tax.RATES", {
            "standard": 0,
            "reduced": 0,
            "exempt": 0,
        }):
            result = await self.service.request_return(
                "r-tax-1", "o-1", "TEA-TIN", 3
            )

        self.assertEqual(result["refund_cents"], original_total)


    def test_custom_tax_total_is_distributed_across_classes(self):
        quote = {
            "lines": [
                {
                    "sku": "A",
                    "quantity": 1,
                    "tax_class": "standard",
                    "gross_cents": 1000,
                    "net_cents": 1000,
                },
                {
                    "sku": "B",
                    "quantity": 1,
                    "tax_class": "reduced",
                    "gross_cents": 1000,
                    "net_cents": 1000,
                },
            ],
            "tax_cents": 17,
            "shipping_cents": 0,
            "total_cents": 2017,
        }

        self.service.record_sale("o-2", "pay-2", quote)

        saved = self.service._find("sale", "order_id", "o-2")["quote"]

        self.assertEqual(saved["tax_by_class"], {
            "standard": 13,
            "reduced": 4,
        })
        self.assertEqual(sum(saved["tax_by_class"].values()), 17)


if __name__ == "__main__":
    unittest.main()
