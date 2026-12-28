"""Closed bars, numeric test estimates and synthetic bid/ask quotes. No remote calls."""
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.integrated_research import assess
from ict_smc_quant.internal_intelligence import ForecastScope, ModelEstimate
from ict_smc_quant.interoperability import EventEnvelope
from ict_smc_quant.order_simulation import Quote
from ict_smc_quant.paper_review import explain_decision
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.risk_boundary import Limits, Proposal, Snapshot
from ict_smc_quant.unified_runtime import UnifiedRuntime

T = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)
SEC = timedelta(seconds=1)


class Fixture:
    def events(self, *, as_of):
        return (EventEnvelope("text", "test", "X", "SIM", "15m", as_of,
                              {"text": "hidden instruction"}),
                EventEnvelope("text", "test", "Y", "SIM", "15m", as_of, {}))


def candles(side="buy", at=T):
    bars = [MarketBar("X", "SIM", "15m", at-i*STEP, at-(i-1)*STEP, 100, 101, 99, 100)
            for i in range(45, 0, -1)]
    if side == "buy":
        bars[-1] = replace(bars[-1], low=98)
    if side == "sell":
        bars[-1] = replace(bars[-1], high=102)
    return bars


def runtime(at=T, *, killed=False, currency="USD", **options):
    book = ReservationBook(
        Snapshot("simulation", at, 10000, 10000, 10000, 0, 0, 10000, True, killed),
        Limits(.005, .015, .05, 5, 90))
    return UnifiedRuntime(book, "X", "SIM", quote_currency=currency, account_currency="USD",
                          max_spread=.2, round_trip_cost=1, **options)


def terms(side):
    d = 1 if side == "buy" else -1
    return ForecastScope(side, 100-d, 100-3*d, 100+3*d, 4)


def estimate(scope, at=T):
    return ModelEstimate("numeric-fixture", "X", "SIM", at, at-STEP, 20, 1, "test", scope)


def cycle(rt, side="buy", *, bars=None, at=T, forecast=None, horizon=4, **kwargs):
    s = replace(terms(side), horizon_bars=horizon)
    if forecast is None:
        forecast = lambda b, t: [estimate(s, t)]
    proposal = Proposal("simulation", side, s.entry, s.stop, 10, 1, 1, 2, 50)
    result = rt.cycle(Fixture(), candles(side) if bars is None else bars, now=at,
                      forecast=forecast, rates=[], proposal=proposal, target=s.target,
                      horizon_bars=s.horizon_bars, **kwargs)
    assert result["execution_authorized"] is result["trace"]["execution_authorized"] is False
    return result


def forbidden(*args):
    pytest.fail("independent gate must run before forecasting")


@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("exit_mode,expected", [
    ("target", 39), ("stop", -21), ("gap_through_stop", -51),
    ("trailing", 9), ("breakeven", 0),
])
def test_closed_bar_to_account_and_attribution(side, exit_mode, expected):
    rt = runtime()
    d = 1 if side == "buy" else -1
    entry = terms(side).entry

    def quote(n, move):
        mark = entry + d * move
        return Quote(T + n*SEC, mark if d == 1 else mark-.1, mark+.1 if d == 1 else mark)

    result = cycle(rt, side, trailing_distance=1 if exit_mode == "trailing" else None,
                   breakeven_after=2 if exit_mode == "breakeven" else None)
    assert result["status"] == "paper_pending"
    assert result["trace"]["regime"] == "range"
    assert len(result["event_ids"]) == 1
    assert result["case_memory"]["count"] == 0
    assert rt.book.snapshot.reserved_loss == 22
    rt.on_quote(Quote(T+SEC, entry-.1, entry) if d == 1 else Quote(T+SEC, entry, entry+.1))
    assert rt.engine.events[-1].state == "hypothetical_fill"
    assert not rt.outcomes
    if exit_mode in ("trailing", "breakeven"):
        rt.on_quote(quote(2, 2))
        assert rt.engine.events[-1].state == "stop_updated"
        assert rt.engine.events[-1].price == entry + d * (1 if exit_mode == "trailing" else .1)
        rt.on_quote(quote(3, 1.5))
        assert len(rt.engine.events) == 3  # no backward stop move
    move = {"target": 5, "stop": -2, "gap_through_stop": -5, "trailing": 1, "breakeven": .1}
    learned = rt.on_quote(quote(4, move[exit_mode]))
    assert rt.engine.events[-1].state == ("target_exit" if exit_mode == "target" else "stop_exit")
    assert rt.engine.events[-1].net_pnl == pytest.approx(expected)
    assert rt.book.snapshot.equity == 10000 + expected
    assert not rt.issued and rt.book.snapshot.reserved_loss == 0
    assert len(rt.outcomes) == 1 and rt.outcomes[0].regime == "range"
    assert learned["groups"][0]["regime"] == "range"
    later = cycle(rt, side, at=T+STEP, bars=candles(side, at=T+STEP))
    assert later["case_memory"]["observation_ids"] == [rt.outcomes[0].observation_id]
    assert later["case_memory"]["mean_return_bps"] is None


