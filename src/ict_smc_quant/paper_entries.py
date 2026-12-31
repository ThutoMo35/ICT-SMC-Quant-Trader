"""Observed simulator entries, including terminal nonfills. No broker interface."""
from collections import Counter
from datetime import timedelta
import json
from math import isfinite
from statistics import mean, median

from . import paper_attribution as paper
from .order_simulation import Quote, liquidation_price, spread_exceeds

FILL = "hypothetical_fill"
_WITHDRAWALS = {
    "stale_bars", "crash_proxy", "jump", "gap", "data_discontinuity", "warmup",
    "unresolved_volatility", "crosscheck_unqualified", "footprint_unqualified",
    "precision_entry_unqualified", "macro_calendar_unqualified", "weekday_not_validated",
    "strategy_rule_unqualified", "top_down_not_aligned", "pd_array_unqualified",
    "invalid_entry_zone", "session_affinity_unqualified", "spread_forecast_unqualified",
}
_RISK_REJECTIONS = {
    "account_renewal_pending", "day_baseline_unverified", "stale_position_mark",
    "post_loss_history_required", "post_loss_size_increase", "post_loss_series_required",
    "account_mismatch", "unhealthy_or_killed", "invalid_clock", "invalid_numeric",
    "invalid_bounds", "stale_snapshot", "invalid_stop", "invalid_exposure", "overflow",
    "trade_risk", "daily_loss", "drawdown", "leverage", "margin",
}


def make(decision, event, quote=None):
    """The parent digest binds the proposal, scope, clock and risk policy."""
    if event.order_id != decision["setup_id"] or (quote is not None and quote.at != event.at):
        raise ValueError("unmatched simulator entry")
    receipt = json.loads(paper.seal(dict(
        schema="paper-entry-v1", kind="paper_entry", decision_receipt_id=decision["receipt_id"],
        state=event.state, at=event.at, reasons=event.reasons, price=event.price,
        entry_risk_cash=event.entry_risk_cash, bid=None if quote is None else quote.bid,
        ask=None if quote is None else quote.ask, actual_broker_fill_verified=False,
        execution_authorized=False)))
    verify(receipt, decision)
    return receipt


