"""Read-only, caller-supplied MT5 quote evidence. Never a broker fill assertion."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from math import isfinite
from pathlib import Path
import re

from .order_simulation import liquidation_price, protection_crossings
from .tick_data import TickQuote, parse_bid_ask_csv

UTC = timezone.utc
MAX_FILE = 64 * 1024 * 1024


def _aware(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("timestamps require explicit timezone offsets")
    return stamp.astimezone(UTC)


def _offset(text: str):
    if not re.fullmatch(r"[+-]\d\d:\d\d", text):
        raise ValueError("MT5 export offset must be +HH:MM or -HH:MM")
    minutes = int(text[1:3]) * 60 + int(text[4:6])
    if int(text[4:6]) >= 60 or minutes > 14 * 60:
        raise ValueError("invalid MT5 export offset")
    return timezone(timedelta(minutes=minutes if text[0] == "+" else -minutes))


def read_export(path: Path, *, symbol: str, tick_offset: str | None):
    """MT5 Symbols > Ticks export, or existing normalized bid/ask CSV.

    Sparse export rows carry a value only when the MT5 flags explicitly show
    that side did not change. An unknown initial side is never invented.
    """
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError("invalid or oversized quote file")
    raw = path.read_bytes()
    if len(raw) > MAX_FILE:
        raise ValueError("oversized quote file")
    digest = hashlib.sha256(raw).hexdigest()
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    data = raw.decode(encoding)
    line = data.splitlines()[0] if data else ""
    delim = "\t" if "\t" in line else ";" if ";" in line else ","
    reader = csv.DictReader(io.StringIO(data), delimiter=delim)
    fields = [x.strip().strip("<>").lower() for x in reader.fieldnames or []]
    if len(fields) != len(set(fields)):
        raise ValueError("duplicate quote header")
    if "date" not in fields or "time" not in fields:
        if delim != ",":
            raise ValueError("normalized CSV requires comma delimiter")
        yield from parse_bid_ask_csv(io.StringIO(data), instrument=symbol,
                                     source_id="local_mt5_export_unattested",
                                     source_file_sha256=digest)
        return
    if tick_offset is None:
        raise ValueError("provide the confirmed MT5 export UTC offset; do not assume PC offset")
    zone = _offset(tick_offset)
    if not {"date", "time", "bid", "ask"} <= set(fields):
        raise ValueError("export must contain DATE, TIME, BID, ASK")
    last = None
    bid = ask = None
    for seq, row in enumerate(reader):
        if None in row or any(v is None for v in row.values()):
            raise ValueError("malformed quote row")
        r = {k.strip().strip("<>").lower(): v.strip() for k, v in row.items()}
        stamp = datetime.fromisoformat(r["date"].replace(".", "-") + "T" + r["time"])
        if stamp.utcoffset() is not None:
            raise ValueError("unexpected timestamp offset in split MT5 export")
        stamp = stamp.replace(tzinfo=zone).astimezone(UTC)
        if last is not None and stamp < last:
            raise ValueError("out-of-order quotes")
        last = stamp
        flags = int(r["flags"]) if r.get("flags") else None
        if flags is not None and flags < 0:
            raise ValueError("invalid flags")
        def value(key, previous, flag):
            if r[key]:
                x = float(r[key])
                if not isfinite(x) or x <= 0:
                    raise ValueError("invalid price; no valid executable quote")
                return x
            if flags is None or flags & flag or previous is None:
                raise ValueError("missing quote side; export full Bid/Ask or valid unchanged flags")
            return previous
        bid, ask = value("bid", bid, 2), value("ask", ask, 4)
        yield TickQuote(symbol, "local_mt5_export_unattested", stamp, bid, ask, 0., 0., seq, digest)


def audit_exit(ticks, *, symbol: str, side: str, opened_at: datetime,
               closed_at: datetime, target: float, entry: float, actual_close: float,
               initial_stop: float | None = None, stop_changes=(), max_gap_seconds=60):
    """Examine observed quote thresholds while a position was reported open.

    No inferred fill, broker fault, authoritative completeness, or permission.
    Quotes on event boundaries are excluded because ordering is not known.
    """
    if (opened_at.utcoffset() is None or closed_at.utcoffset() is None or closed_at <= opened_at
            or side not in ("buy", "sell") or not symbol.strip()
            or not all(isfinite(x) and x > 0 for x in (entry, actual_close, target, max_gap_seconds))
            or not (target > entry if side == "buy" else target < entry)):
        raise ValueError("invalid exit audit parameters")
    changes = tuple(stop_changes)
    if changes and initial_stop is None:
        raise ValueError("initial stop required for stop history")
    previous_change = opened_at
    for at, stop in changes:
        if at.utcoffset() is None or not previous_change < at < closed_at:
            raise ValueError("stop changes must be strictly ordered within position lifetime")
        protection_crossings(side, entry, entry, stop=stop, target=target)
        previous_change = at
    protection_crossings(side, entry, entry, stop=initial_stop, target=target)
    first_tp = first_sl = first_chart_only = None
    first = last = None
    prev = None
    identity = None
    change_idx = count = ambiguous = 0
    stop = initial_stop
    max_gap = 0.
    minimum = maximum = None
    for q in ticks:
        key = (q.instrument, q.source_id, q.source_file_sha256)
        if q.instrument != symbol or (identity is not None and key != identity):
            raise ValueError("mixed instrument or source evidence")
        identity = key
        if prev is not None and (q.timestamp < prev.timestamp or q.sequence <= prev.sequence):
            raise ValueError("quote ordering or sequence invalid")
        prev = q
        if not opened_at < q.timestamp < closed_at:
            continue
        while change_idx < len(changes) and changes[change_idx][0] < q.timestamp:
            stop = changes[change_idx][1]
            change_idx += 1
        at_change = change_idx < len(changes) and changes[change_idx][0] == q.timestamp
        mark = liquidation_price(side, q.bid, q.ask)
        sl, tp = protection_crossings(side, q.bid, q.ask, stop=stop, target=target)
        observed = dict(timestamp=q.timestamp.isoformat(), bid=q.bid, ask=q.ask, executable_price=mark)
        if tp and first_tp is None:
            first_tp = observed
        if sl and not at_change and first_sl is None:
            first_sl = observed
        if at_change:
            ambiguous += 1
        if side == "sell" and q.bid <= target < q.ask and first_chart_only is None:
            first_chart_only = observed
        minimum = mark if minimum is None else min(minimum, mark)
        maximum = mark if maximum is None else max(maximum, mark)
        max_gap = max(max_gap, (q.timestamp - (last or opened_at)).total_seconds())
        first = first or q.timestamp
        last = q.timestamp
        count += 1
    max_gap = max(max_gap, (closed_at - (last or opened_at)).total_seconds())
    coverage = bool(count and max_gap <= max_gap_seconds)
    status = ("executable_target_observed" if first_tp else
              "bid_only_target_observed" if first_chart_only else
              "no_target_observed" if count else "no_quotes_in_window")
    return dict(status=status, symbol=symbol, side=side, target=target,
                observed_ticks=count, first_target_crossing=first_tp,
                first_stop_crossing=first_sl, first_bid_only_crossing=first_chart_only,
                first_tick=first.isoformat() if first else None,
                last_tick=last.isoformat() if last else None,
                min_executable=minimum, max_executable=maximum,
                max_observed_gap_seconds=max_gap, gap_threshold_seconds=max_gap_seconds,
                gap_threshold_met=coverage, ambiguous_stop_change_ticks=ambiguous,
                observed_gross_price_move=(actual_close-entry)*(1 if side=="buy" else -1),
                actual_close=actual_close, source_sha256=identity[2] if identity else None,
                quote_history_complete_verified=False, actual_fill_verified=False,
                broker_fault_established=False, execution_authorized=False,
                evidence_type="local_export_unattested", order_authority=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ticks", type=Path, required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--side", choices=("buy","sell"), required=True)
    p.add_argument("--opened", type=_aware, required=True)
    p.add_argument("--closed", type=_aware, required=True)
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--target", type=float, required=True)
    p.add_argument("--actual-close", type=float, required=True)
    p.add_argument("--initial-stop", type=float)
    p.add_argument("--stop-change", action="append", default=[], metavar="TIMESTAMP=PRICE")
    p.add_argument("--tick-offset", help="Confirmed UTC offset of MT5 CSV split date/time fields")
    args=p.parse_args()
    try:
        changes=[(_aware(x.rsplit("=",1)[0]),float(x.rsplit("=",1)[1])) for x in args.stop_change]
        result=audit_exit(read_export(args.ticks,symbol=args.symbol,tick_offset=args.tick_offset),
                          symbol=args.symbol,side=args.side,opened_at=args.opened,closed_at=args.closed,
                          entry=args.entry,target=args.target,actual_close=args.actual_close,
                          initial_stop=args.initial_stop,stop_changes=changes)
    except (ValueError, OSError, IndexError, OverflowError) as e:
        p.error(str(e))
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
