from dataclasses import replace
from datetime import datetime, timedelta, timezone
import sqlite3
import unittest

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.research_pipeline import ResearchEvent
from ict_smc_quant.storage import CanonicalStore


def bar(index=0, close=100.0):
    stamp = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=index)
    return MarketBar("BTCUSDT", "BINANCE_FUTURES", "M1", stamp,
                     stamp + timedelta(seconds=1), close, close + 1,
                     close - 1, close, 10, "exchange_traded")


def event(event_id="evt-1"):
    return ResearchEvent(event_id, "setup_detected",
                         datetime(2025, 1, 1, tzinfo=timezone.utc),
                         "BTCUSDT", "BINANCE_FUTURES", "M1",
                         "source-hash", "research-cycle-v1", "payload-hash")


class CanonicalStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = CanonicalStore(":memory:")

    def tearDown(self):
        self.store.close()

    def test_migrations_and_idempotent_bars(self):
        self.assertEqual(self.store.schema_version, 3)
        self.assertEqual(self.store.append_bars([bar(), bar(1)]), 2)
        self.assertEqual(self.store.append_bars([bar(), bar(1)]), 0)
        self.assertEqual(self.store.count_bars(), 2)

    def test_conflicting_bar_fails_closed(self):
        self.store.append_bars([bar()])
        with self.assertRaisesRegex(ValueError, "conflicting bar"):
            self.store.append_bars([bar(close=101)])

    def test_events_are_idempotent_and_append_only(self):
        self.assertEqual(self.store.append_events([event()]), 1)
        self.assertEqual(self.store.append_events([event()]), 0)
        self.assertEqual(self.store.count_events(), 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute(
                "UPDATE research_events SET event_type='changed' WHERE event_id='evt-1'"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.store._connection.execute("DELETE FROM research_events WHERE event_id='evt-1'")

    def test_event_id_collision_fails_closed(self):
        self.store.append_events([event()])
        with self.assertRaisesRegex(ValueError, "conflicting research event"):
            self.store.append_events([replace(event(), payload_digest="different")])

    def test_filter_events_by_instrument(self):
        self.store.append_events([event()])
        self.assertEqual(len(self.store.list_events(instrument="BTCUSDT")), 1)
        self.assertEqual(self.store.list_events(instrument="ETHUSDT"), ())


if __name__ == "__main__":
    unittest.main()
