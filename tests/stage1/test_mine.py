import unittest
from harbor.checkout.money import parse_amount
from harbor.checkout.discounts import allocate
from harbor.checkout.catalog import Catalog, Product
from harbor.checkout.quote import QuoteService

class TestExample(unittest.TestCase):
    def test_parse_decimal(self):
        self.assertEqual(parse_amount("12.5"), 1250)

    def test_whole_no(self):
        self.assertEqual(parse_amount("12"), 1200)

    def test_negative(self):
        self.assertEqual(parse_amount("-12.5"), -1250)
    
    def test_allocate_distributes_remainder_cents(self):
        self.assertEqual(allocate(100, [1, 1, 1]), [34, 33, 33])
        self.assertEqual(allocate(10, [1, 2]), [3, 7])
        shares = allocate(500, [1100, 1400, 2400])
        self.assertEqual(sum(shares), 500)

    def test_price_change_updates_cached_quote(self):
        catalog = Catalog([Product("ROPE-10", "Rope", 2400, "standard")])
        service = QuoteService(catalog)

        first = service.quote([("ROPE-10", 1)])
        self.assertEqual(first["lines"][0]["gross_cents"], 2400)
        self.assertEqual(catalog.lookups, 1)

        service.quote([("ROPE-10", 1)])
        self.assertEqual(catalog.lookups, 1)
        catalog.set_price("ROPE-10", 3000)
        updated = service.quote([("ROPE-10", 1)])
        self.assertEqual(updated["lines"][0]["gross_cents"], 3000)
        self.assertEqual(catalog.lookups, 2)

    def test_separate_shops_do_not_share_cache(self):
        shop_a = QuoteService(Catalog([Product("ROPE-10", "Rope", 2400, "standard")]))
        shop_b = QuoteService(Catalog([Product("ROPE-10", "Rope", 3500, "standard")]))
        self.assertEqual(shop_a.quote([("ROPE-10", 1)])["lines"][0]["gross_cents"], 2400)
        self.assertEqual(shop_b.quote([("ROPE-10", 1)])["lines"][0]["gross_cents"], 3500)

    