def verify(receipt, decision):
    """Recheck the observed limit, quote, expiry and repriced cash risk."""
    try:
        raw = paper.canonical(receipt)
        body = dict(receipt)
        key = body.pop("receipt_id")
        if (set(body) != {"schema", "kind", "decision_receipt_id", "state", "at", "reasons",
                          "price", "entry_risk_cash", "bid", "ask", "actual_broker_fill_verified",
                          "execution_authorized"}
                or body["schema"] != "paper-entry-v1" or body["kind"] != "paper_entry"
                or body["execution_authorized"] is not False or body["actual_broker_fill_verified"] is not False
                or body["decision_receipt_id"] != decision["receipt_id"] or paper.digest(body) != key):
            raise ValueError("invalid paper entry integrity")
        policy = decision["policy"]
        ttl = policy["limit_lifetime_seconds"]
        if type(ttl) is not int or ttl != paper.LIMIT_LIFETIME_SECONDS:
            raise ValueError("unbound entry lifetime")
        at, issued = paper._time(body["at"]), paper._time(decision["issued_at"])
        state, reasons = body["state"], body["reasons"]
        if (at < issued or type(reasons) is not list or len(reasons) != len(set(reasons))
                or state not in (FILL, "cancelled", "expired")):
            raise ValueError("invalid paper entry event")
        if state != FILL and (body["price"] is not None or body["entry_risk_cash"] is not None):
            raise ValueError("unfilled order has fill terms")
        quote = None
        if body["bid"] is not None or body["ask"] is not None:
            quote = Quote(at, paper._number(body["bid"], positive=True),
                          paper._number(body["ask"], positive=True))
        if at >= issued + timedelta(seconds=ttl):
            if state != "expired" or reasons != ["expiry"]:
                raise ValueError("entry beyond expiry")
        elif at == issued:
            if quote or state != "cancelled" or reasons != ["paper_cycle_persistence_failed"]:
                raise ValueError("invalid submission rollback")
        elif quote is None:
            if state != "cancelled" or len(reasons) != 1 or reasons[0] not in _WITHDRAWALS:
                raise ValueError("invalid strategy withdrawal")
        else:
            _verify_quote(body, decision, quote)
        return raw
    except (KeyError, TypeError, AttributeError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError("invalid paper entry receipt") from exc


def _verify_quote(event, decision, quote):
    p = decision["proposal"]
    buy = p["side"] == "buy"
    target, stop = decision["target"], p["stop"]
    mark = liquidation_price(p["side"], quote.bid, quote.ask)
    if not (stop < mark < target if buy else target < mark < stop):
        if event["state"] != "cancelled" or event["reasons"] != ["invalidated"]:
            raise ValueError("quote invalidated entry")
        return
    units = paper._number(p["quantity"] * p["multiplier"] * p["fx_to_account"], positive=True)
    cap = decision["policy"]["max_spread"]
    if cap is None:
        cap = p["cost_and_gap_reserve"] / units
    price = quote.ask if buy else quote.bid
    if spread_exceeds(quote, cap) or (price > p["entry"] if buy else price < p["entry"]):
        raise ValueError("limit still pending")
    if event["state"] == "cancelled":
        if not event["reasons"] or not set(event["reasons"]) <= _RISK_REJECTIONS:
            raise ValueError("invalid fill rejection")
        return
    risk = abs(price - stop) * units + p["cost_and_gap_reserve"]
    if (event["state"] != FILL or event["reasons"]
            or paper._number(event["price"], positive=True) != price
            or paper._number(event["entry_risk_cash"], positive=True) != risk):
        raise ValueError("inconsistent paper fill")


def reconcile(decision, entry, outcome):
    """A settlement requires the same fill. Pre-upgrade evidence remains readable."""
    if "limit_lifetime_seconds" not in decision["policy"] and entry is None:
        return
    if (entry is None or entry["state"] != FILL or entry["at"] != outcome["simulated_fill_at"]
            or entry["price"] != outcome["simulated_entry_price"]
            or entry["entry_risk_cash"] != outcome["entry_risk_cash"]):
        raise ValueError("paper outcome requires matching entry evidence")


def summarize(rows, outcomes):
    """Report complete fill rates only. A missing event does not establish a miss."""
    reasons = Counter()
    delays, improvements, spreads = [], [], []
    unknown = 0
    for issued, side, requested, entry, outcome in rows:
        if entry is not None and entry["state"] != FILL:
            # A governor may supply several reasons. Count the first once per order.
            reasons[entry["reasons"][0]] += 1
            continue
        if entry is None and outcome is None:
            unknown += 1
            continue
        at = entry["at"] if entry else outcome["simulated_fill_at"]
        price = entry["price"] if entry else outcome["simulated_entry_price"]
        direction = 1 if side == "buy" else -1
        delays.append((paper._time(at) - paper._time(issued)).total_seconds())
        improvements.append(direction * (requested - price) / requested * 10000)
        if entry:
            spreads.append((entry["ask"] - entry["bid"]) / price * 10000)
    filled = len(delays)
    result = dict(filled_count=filled, unsettled_fill_count=filled-len(outcomes), unknown_count=unknown,
                  expired_count=reasons["expiry"], cancelled_count=sum(reasons.values())-reasons["expiry"],
                  nonfill_reasons=dict(sorted(reasons.items())), fill_rate=None if unknown else filled/len(rows),
                  median_fill_delay_seconds=median(delays) if filled else None,
                  mean_entry_improvement_bps=mean(improvements) if filled else None,
                  mean_fill_spread_bps=mean(spreads) if filled and len(spreads)==filled else None,
                  mean_realized_r=mean(o["net_pnl"]/o["entry_risk_cash"] for o in outcomes) if outcomes else None,
                  max_favorable_excursion_r=max((o["favorable_excursion_r"] for o in outcomes), default=None),
                  max_adverse_excursion_r=max((o["adverse_excursion_r"] for o in outcomes), default=None))
    if any(isinstance(v, float) and not isfinite(v) for v in result.values()):
        raise ValueError("non-finite entry summary")
    return result
