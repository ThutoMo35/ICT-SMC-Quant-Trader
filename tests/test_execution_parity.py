import sqlite3
import unittest
from datetime import datetime, timedelta, timezone

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.event_engine import (
    create_replay_schema, replay_incremental, replay_sqlite_bars,
    setup_candidate_hash,
)
from ict_smc_quant.scanner import ScannerConfig, scan_bars

UTC = timezone.utc


def seven_day_fixture():
    start = datetime(2026, 1, 5, tzinfo=UTC)
    rows = []
    price = 1.1000
    # 7 days of M5 bars: deterministic impulses, gaps and reversals.
    for i in range(7 * 24 * 12):
        drift = ((i % 37) - 18) * 0.000012
        impulse = 0.0009 if i % 53 == 0 else -0.0008 if i % 71 == 0 else 0.0
        o = price
        c = max(0.5, o + drift + impulse)
        h = max(o, c) + (0.00015 if i % 5 else 0.00035)
        l = min(o, c) - (0.00015 if i % 7 else 0.00035)
        ts = start + timedelta(minutes=5 * i)
        rows.append(MarketBar(
            "EURUSD", "PARITY_TEST", "M5", ts, ts + timedelta(minutes=5),
            o, h, l, c, 100 + (i % 11), "tick", True, f"fixture-{i}",
        ))
        price = c
    return rows


class ExecutionParityTests(unittest.TestCase):
    def test_seven_day_sqlite_replay_matches_batch_candidate_hashes(self):
        bars = seven_day_fixture()
        db = sqlite3.connect(":memory:")
        create_replay_schema(db)
        db.executemany(
            """INSERT INTO market_bars VALUES
               (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [(
                b.instrument, b.venue, b.timeframe, b.timestamp.isoformat(),
                b.received_at.isoformat(), b.open, b.high, b.low, b.close,
                b.volume, b.volume_type, int(b.is_closed), b.source_id,
            ) for b in bars],
        )
        db.commit()
        replayed = list(replay_sqlite_bars(db))
        cfg = ScannerConfig()
        batch = {s.setup_id: setup_candidate_hash(s) for s in scan_bars(replayed, cfg)}
        incremental = {
            e.setup.setup_id: e.event_id for e in replay_incremental(replayed, cfg)
        }
        self.assertEqual(len(replayed), 7 * 24 * 12)
        self.assertTrue(batch, "fixture must exercise at least one scanner setup")
        self.assertEqual(batch, incremental)
        db.close()


if __name__ == "__main__":
    unittest.main()