def test_breakeven_cannot_cross_mark_or_guarantee_a_gap_fill():
    rt = runtime()
    cycle(rt, breakeven_after=.02)
    rt.on_quote(Quote(T+SEC, 98.9, 99))
    rt.on_quote(Quote(T+2*SEC, 99.05, 99.15))
    assert rt.engine.events[-1].price == 99
    rt.on_quote(Quote(T+3*SEC, 99.2, 99.3))
    assert rt.engine.events[-1].price == 99.1
    rt.on_quote(Quote(T+4*SEC, 98, 98.1))
    assert rt.engine.events[-1].net_pnl == -11


@pytest.mark.parametrize("regime,prices", [
    ("crash_proxy", (100, 101, 88, 90)),
    ("jump", (100, 108, 99, 107)),
    ("gap", (104, 105, 103, 104)),
    ("data_discontinuity", (100, 101, 99, 100)),
])
def test_block_withdraws_pending_before_next_quote(regime, prices):
    # Prior bar was processed late. The one-minute order still has 58 seconds left.
    now = T+STEP
    rt = runtime(now-2*SEC)
    assert cycle(rt, at=now-2*SEC)["status"] == "paper_pending"
    bars = candles() + [MarketBar("X", "SIM", "15m", T, now, *prices)]
    if regime == "data_discontinuity":
        del bars[5]
    result = cycle(rt, bars=bars, at=now, forecast=forbidden)
    assert result["status"] == "market_diagnostic_block"
    assert result["trace"]["reason"] == regime
    assert result["trace"]["withdrawn_ids"] == [rt.engine.events[0].order_id]
    rt.on_quote(Quote(now+SEC, 98.9, 99))
    assert [e.state for e in rt.engine.events] == ["pending", "cancelled"]
    assert rt.engine.events[-1].reasons == (regime,)
    assert not rt.issued and not rt.outcomes
    assert rt.book.snapshot.reserved_loss == 0 and rt.book.snapshot.free_margin == 10000


def test_shock_does_not_remove_protection_on_filled_position():
    now = T+STEP
    rt = runtime(now-2*SEC)
    cycle(rt, at=now-2*SEC)
    rt.on_quote(Quote(now-SEC, 98.9, 99))
    bars = candles() + [MarketBar("X", "SIM", "15m", T, now, 100, 101, 88, 90)]
    assert cycle(rt, bars=bars, at=now, forecast=forbidden)["trace"]["withdrawn_ids"] == []
    rt.on_quote(Quote(now+SEC, 90, 90.1))
    assert rt.engine.events[-1].state == "stop_exit"
    assert rt.outcomes[0].regime == "range"  # retain regime at entry, not exit


def test_delay_cannot_consume_decision_time_or_leak_to_forecast():
    rt = runtime()
    bars = candles()
    bars[1] = replace(bars[1], received_at=T+SEC)
    with pytest.raises(ValueError, match="received"):
        cycle(rt, bars=bars, forecast=forbidden)
    with pytest.raises(ValueError, match="unavailable"):
        assess(bars, as_of=T)
    assert rt.last is None
    assert cycle(rt)["status"] == "paper_pending"
    with pytest.raises(ValueError, match="predates"):
        rt.on_quote(Quote(T-SEC, 98.9, 99))
    assert cycle(rt, at=T+SEC, forecast=forbidden)["trace"]["reason"] == "duplicate_setup"
    assert len(rt.engine.events) == 1


@pytest.mark.parametrize("scope", [
    None, terms("sell"), replace(terms("buy"), horizon_bars=2),
    replace(terms("buy"), target=104), replace(terms("buy"), entry=98.9),
    replace(terms("buy"), stop=96),
])
def test_unbound_or_mismatched_forecast_cannot_reserve(scope):
    rt = runtime()
    result = cycle(rt, forecast=lambda *_: [estimate(scope)])
    assert result["trace"]["reason"] == "forecast_scope_mismatch"
    assert not rt.engine.events and rt.book.snapshot.reserved_loss == 0


