import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

from harbor.inventory.ledger import load_events, replay
from harbor.inventory.reservations import OutOfStock, ReservationBook

EVENTS = Path(__file__).resolve().parents[2] / "data" / "stock_events.jsonl"
NOW = datetime(2026, 11, 2, 15, 0, tzinfo=timezone.utc)


class InventorySmokeTests(unittest.TestCase):
    def setUp(self):
        self.stock = replay(load_events(EVENTS))

    def test_rope_count_matches_shelf(self):
        self.assertEqual(self.stock["ROPE-10"]["on_hand"], 30)

    def test_every_delivery_is_booked_in(self):
        self.assertEqual(self.stock["CHART-A1"]["on_hand"], 30)

    def test_failed_hold_leaves_stock_free(self):
        book = ReservationBook(self.stock, lambda: NOW)
        with self.assertRaises(OutOfStock):
            book.reserve("o-1", [("FEND-S", 5), ("LAMP-LED", 500)])
        self.assertEqual(book.available("FEND-S"), 25)

    def test_stock_copies_are_independent(self):
        original = {
            "ROPE-10": {"on_hand": 30, "history": ["E1"]}
        }
        book = ReservationBook(original, lambda: NOW)

        # Check snapshot independence
        snap = book.snapshot()
        snap["ROPE-10"]["on_hand"] = 99
        snap["ROPE-10"]["history"].append("X")

        self.assertEqual(book.available("ROPE-10"), 30)
        self.assertEqual(book.snapshot()["ROPE-10"]["history"], ["E1"])

        # Check original stock independence after commit
        book.reserve("order-1", [("ROPE-10", 5)])
        book.commit("order-1")

        self.assertEqual(original["ROPE-10"]["on_hand"], 30)
        self.assertEqual(original["ROPE-10"]["history"], ["E1"])

    def test_void_cancels_events_regardless_of_order_and_kind(self):
        events = [
            {
                "source": "dock",
                "event_id": "V1",
                "seq": 1,
                "at": "2026-11-02T10:00:00+00:00",
                "kind": "void",
                "sku": "ROPE",
                "qty": 0,
                "ref": "E1",
            },
            {
                "source": "dock",
                "event_id": "E1",
                "seq": 2,
                "at": "2026-11-02T11:00:00+00:00",
                "kind": "stocktake",
                "sku": "ROPE",
                "qty": 50,
            },
            {
                "source": "dock",
                "event_id": "E2",
                "seq": 3,
                "at": "2026-11-02T12:00:00+00:00",
                "kind": "receive",
                "sku": "ROPE",
                "qty": 10,
            },
        ]

        result = replay(events)

        self.assertEqual(result["ROPE"]["on_hand"], 10)
        self.assertEqual(result["ROPE"]["history"], ["E2"])

    def test_hold_expiry_across_utc_offset_change(self):
        current = [datetime(2026, 3, 29, 1, 55,
                            tzinfo=timezone.utc)]

        book = ReservationBook(
            {"ROPE": {"on_hand": 10, "history": []}},
            lambda: current[0]
        )

        book.reserve("order-1", [("ROPE", 5)])
        self.assertEqual(book.available("ROPE"), 5)

        # Five minutes later, UTC offset changes from +00:00 to +01:00
        current[0] = datetime.fromisoformat("2026-03-29T03:10:00+01:00")
        self.assertEqual(book.available("ROPE"), 10)

    def test_hold_expires_at_exactly_15_minutes(self):
        current = [NOW]

        book = ReservationBook(
            {"ROPE": {"on_hand": 10, "history": []}},
            lambda: current[0]
        )

        book.reserve("order-1", [("ROPE", 5)])
        self.assertEqual(book.available("ROPE"), 5)

        current[0] = NOW + timedelta(minutes=15)
        self.assertEqual(book.available("ROPE"), 10)

    def test_sort_key_accepts_z_timestamp(self):
        events = [
            {
                "source": "dock",
                "event_id": "E1",
                "seq": 1,
                "at": "2026-12-05T10:30:00Z",
                "kind": "receive",
                "sku": "ROPE",
                "qty": 10,
            },
            {
                "source": "dock",
                "event_id": "E2",
                "seq": 2,
                "at": "2026-12-05T11:30:00Z",
                "kind": "receive",
                "sku": "ROPE",
                "qty": 5,
            },
        ]

        result = replay(events)

        self.assertEqual(result["ROPE"]["on_hand"], 15)
        self.assertEqual(result["ROPE"]["history"], ["E1", "E2"])

if __name__ == "__main__":
    unittest.main()
