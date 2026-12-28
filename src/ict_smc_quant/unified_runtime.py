"""Single-process paper runtime. No broker or live execution interface."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .strategy_registry import SESSIONS
from decimal import Decimal
from itertools import islice
from math import isfinite

from .case_memory import CaseMemory, SetupContext, market_vector
from .continuous_learning import Outcome, learn
from .contracts import MarketBar
from .currency import convert
from .crt_orb import h4_m15_context
from .directional_intelligence import decide
from .execution_engine import ExecutionEngine, Intent
from .integrated_research import assess
from .internal_intelligence import ForecastScope, ModelEstimate
from .interoperability import ingest
from .mirror_descent import replay
from .regime_shocks import classify
from .scanner import scan_bars

STEP = timedelta(minutes=15)
MAX_MODELS = 8
# Local paper windows. Crypto ends at the next UTC midnight.
_CLOSE_HOURS = {"london": 17, "ny_equities": 16, "crypto_utc": 24}


def _session_bounds(now, session):
    zone, hour, minute = SESSIONS[session]
    local = now.astimezone(ZoneInfo(zone))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight + timedelta(hours=hour, minutes=minute)
    end = midnight + timedelta(hours=_CLOSE_HOURS[session])
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def _forecast_problem(estimates, scope, bar, received, now):
    """All members must describe this plan using information available at decision time."""
    if not estimates:
        return "no_forecast"
    if len(estimates) > MAX_MODELS:
        return "model_limit"
    ids = set()
    for m in estimates:
        if type(m) is not ModelEstimate:
            return "invalid_forecast"
        if (type(m.scope) is not ForecastScope or m.scope != scope or
                (m.instrument, m.venue) != (bar.instrument, bar.venue)):
            return "forecast_scope_mismatch"
        if (not all(type(s) is str and s.strip() for s in (m.model_id, m.version)) or
                m.model_id in ids or
                not all(type(v) in (int, float) and isfinite(v)
                        for v in (m.gross_bps, m.uncertainty_bps)) or m.uncertainty_bps < 0):
            return "invalid_forecast"
        ids.add(m.model_id)
        if (m.available_at.utcoffset() is None or m.trained_through.utcoffset() is None or
                not m.trained_through < m.available_at <= now or
                m.available_at < max(bar.timestamp + STEP, received)):
            return "forecast_time_mismatch"
    return None


def _weights(loss_history, estimates, now):
    rows = list(loss_history)
    ids = [m.model_id for m in estimates]
    if any(t.utcoffset() is None or t >= now or set(losses) != set(ids)
           for t, losses in rows) or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("invalid optimizer history")
    if not rows:
        return {}
    weights = replay([[losses[k] for k in ids] for _, losses in rows])["weights"]
    return dict(zip(ids, weights))


class UnifiedRuntime:
    """One serialized decision and quote stream. Only the risk book may reserve a trade."""

    def __init__(self, book, instrument, venue, *, quote_currency, account_currency,
                 max_spread, round_trip_cost, trading_mode="baseline", session=None, session_closes=None):
        """Opt into intraday or day_trading for session-bounded M15 simulation."""
        if trading_mode == "baseline":
            if session is not None or session_closes is not None:
                raise ValueError("baseline has no session")
        elif trading_mode not in ("intraday", "day_trading") or session not in _CLOSE_HOURS:
            raise ValueError("invalid trading mode or session")
        self._mode, self._session = trading_mode, session
        self._closes = dict(session_closes or {})
        for day, close in self._closes.items():
            if type(day) is not date or (close is not None and
                    (not isinstance(close, datetime) or close.utcoffset() is None)):
                raise ValueError("expected local date and aware close or None")
        self.book = book
        self.instrument, self.venue = instrument, venue
        self.quote_currency, self.account_currency = quote_currency, account_currency
        self.engine = ExecutionEngine(book, instrument, venue, max_spread=max_spread,
                                      round_trip_cost=round_trip_cost)
        self.outcomes = []
        self.issued = {}
        self.seen = set()
        self.last = None
        self._last_quote = None
        self._memory = CaseMemory()

    def cycle(self, adapter, bars, *, now, forecast, rates, proposal, target,
              loss_history=(), cost_bps=6, version="paper-v1", directional_context=None,
              trailing_distance=None, breakeven_after=None, horizon_bars=1, h4_reference=None):
        if (now.utcoffset() != timedelta(0) or (self.last is not None and now <= self.last)
                or (self._last_quote is not None and now < self._last_quote)):
            raise ValueError("nonmonotonic decision clock")
        bars = tuple(bars)
        if not bars or any(not isinstance(b, MarketBar) or
                           (b.instrument, b.venue) != (self.instrument, self.venue) for b in bars):
            raise ValueError("wrong bar series")
        if any(x.timestamp >= y.timestamp for x, y in zip(bars, bars[1:])):
            raise ValueError("nonmonotonic history")
        received = max(x.received_at for x in bars)
        if received > now:
            raise ValueError("bar not yet received")
        shock = classify(bars, as_of=now)
        last = bars[-1]
        result = {"technical": {"regime_shocks": shock}, "execution_authorized": False,
                  "event_ids": [], "weights": {}}
        trace = {"as_of": now.isoformat(), "bar_open": last.timestamp.isoformat(),
                 "regime": shock["regime"], "setup_ids": [], "scan_ran": False, "model_count": 0,
                 "execution_authorized": False}

        def finish(status, reason):
            # Preserve the ordinary technical snapshot on abstentions, without
            # calling a forecast for a missing setup or scoring a rejected estimate.
            if "assessment" not in result and status == "abstain":
                result.update(assess(bars, as_of=now, outcomes=self.outcomes, cost_bps=cost_bps))
            self.last = now
            result.update(status=status, trace=dict(trace, status=status, reason=reason))
            return result

        # Evaluate safety before invoking even a read-only adapter or a model.
        stale = now >= last.timestamp + 2 * STEP
        reason = shock["regime"] if shock["entry_review_blocked"] else None
        if stale:
            reason = "stale_bars"
        removed = self.engine.review_pending(now, block_reason=reason)
        for oid in removed:
            self.issued.pop(oid, None)
        trace["withdrawn_ids"] = list(removed)
        if reason:
            return finish("stale_bars" if stale else "market_diagnostic_block", reason)

        if (not isinstance(version, str) or not version.strip()
                or type(cost_bps) not in (int, float) or not isfinite(cost_bps) or cost_bps < 0):
            raise ValueError("invalid runtime configuration")
        scope = ForecastScope(proposal.side, proposal.entry, proposal.stop, target, horizon_bars)
        trace.update(side=scope.side, horizon_bars=horizon_bars)
        expiry = now + timedelta(minutes=1)
        exit_at = None
        if self._mode != "baseline":
            start, end = _session_bounds(now, self._session)
            day = start.astimezone(ZoneInfo(SESSIONS[self._session][0])).date()
            session_close = self._closes.get(day, end)
            if session_close is None:
                return finish("outside_session", "holiday")
            if session_close != end:
                if (not isinstance(session_close, datetime) or session_close.utcoffset() is None
                        or not start <= session_close <= end):
                    raise ValueError("invalid session close")
                end = session_close.astimezone(timezone.utc)
            flatten = end - timedelta(minutes=5)
            cutoff = flatten - STEP
            trace.update(trading_mode=self._mode, session=self._session,
                         entry_cutoff=cutoff.isoformat(), flatten_at=flatten.isoformat())
            if (now < start or now >= cutoff or last.timestamp < start
                    or (self._session != "crypto_utc" and start.weekday() >= 5)):
                return finish("outside_session", "session_entry_block")
            if self.issued:
                return finish("position_active", "await_settlement")
            if horizon_bars > (4 if self._mode == "intraday" else 96):
                return finish("invalid_horizon", "mode_horizon_exceeded")
            exit_at = min(last.timestamp + (1 + horizon_bars) * STEP, flatten)
            expiry = min(expiry, cutoff, exit_at)
            trace["exit_at"] = exit_at.isoformat()
            version = f"{version}/{self._mode}/{self._session}/{horizon_bars}"
        events = ingest(adapter, as_of=now)
        result["event_ids"] = [e.event_id for e in events
                               if (e.instrument, e.venue) == (self.instrument, self.venue)
                               and e.timeframe.lower() in ("15m", "m15")]
        if h4_reference is not None:
            try:
                result["h4_m15_shadow"] = h4_m15_context(h4_reference, bars, as_of=now)
            except (ValueError, TypeError, AttributeError):
                result["h4_m15_shadow"] = {"qualified": False, "stage": "invalid_input",
                                           "execution_authorized": False}
        # No forecast can invent a setup or resolve opposing scanner signals.
        candidates = [c for c in scan_bars(bars) if c.detected_at == last.timestamp]
        trace["scan_ran"] = True
        trace["setup_ids"] = [c.setup_id for c in candidates]
        if not candidates:
            return finish("abstain", "no_setup")
        if {c.direction for c in candidates} != {"bullish" if scope.side == "buy" else "bearish"}:
            return finish("abstain", "direction_conflict")
        candidate = min(candidates, key=lambda c: c.setup_id)
        oid = candidate.setup_id
        trace.update(selected_id=oid, setup_type=candidate.setup_type)
        if oid in self.seen:
            return finish("abstain", "duplicate_setup")
        if self.quote_currency != self.account_currency:
            return finish("blocked_dynamic_fx_settlement", "dynamic_fx_unavailable")
        fx = float(convert(Decimal(1), self.quote_currency, self.account_currency,
                           rates, now, timedelta(hours=1)))
        key = SetupContext.from_setup(candidate, shock["regime"], version, horizon_bars)
        vector = market_vector(shock)
        result["case_memory"] = self._memory.retrieve(key, vector, now)

        # Trusted local numeric adapter only. An invalid member invalidates the whole ensemble.
        try:
            estimates = list(islice(forecast(bars, now), MAX_MODELS + 1))
        except Exception:
            return finish("abstain", "forecast_error")
        try:
            problem = _forecast_problem(estimates, scope, last, received, now)
        except (TypeError, ValueError, AttributeError, OverflowError):
            problem = "invalid_forecast"
        if problem:
            return finish("abstain", problem)
        trace["model_count"] = len(estimates)
        result["weights"] = _weights(loss_history, estimates, now)
        result.update(assess(bars, as_of=now, estimates=estimates, outcomes=self.outcomes,
                             cost_bps=cost_bps))
        assessment = result["assessment"]
        if assessment["status"] != "review":
            return finish("abstain", "insufficient_evidence")
        if directional_context is not None:
            context = dict(directional_context)
            context["ict_direction"] = 1 if scope.side == "buy" else -1
            result["directional_shadow"] = decide(**context)

        p = replace(proposal, fx_to_account=fx)
        intent = Intent(oid, p, self.instrument, self.venue, version, oid, "limit", target,
                        now, expiry, exit_at=exit_at, trailing_distance=trailing_distance,
                        breakeven_after=breakeven_after)
        equity = self.book.snapshot.equity
        reasons = self.engine.submit(intent, now)
        result["reasons"] = list(reasons)
        if reasons:
            return finish("risk_rejected", "reservation_rejected")
        self.seen.add(oid)
        self.issued[oid] = (now, equity, key, vector)
        return finish("paper_pending", "reserved_in_simulation")

    def on_quote(self, quote):
        if self.last is not None and quote.at < self.last:
            raise ValueError("quote predates decision")
        start = len(self.engine.events)
        self.engine.on_quote(quote, instrument=self.instrument, venue=self.venue)
        self._last_quote = quote.at
        for e in self.engine.events[start:]:
            if e.net_pnl is not None:
                issued, equity, key, vector = self.issued.pop(e.order_id)
                outcome = Outcome(e.order_id, "ict_smc", self.instrument, key.regime, issued,
                                  e.at, e.net_pnl / equity, self.venue, "15m", key.version)
                self._memory.remember(key, vector, outcome)
                self.outcomes.append(outcome)
            elif e.state in ("cancelled", "expired"):
                self.issued.pop(e.order_id, None)
        return learn(self.outcomes, quote.at)