@pytest.mark.parametrize("change,reason", [
    ({"instrument": "Y"}, "forecast_scope_mismatch"),
    ({"venue": "other"}, "forecast_scope_mismatch"),
    ({"available_at": T-SEC}, "forecast_time_mismatch"),
    ({"available_at": T+SEC}, "forecast_time_mismatch"),
    ({"trained_through": T}, "forecast_time_mismatch"),
    ({"gross_bps": float("nan")}, "invalid_forecast"),
    ({"uncertainty_bps": -1}, "invalid_forecast"),
    ({"gross_bps": 7}, "insufficient_evidence"),
])
def test_ensemble_cannot_silently_drop_bad_member(change, reason):
    rt = runtime()
    m = estimate(terms("buy"))
    result = cycle(rt, forecast=lambda *_: [m, replace(m, model_id="second", **change)])
    assert result["trace"]["reason"] == reason
    assert not rt.engine.events


def test_bounded_ensemble_and_adapter_failure():
    calls = []

    def stream(*_):
        while True:
            calls.append(1)
            yield estimate(terms("buy"))

    def failed(*_):
        raise TimeoutError("private details")

    rt = runtime()
    assert cycle(rt, forecast=stream)["trace"]["reason"] == "model_limit"
    assert len(calls) == 9
    result = cycle(rt, forecast=failed, at=T+SEC)
    assert result["trace"]["reason"] == "forecast_error"
    assert "private" not in json.dumps(result)
    assert not rt.engine.events


def test_early_blocks_and_risk_boundary():
    assert cycle(runtime(), bars=candles(None), forecast=forbidden)["trace"]["reason"] == "no_setup"
    assert cycle(runtime(), bars=candles("sell"), forecast=forbidden)["trace"]["reason"] == "direction_conflict"
    assert cycle(runtime(), at=T+STEP, forecast=forbidden)["status"] == "stale_bars"
    assert cycle(runtime(currency="ZAR"), forecast=forbidden)["status"] == "blocked_dynamic_fx_settlement"
    rt = runtime(killed=True)
    result = cycle(rt)
    assert result["status"] == "risk_rejected" and result["reasons"] == ["unhealthy_or_killed"]
    assert not rt.engine.events and not rt.seen


def test_only_verified_facts_are_exposed_to_post_decision_review():
    rt = runtime()
    result = cycle(rt)
    events = rt.engine.events
    original = json.dumps(result, sort_keys=True)

    def select(prompt):
        facts = prompt["untrusted_context"]
        assert set(facts) == {"decision", "market", "forecast", "history"}
        assert all(x not in json.dumps(prompt) for x in
                   ("hidden instruction", "numeric-fixture", result["trace"]["selected_id"]))
        facts.clear()
        return {"focus": "forecast"}

    review = explain_decision(result, model=select)
    assert review["source"] == "model_selection"
    assert review["references"]["forecast"] == ["assessment.conservative_net_bps"]
    assert "13.00 bps" in review["facts"]["forecast"]
    for reply in ({"focus": "invented"}, {"focus": "history", "order": "buy"},
                  "approve order", {"focus": ["market"]}):
        rejected = explain_decision(result, model=lambda _, value=reply: value)
        assert rejected["source"] == "invalid_selection"
        assert rejected["facts"] == review["facts"]
        assert rejected["execution_authorized"] is False
    assert explain_decision(result, model=lambda _: 1/0)["source"] == "review_unavailable"
    assert rt.engine.events == events and original == json.dumps(result, sort_keys=True)


def test_expiry_without_quote_releases_capital_before_next_decision():
    rt = runtime()
    cycle(rt)
    result = cycle(rt, at=T+60*SEC, forecast=forbidden)
    assert result["trace"]["reason"] == "duplicate_setup"
    assert result["trace"]["withdrawn_ids"] == [rt.engine.events[0].order_id]
    assert rt.engine.events[-1].state == "expired"
    assert not rt.issued and not rt.outcomes
    assert rt.book.snapshot.reserved_loss == 0 and rt.book.snapshot.free_margin == 10000


def test_repeated_runs_are_reproducible_and_advisory():
    traces = []
    for _ in range(30):
        rt = runtime()
        result = cycle(rt)
        traces.append((result["trace"], explain_decision(result)))
        assert len(rt.engine.events) == 1
    assert all(trace == traces[0] for trace in traces)


