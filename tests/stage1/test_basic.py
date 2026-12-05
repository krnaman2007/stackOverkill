
import unittest
from pathlib import Path

from harbor.checkout.catalog import Catalog
from harbor.checkout.quote import QuoteService
from harbor.checkout.tax import tax_for
from harbor.checkout.money import parse_amount

CATALOG = Path(__file__).resolve().parents[2] / "data" / "catalog.csv"


class CheckoutSmokeTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog.from_csv(CATALOG)
        self.service = QuoteService(self.catalog)

    def test_simple_quote(self):
        quote = self.service.quote([("ROPE-10", 1)])
        self.assertEqual(quote["total_cents"], 2400 + 198 + 599)

    def test_fender_price_matches_supplier_sheet(self):
        self.assertEqual(self.catalog.get("FEND-S").price_cents, 1850)

    def test_coupon_discount_adds_up(self):
        quote = self.service.quote([("TEA-TIN", 1), ("CHART-A1", 1), ("ROPE-10", 1)], "TAKE5")
        self.assertEqual(quote["discount_cents"], 500)

    def test_price_change_shows_in_next_quote(self):
        self.service.quote([("ROPE-10", 1)])
        self.catalog.set_price("ROPE-10", 3000)
        self.assertEqual(self.service.quote([("ROPE-10", 1)])["lines"][0]["gross_cents"], 3000)

    def test_bulk_discount_split_lines(self):
        quote = self.service.quote([("FEND-S", 6), ("FEND-S", 4)])

        self.assertEqual(quote["discount_cents"], 925)
        self.assertEqual(
            sum(line["net_cents"] for line in quote["lines"]),
            17575,
        )

    def test_cached_quote_is_not_mutated_by_caller(self):
        service = self.service

        first = service.quote([("FEND-S", 1)])
        first["gift_message"] = "Hello"
        first["lines"][0]["quantity"] = 99

        second = service.quote([("FEND-S", 1)])

        self.assertNotIn("gift_message", second)
        self.assertEqual(second["lines"][0]["quantity"], 1)

    def test_tax_groups_lines_by_tax_class(self):
        self.assertEqual(
            tax_for([("standard", 1), ("standard", 6)]),
            1,
        )

    def test_tax_uses_half_up_rounding(self):
        self.assertEqual(tax_for([("standard", 200)]), 17)
        self.assertEqual(tax_for([("standard", 1000)]), 83)

    def test_quote_cache_accepts_list_style_cart_lines(self):
        cart = [["FEND-S", 1]]

        first = self.service.quote(cart)
        second = self.service.quote(cart)

        self.assertEqual(first, second)

    def test_quote_cache_clears_old_catalog_revisions(self):
        cart = [["FEND-S", 1]]

        self.service.quote(cart)
        self.assertEqual(len(self.service._cache), 1)

        self.catalog.revision += 1
        self.service.quote(cart)

        self.assertEqual(len(self.service._cache), 1)
        self.assertTrue(
            all(key[0] == self.catalog.revision for key in self.service._cache)
        )

    def test_parse_amount_rejects_unicode_digits(self):
        with self.assertRaises(ValueError):
            parse_amount("١٢")

        with self.assertRaises(ValueError):
            parse_amount("१२")


if __name__ == "__main__":
    unittest.main()
