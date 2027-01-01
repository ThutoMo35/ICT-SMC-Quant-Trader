"""Single-process, shared simulation account. No broker operations."""
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from math import fsum, isfinite
from threading import RLock

from .risk_boundary import Snapshot, evaluate


def _sizing(p):
    units = p.quantity * p.multiplier * p.fx_to_account
    return (abs(p.entry - p.stop) * units + p.cost_and_gap_reserve, p.entry * units)


def _allocate(s, p, sign):
    units = p.quantity * p.multiplier * p.fx_to_account
    loss = abs(p.entry - p.stop) * units + p.cost_and_gap_reserve
    return replace(s, reserved_loss=max(0, s.reserved_loss + sign * loss),
                   gross_notional=max(0, s.gross_notional + sign * p.entry * units),
                   free_margin=s.free_margin - sign * p.required_margin)


class ReservationBook:
    def __init__(self, snapshot, limits, *, account_source=None):
        self._snapshot = snapshot
        self._limits = limits
        self._lock = RLock()
        self._orders = {}
        self._clock = snapshot.observed_at
        self._risk_day = snapshot.observed_at.date()
        self._account_source = account_source
        self._reconciling = False
        self._marks = {}
        self._fill_costs = {}
        self._marked_peak = snapshot.peak_equity
        # An already-losing initial snapshot without a restored history cannot
        # establish a safe post-loss sizing ceiling. Fail closed for new risk.
        self._loss_history_missing = snapshot.equity < snapshot.daily_start_equity
        self._loss_ceiling = None
        self._series_ceiling = {}
        self._series = {}

    def reconcile(self, now):
        """Renew freshness only from the configured replay account source."""
        if self._account_source is None:
            raise RuntimeError("no account source configured")
        with self._lock:
            if self._reconciling:
                raise RuntimeError("account renewal in progress")
            self._reconciling = True
        try:
            observed = self._account_source()
            with self._lock:
                current = self._snapshot
                if (type(observed) is not Snapshot or observed.account != current.account
                        or observed.observed_at.utcoffset() != timedelta(0)
                        or now.utcoffset() != timedelta(0) or now < self._clock
                        or not current.observed_at < observed.observed_at <= now
                        or observed.observed_at < self._clock
                        or (now - observed.observed_at).total_seconds() > self._limits.max_age_seconds
                        or observed.healthy is not True or observed.kill_switch is not False
                        or replace(observed, observed_at=current.observed_at) != current):
                    raise ValueError("account snapshot failed reconciliation")
                self._advance(now)
                self._snapshot = replace(current, observed_at=observed.observed_at)
        except Exception:
            self.halt()
            raise
        finally:
            with self._lock:
                self._reconciling = False

    def rollover_day(self, observed, now):
        """Establish a new UTC day from trusted, exactly reconciled FLAT simulator state.

        A fresh timestamp alone is not boundary equity. No guessed/skipped day,
        open marks, pending exposure, cash adjustment, halted or unknown history
        can be rolled over by this limited simulation-only operation.
        """
        with self._lock:
            current = self._snapshot
            if (not isinstance(now, datetime) or now.utcoffset()!=timedelta(0)
                    or any((now.hour, now.minute, now.second, now.microsecond))
                    or now.date()!=self._risk_day+timedelta(days=1)
                    or now<=self._clock or now<=current.observed_at
                    or type(observed) is not Snapshot
                    or not isinstance(observed.observed_at,datetime)
                    or observed.observed_at.utcoffset()!=timedelta(0)
                    or observed.observed_at!=now
                    or observed.healthy is not True or observed.kill_switch is not False
                    or current.healthy is not True or current.kill_switch is not False
                    or replace(observed,observed_at=current.observed_at)!=current
                    or self._reconciling or self._loss_history_missing
                    or self._marks or any(state in ("pending","filled") for _,state in self._orders.values())
                    or current.reserved_loss!=0 or current.gross_notional!=0
                    or current.free_margin!=current.equity):
                raise ValueError("unverified or non-flat simulation day boundary")
            # Python equality alone allows bool/int aliasing; validate both
            # numeric snapshots before changing the baseline.
            for state in (current, observed):
                values=(state.equity,state.daily_start_equity,state.peak_equity,
                        state.reserved_loss,state.gross_notional,state.free_margin)
                if any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in values):
                    raise ValueError("invalid simulation boundary equity")
                if min(state.equity,state.daily_start_equity,state.peak_equity)<=0:
                    raise ValueError("invalid simulation boundary baseline")
            if type(self._marked_peak) not in (int,float) or not isfinite(self._marked_peak):
                raise ValueError("invalid lifetime mark")
            previous=self._risk_day
            # Keep all lifecycle, sizing ceilings, risk limits and lifetime
            # high-water evidence. Only daily equity baseline changes.
            peak=max(current.peak_equity,self._marked_peak,current.equity)
            self._snapshot=replace(current,observed_at=now,
                                   daily_start_equity=current.equity,peak_equity=peak)
            self._advance(now)
            self._risk_day=now.date()
            return {"previous_day":previous.isoformat(),"risk_day_utc":self._risk_day.isoformat(),
                    "daily_start_equity":current.equity}

    def _marked(self, base):
        # The cash ledger already reserves the original stop and cost buffer.
        # Translate that budget to the current mark without charging P&L twice.
        pnl = fsum(item[1] for item in self._marks.values())
        gross_delta = fsum(item[2] for item in self._marks.values())
        equity = base.equity + pnl
        return replace(base, equity=equity,
                       peak_equity=max(base.peak_equity, self._marked_peak, equity),
                       free_margin=base.free_margin + min(0.0, pnl),
                       gross_notional=max(0.0, base.gross_notional + gross_delta),
                       reserved_loss=max(0.0, base.reserved_loss + pnl))

    @property
    def marked_snapshot(self):
        with self._lock:
            return self._marked(self._snapshot)

    def mark(self, order_id, now, price, cost):
        with self._lock:
            p = self._require(order_id, "filled")
            _, entry_cost = self._fill_costs[order_id]
            units = p.quantity * p.multiplier * p.fx_to_account
            delta = (price - p.entry) * units
            net = (delta if p.side == "buy" else -delta) - cost
            if not (isfinite(price) and price > 0 and isfinite(net)
                    and entry_cost <= cost <= p.cost_and_gap_reserve
                    and (price > p.stop if p.side == "buy" else price < p.stop)):
                self.halt()
                raise ValueError("invalid open position mark")
            self._advance(now)
            self._marks[order_id] = (now, net, delta)

    def _authorize(self, proposal, base, now, series=None):
        if self._reconciling:
            return ("account_renewal_pending",)
        if now.date()!=self._risk_day:
            return ("day_baseline_unverified",)
        if any((now - mark[0]).total_seconds() > self._limits.max_age_seconds
               for mark in self._marks.values()):
            return ("stale_position_mark",)
        reasons = evaluate(proposal, self._marked(base), self._limits, now, mode="simulation")
        if reasons:
            return reasons
        if self._loss_history_missing:
            return ("post_loss_history_required",)
        if self._loss_ceiling is not None:
            risk, notional = _sizing(proposal)
            if (risk > self._loss_ceiling[0] or notional > self._loss_ceiling[1]
                    or proposal.quantity > self._series_ceiling.get(series, float("inf"))):
                return ("post_loss_size_increase",)
            # Without series identity, quantity cannot be compared safely.
            if (series is None and any(k is not None for k in self._series_ceiling)) or (series is not None and None in self._series_ceiling):
                return ("post_loss_series_required",)
        return ()


    def _advance(self, now):
        if now.utcoffset() != timedelta(0) or now < self._clock:
            raise ValueError("account events must be chronological UTC")
        self._clock = now

    @contextmanager
    def quote_batch(self, now):
        """Serialize each quote's exits and entries against account operations."""
        with self._lock:
            self._advance(now)
            try:
                yield
                self._marked_peak = self._marked(self._snapshot).peak_equity
            except Exception:
                self.halt()
                raise

    def halt(self):
        """Latch an account-wide halt. Protective exits remain available."""
        with self._lock:
            self._snapshot = replace(self._snapshot, kill_switch=True)

    def reserve(self, order_id, proposal, now, *, series=None):
        with self._lock:
            if series is not None and (not isinstance(series, tuple) or len(series) != 2
                    or not all(isinstance(x, str) and x.strip() for x in series)):
                return ("invalid_series",)
            if not isinstance(order_id, str) or not order_id.strip():
                return ("invalid_id",)
            if order_id in self._orders:
                return ("duplicate_order",)
            if now.utcoffset() != timedelta(0) or now < self._clock:
                return ("invalid_clock",)
            reasons = self._authorize(proposal, self._snapshot, now, series)
            if reasons:
                return reasons
            self._advance(now)
            self._snapshot = _allocate(self._snapshot, proposal, 1)
            self._orders[order_id] = (proposal, "pending")
            self._series[order_id] = series
            return ()

    def _require(self, order_id, expected):
        proposal, state = self._orders[order_id]
        if state != expected:
            raise ValueError("invalid transition")
        return proposal

    def transition(self, order_id, state):
        with self._lock:
            p = self._require(order_id, "pending")
            if state not in ("cancelled", "expired"):
                raise ValueError("use fill with a timestamp and execution price")
            self._snapshot = _allocate(self._snapshot, p, -1)
            self._orders[order_id] = (p, state)

    def fill(self, order_id, now, price, *, entry_cost=0.0):
        """Reprice and reauthorize atomically, excluding only this reservation."""
        with self._lock:
            p = self._require(order_id, "pending")
            if type(entry_cost) not in (int, float) or not isfinite(entry_cost) or entry_cost < 0:
                raise ValueError("invalid entry cost")
            self._advance(now)
            base = _allocate(self._snapshot, p, -1)
            # The buffer already covers costs up to its amount. Hold any
            # overrun as well, but charge actual fees only at settlement.
            actual = replace(p, entry=price,
                             cost_and_gap_reserve=max(p.cost_and_gap_reserve, entry_cost),
                             required_margin=p.required_margin * max(1.0, price / p.entry))
            # A paid fee consumes margin now. After acceptance the open mark
            # carries that debit until settlement replaces it with realized P&L.
            check = replace(actual, required_margin=actual.required_margin + entry_cost) if entry_cost else actual
            reasons = self._authorize(check, base, now, self._series[order_id])
            if reasons:
                self._snapshot = base
                self._orders[order_id] = (p, "cancelled")
                return reasons
            self._snapshot = _allocate(base, actual, 1)
            self._orders[order_id] = (actual, "filled")
            self._fill_costs[order_id] = (p.cost_and_gap_reserve, entry_cost)
            self._marks[order_id] = (now, -entry_cost, 0.0)
            return ()

    def settle(self, order_id, now, price, cost=0.0):
        """Realize the full exit once. Total cost includes any observed entry fee."""
        with self._lock:
            p = self._require(order_id, "filled")
            budget, entry_cost = self._fill_costs[order_id]
            if not (isfinite(price) and price > 0 and isfinite(cost) and cost >= entry_cost):
                raise ValueError("invalid settlement")
            direction = 1 if p.side == "buy" else -1
            net = direction * (price - p.entry) * (p.quantity * p.multiplier * p.fx_to_account) - cost
            base = _allocate(self._snapshot, p, -1)
            equity = base.equity + net
            margin = base.free_margin + net
            if not all(map(isfinite, (net, equity, margin))):
                self.halt()
                raise ValueError("settlement overflow")
            self._advance(now)
            self._snapshot = replace(base, equity=equity, free_margin=margin,
                                     peak_equity=max(base.peak_equity, equity),
                                     healthy=base.healthy and equity > 0 and margin >= 0)
            del self._marks[order_id]
            del self._fill_costs[order_id]
            self._orders[order_id] = (p, "closed")
            if net < 0:
                # A fee overrun cannot increase the next trade's sizing ceiling.
                risk, notional = _sizing(replace(p, cost_and_gap_reserve=budget))
                previous = self._loss_ceiling or (risk, notional)
                self._loss_ceiling = (min(previous[0], risk), min(previous[1], notional))
                key = self._series[order_id]
                self._series_ceiling[key] = min(self._series_ceiling.get(key, p.quantity), p.quantity)
            return net

    @property
    def snapshot(self):
        with self._lock:
            return self._snapshot