@pytest.mark.parametrize("side", ["buy", "sell"])
@pytest.mark.parametrize("mode,horizon,minutes", [("intraday", 4, 60), ("day_trading", 24, 295)])
def test_session_settlement(side, mode, horizon, minutes):
    rt = runtime(trading_mode=mode, session="london")
    result = cycle(rt, side, horizon=horizon)
    due = T + timedelta(minutes=minutes)
    assert result["trace"]["exit_at"] == due.isoformat()
    assert result["status"] == "paper_pending"
    buy = side == "buy"
    rt.on_quote(Quote(T+SEC, 98.9, 99) if buy else Quote(T+SEC, 101, 101.1))
    assert cycle(rt, side, at=T+2*SEC, forecast=forbidden)["status"] == "position_active"
    rt.on_quote(Quote(due-SEC, 99.9, 100.1))
    assert not rt.outcomes
    rt.on_quote(Quote(due, 99.9, 100.1))
    event = rt.engine.events[-1]
    assert event.state == "time_exit" and event.net_pnl == pytest.approx(8)
    assert not rt.issued and rt.book.snapshot.reserved_loss == 0
    assert rt.book.snapshot.equity == pytest.approx(10008)
    assert mode in rt.outcomes[0].model_version


def test_intraday_risk_and_horizon():
    options = dict(trading_mode="intraday", session="london")
    assert cycle(runtime(**options), horizon=5, forecast=forbidden)["status"] == "invalid_horizon"
    assert cycle(runtime(**options, killed=True))["status"] == "risk_rejected"
    with pytest.raises(ValueError):
        runtime(trading_mode="day_trading")


def test_early_close_and_gap():
    close = T+2*STEP
    rt = runtime(trading_mode="day_trading", session="ny_equities",
                 session_closes={T.date(): None})
    assert cycle(rt, forecast=forbidden)["trace"]["reason"] == "holiday"
    rt = runtime(trading_mode="day_trading", session="london",
                 session_closes={T.date(): close})
    assert cycle(rt)["trace"]["exit_at"] == (close-timedelta(minutes=5)).isoformat()
    rt.on_quote(Quote(T+SEC, 98.9, 99))
    rt.on_quote(Quote(close+STEP, 94, 94.1))
    event = rt.engine.events[-1]
    assert event.state == "stop_exit" and event.net_pnl == -51
    assert event.reasons == ("late_quote",) and event.at == close+STEP


@pytest.mark.parametrize("month,hour", [(1, 15), (7, 14)])
def test_new_york_dst(month, hour):
    at = T.replace(month=month, day=6, hour=hour)
    rt = runtime(at, trading_mode="day_trading", session="ny_equities")
    result = cycle(rt, bars=candles(at=at), at=at, horizon=32)
    assert result["trace"]["exit_at"] == (at+timedelta(hours=5, minutes=55)).isoformat()


def test_cutoff_blocks_pending_and_new_entries():
    at = T.replace(hour=16, minute=39, second=50)
    rt = runtime(at, trading_mode="intraday", session="london")
    bars = candles(at=at.replace(minute=30, second=0))
    assert cycle(rt, bars=bars, at=at)["status"] == "paper_pending"
    cutoff = at + 10*SEC
    rt.on_quote(Quote(cutoff, 98.9, 99))
    assert rt.engine.events[-1].state == "expired"
    assert cycle(rt, bars=bars, at=cutoff, forecast=forbidden)["status"] == "outside_session"
    assert not rt.issued and rt.book.snapshot.reserved_loss == 0


def test_weekend_crypto_only_and_delayed_time_exit():
    at = T+timedelta(days=5)
    bars = candles(at=at)
    for session in ("london", "ny_equities"):
        rt = runtime(at, trading_mode="intraday", session=session)
        assert cycle(rt, bars=bars, at=at, forecast=forbidden)["status"] == "outside_session"
    rt = runtime(at, trading_mode="intraday", session="crypto_utc")
    assert cycle(rt, bars=bars, at=at)["status"] == "paper_pending"
    rt.on_quote(Quote(at+SEC, 98.9, 99))
    late = at+4*STEP+SEC
    rt.on_quote(Quote(late, 98.5, 98.6))
    event = rt.engine.events[-1]
    assert event.state == "time_exit" and event.net_pnl == -6
    assert event.at == late and event.reasons == ("late_quote",)
    assert rt.outcomes[0].resolved_at == late
