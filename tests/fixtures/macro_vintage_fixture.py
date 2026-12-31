"""Create a current-clock synthetic vintage fixture for the loopback UI test."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from ict_smc_quant.macro_vintages import seal_snapshot, vintage_envelope


def main():
    root = Path(sys.argv[1])
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    t = now - timedelta(minutes=3)
    def snapshot(at, status, actual, forecast, revised=None):
        return dict(provider="impact_economic_calendar", retrieved_at=at.isoformat(),
                    requested_countries=["US", "EU"],
                    data=dict(start_date=(now-timedelta(days=1)).date().isoformat(),
                              end_date=(now+timedelta(days=1)).date().isoformat(), count=1,
                              releases=[dict(release_id="synthetic-cpi-vintage", country="US",
                                             name="Fixture CPI vintage", time_utc=t.isoformat(),
                                             status=status, actual=actual, consensus_forecast=forecast,
                                             previous=2, previous_revised_to=revised)]))
    receipts = [seal_snapshot(snapshot(t-timedelta(minutes=1), "scheduled", None, 3)),
                seal_snapshot(snapshot(t+timedelta(minutes=1), "released", 5, 4)),
                seal_snapshot(snapshot(t+timedelta(minutes=2), "released", 6, 7, 2.5))]
    with (root/"macro_calendar_snapshot.json").open("x", encoding="utf-8") as f:
        json.dump(vintage_envelope(receipts), f, allow_nan=False)


if __name__ == "__main__":
    main()
