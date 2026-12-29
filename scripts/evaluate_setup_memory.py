"""Offline M15 setup screening. Historical price moves, never quote fills or P&L."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import groupby
from math import isfinite
from pathlib import Path
from statistics import fmean

from ict_smc_quant.case_memory import CaseMemory, SetupContext, market_vector
from ict_smc_quant.continuous_learning import Outcome
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.forecast import forecast_baselines
from ict_smc_quant.internal_intelligence import ForecastScope, ModelEstimate
from ict_smc_quant.paper_review import explain_decision
from ict_smc_quant.regime_shocks import classify
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.risk_boundary import Limits, Proposal, Snapshot
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.unified_runtime import UnifiedRuntime

STEP = timedelta(minutes=15)
HORIZON = 4
VERSION = "ohlc-screen-v1"


def load_bars(path):
    match = re.fullmatch(r"([A-Z]{6})M15\.csv", path.name)
    if not match:
        raise ValueError("expected SYMBOLM15.csv")
    bars = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for date, clock, o, h, low, c, _volume, _spread in csv.reader(stream):
            # Relative clock for this file only. No inferred broker timezone or session.
            at = datetime.strptime(f"{date} {clock}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            if at.minute % 15 or float(low) <= 0:
                raise ValueError("off-grid or nonpositive bar")
            bars.append(MarketBar(match[1], "FILE", "15m", at, at + STEP,
                                  float(o), float(h), float(low), float(c)))
    if len(bars) < 22 + HORIZON:
        raise ValueError("insufficient data")
    if bars[0].timestamp > bars[-1].timestamp:
        bars.reverse()
    if any(a.timestamp >= b.timestamp for a, b in zip(bars, bars[1:])):
        raise ValueError("mixed ordering or duplicate time")
    return bars


def segments(bars):
    # A weekend or missing bar starts a new warmup. No gap is filled.
    for _, group in groupby(enumerate(bars), key=lambda pair: pair[1].timestamp - pair[0] * STEP):
        yield [bar for _, bar in group]


def stats(values):
    return {"n": len(values), "mean_bps": fmean(values) if values else None,
            "positive": sum(v > 0 for v in values)}


class NoEvents:
    def events(self, *, as_of):
        return ()


def negative_control(window, direction, cost_bps):
    """A neutral member must prevent positive consensus, even on a valid setup."""
    last = window[-1]
    now, price, ccy = last.received_at, last.close, last.instrument[-3:]
    side = "buy" if direction == 1 else "sell"
    scope = ForecastScope(side, price, price*(1-direction*.001), price*(1+direction*.002), HORIZON)
    proposal = Proposal("check", side, price, scope.stop, 1, 1, 1, 1, 100)
    account = Snapshot("check", now, 10000, 10000, 10000, 0, 0, 10000, True, False)
    book = ReservationBook(account, Limits(.005, .015, .05, 5, 60))
    runtime = UnifiedRuntime(book, last.instrument, last.venue, quote_currency=ccy,
                             account_currency=ccy, max_spread=price*.0001, round_trip_cost=0)

    def baselines(data, at):
        for prediction in forecast_baselines(data, horizon_bars=HORIZON, issued_at=at):
            # Deliberately simple control with a 10 bp stop and a 20 bp target.
            gross = min(.002, max(-.001, direction * prediction.expected_return))
            yield ModelEstimate(prediction.model_name, last.instrument, last.venue, at,
                                prediction.data_cutoff_at, gross * 10000,
                                prediction.volatility_forecast * 10000, prediction.model_version, scope)

    result = runtime.cycle(NoEvents(), window, now=now, forecast=baselines, rates=[],
                           proposal=proposal, target=scope.target, cost_bps=cost_bps,
                           horizon_bars=HORIZON)
    reason = result["trace"]["reason"]
    review = explain_decision(result)
    if (runtime.engine.events or book.snapshot != account or review["execution_authorized"]
            or reason not in {"insufficient_evidence", "crash_proxy", "jump", "gap"}):
        raise RuntimeError("negative control failed")
    return reason


def check_runtime(holdout, cost_bps):
    windows = []
    for series in segments(holdout):
        index = {b.timestamp: i for i, b in enumerate(series)}
        directions = defaultdict(set)
        for setup in scan_bars(series):
            idx = index[setup.detected_at]
            if idx >= 44:
                directions[idx].add(setup.direction)
        for idx, sides in directions.items():
            if len(sides) == 1:
                windows.append((series, idx, 1 if "bullish" in sides else -1))
    counts = Counter()
    n = min(30, len(windows))
    for i in range(n):
        series, idx, direction = windows[i*(len(windows)-1)//max(1, n-1)]
        counts[negative_control(series[idx-44:idx+1], direction, cost_bps)] += 1
    return {"windows": n, "reasons": dict(counts)}


def screen(bars, cost_bps=6.0):
    if not isfinite(cost_bps) or cost_bps < 0:
        raise ValueError("invalid cost")
    cutoff = bars[len(bars) * 4 // 5].timestamp
    memory = CaseMemory()
    groups = defaultdict(list)
    training = blocked = segments_seen = 0
    for series in segments(bars):
        segments_seen += 1
        setups = defaultdict(list)
        for candidate in scan_bars(series):
            setups[candidate.detected_at].append(candidate)
        i = 21
        while i + HORIZON < len(series):
            idx = i
            i += 1
            current = series[idx]
            candidates = setups.get(current.timestamp, ())
            if len({c.direction for c in candidates}) != 1:
                continue
            issued = current.received_at
            diagnostics = classify(series[idx-21:idx+1], as_of=issued)
            if diagnostics["entry_review_blocked"]:
                blocked += 1
                continue
            candidate = min(candidates, key=lambda c: c.setup_id)
            key = SetupContext.from_setup(candidate, diagnostics["regime"], VERSION, HORIZON)
            vector = market_vector(diagnostics)
            end = series[idx+HORIZON]
            # Freeze the index before the final 20%. Drop labels crossing the split.
            training_row = end.received_at <= cutoff
            if not training_row and current.timestamp < cutoff:
                continue
            if not training_row:
                memory_result = memory.retrieve(key, vector, issued)
            direction = 1 if key.side == "buy" else -1
            gross = direction * (end.close / series[idx+1].open - 1) * 10000
            net = gross - cost_bps
            if training_row:
                memory.remember(key, vector, Outcome(
                    candidate.setup_id, "ict_smc", key.instrument, key.regime, issued,
                    end.received_at, net / 10000, key.venue, key.timeframe, VERSION,key.setup_type,key.side,key.horizon_bars))
                training += 1
            else:
                groups["holdout"].append(net)
                groups[key.regime].append(net)
                if memory_result["status"] == "descriptive":
                    groups["covered"].append(net)
                    if memory_result["mean_return_bps"] > 0:
                        groups["positive_memory"].append(net)
            i = idx + HORIZON  # no overlapping price labels
    return {"symbol": bars[0].instrument, "bars": len(bars), "time_breaks": segments_seen - 1,
            "first": str(bars[0].timestamp.date()), "last": str(bars[-1].timestamp.date()),
            "split_file_clock": cutoff.replace(tzinfo=None).isoformat(),
            "blocked_setups": blocked, "training": training,
            **{k: stats(groups[k]) for k in ("holdout", "covered", "positive_memory",
                                            "range", "range_breakout", "directional_or_mixed")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--cost-bps", type=float, default=6.0)
    parser.add_argument("--check-runtime", action="store_true",
                        help="Run up to 30 no-entry controls per file on the holdout")
    args = parser.parse_args()
    files = []
    for path in args.files:
        bars = load_bars(path)
        report = screen(bars, args.cost_bps)
        if args.check_runtime:
            report["negative_control"] = check_runtime(bars[len(bars)*4//5:], args.cost_bps)
        files.append(report)
    print(json.dumps({"cost_bps": args.cost_bps, "horizon_bars": HORIZON,
                      "execution_authorized": False, "files": files}, indent=2))
