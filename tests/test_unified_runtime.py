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


def runtime(at=T, *, killed=False, currency="USD"):
    book = ReservationBook(
        Snapshot("simulation", at, 10000, 10000, 10000, 0, 0, 10000, True, killed),
        Limits(.005, .015, .05, 5, 90))
    return UnifiedRuntime(book, "X", "SIM", quote_currency=currency, account_currency="USD",
                          max_spread=.2, round_trip_cost=1)


def terms(side):
    d = 1 if side == "buy" else -1
    return ForecastScope(side, 100-d, 100-3*d, 100+3*d, 4)


def estimate(scope, at=T):
    return ModelEstimate("numeric-fixture", "X", "SIM", at, T-STEP, 20, 1, "test", scope)


def cycle(rt, side="buy", *, bars=None, at=T, forecast=None, **kwargs):
    s = terms(side)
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
    # Changed exit policy is intentionally a different context.
    expected_ids=[] if exit_mode in ("trailing","breakeven") else [rt.outcomes[0].observation_id]
    assert later["case_memory"]["observation_ids"] == expected_ids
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


def test_top_down_required_blocks_on_missing_higher_timeframes_before_forecast():
    rt=runtime()
    r=cycle(rt,forecast=forbidden,require_top_down=True)
    assert r['status']=='abstain' and r['trace']['reason']=='top_down_not_aligned'
    assert r['trade_validation']['top_down_status']=='abstain'
    assert r['trade_validation']['planned_risk_cash']==22 and not r['execution_authorized']
    assert not rt.engine.events


def test_trade_validation_counts_hypothetical_fill_and_risk():
    rt=runtime()
    r=cycle(rt)
    assert r['trade_validation']['planned_gross_reward_r']==2
    assert r['trade_validation']['forecast_net_lower_bps']==13
    assert r['trade_validation']['model_count']==1
    rt.on_quote(Quote(T+SEC,98.9,99))
    observed=rt.on_quote(Quote(T+2*SEC,104,104.1))['trade_validation']
    assert observed['hypothetical_fills']==1 and observed['closed_positions']==1
    assert observed['fill_ratio']==1 and observed['mean_realized_r']==pytest.approx(39/22)
    assert observed['median_simulated_fill_delay_seconds']==1
    assert observed['actual_broker_slippage_bps'] is None
    assert observed['brier_score'] is None and not observed['execution_authorized']


def test_transport_quote_requires_exact_market_series_before_mutation():
    from ict_smc_quant.runtime_feed import RuntimeFeed
    rt=runtime();feed=RuntimeFeed(rt);q=Quote(T,99,99.1)
    with pytest.raises(ValueError,match='identity'):
        feed.quote(q,instrument='Y',venue='SIM')
    with pytest.raises(ValueError,match='identity'):
        feed.quote(q,instrument='X',venue='Other')
    assert feed.last_event is None and not rt.engine.events
    with pytest.raises(TypeError):feed.quote(q)
    out=feed.quote(q,instrument='X',venue='SIM')
    assert not out['trade_validation']['execution_authorized']


def test_valid_zone_gate_abstains_before_forecast_or_reservation():
    rt=runtime()
    r=cycle(rt,forecast=forbidden,require_valid_zone=True)
    assert r["trace"]["reason"]=="invalid_entry_zone"
    assert r["zone_validation"]["status"]=="abstain"
    assert rt.book.snapshot.reserved_loss==0 and not rt.engine.events


@pytest.mark.parametrize("killed",[False,True])
def test_validated_zone_reaches_hard_risk_and_paper_fill(killed):
    prices=[(100,101,99,100)]*42+[(100,101,99,99.5),(99.5,105,99.2,104.5),(104.5,106,103,105)]
    bars=[MarketBar("X","SIM","15m",T-(len(prices)-i)*STEP,T-(len(prices)-i-1)*STEP,*row,volume=1,volume_type="exchange_traded")
          for i,row in enumerate(prices)]
    rt=runtime(killed=killed)
    scope=ForecastScope("buy",102,100.5,108,4)
    plan=Proposal("simulation","buy",102,100.5,10,1,1,2,50)
    r=rt.cycle(Fixture(),bars,now=T,forecast=lambda b,t:[estimate(scope,t)],
              rates=[],proposal=plan,target=108,horizon_bars=4,require_valid_zone=True)
    assert r["zone_validation"]["status"]=="qualified"
    assert r["execution_authorized"] is False
    if killed:
        assert r["status"]=="risk_rejected" and rt.book.snapshot.reserved_loss==0
    else:
        assert r["status"]=="paper_pending"
        rt.on_quote(Quote(T+SEC,101.9,102))
        assert rt.engine.events[-1].state=="hypothetical_fill"
        rt.on_quote(Quote(T+2*SEC,108,108.1))
        assert rt.engine.events[-1].state=="target_exit"
        assert len(rt.outcomes)==1
        assert rt.book.snapshot.reserved_loss==0

def test_premature_bar_receipt_cannot_begin_reasoning():
    rt=runtime()
    rows=candles()
    rows[-1]=replace(rows[-1],received_at=rows[-1].timestamp)
    with pytest.raises(ValueError,match="before its close"):
        cycle(rt,bars=rows,forecast=forbidden,require_valid_zone=True)
    assert not rt.engine.events and rt.last is None


def test_allowlisted_external_intelligence_informs_but_never_authorizes():
    class Adapter:
        def events(self, *, as_of):
            yield EventEnvelope("market_evidence","External","X","SIM","15m",as_of,
              {"family":"macro","root_id":"release","direction":-1,"observed_at":as_of.isoformat()})
    scope=terms("buy")
    p=Proposal("simulation","buy",scope.entry,scope.stop,10,1,1,2,50)
    rt=runtime()
    r=rt.cycle(Adapter(),candles(),now=T,forecast=lambda b,t:[estimate(scope,t)],rates=[],proposal=p,
              target=scope.target,horizon_bars=scope.horizon_bars,trusted_intelligence_sources=["External"])
    assert r["external_intelligence"]["accepted_ids"]
    assert r["assessment"]["conflict"] and r["status"]=="abstain"
    assert not rt.engine.events and not r["execution_authorized"]
    rt=runtime()
    r=rt.cycle(Adapter(),candles(),now=T,forecast=lambda b,t:[estimate(scope,t)],rates=[],proposal=p,
              target=scope.target,horizon_bars=scope.horizon_bars)
    assert r["external_intelligence"]["rejected"][0]["reason"]=="source_not_allowlisted"
    assert r["status"]=="paper_pending" and not r["execution_authorized"]


def test_session_affinity_blocks_unqualified_before_forecasting():
    rt=runtime()
    r=cycle(rt,forecast=forbidden,require_session_affinity=True)
    assert r["trace"]["reason"]=="session_affinity_unqualified"
    assert r["session_affinity"]["status"]=="abstain" and not rt.engine.events
    assert not r["execution_authorized"]


def test_required_crosscheck_and_footprint_fail_closed_before_forecast():
    rt=runtime()
    r=cycle(rt,forecast=forbidden,require_crosscheck=True,primary_market="spot_fx",reference_market="spot_fx")
    assert r["trace"]["reason"]=="crosscheck_unqualified" and not rt.engine.events
    rt=runtime()
    r=cycle(rt,forecast=forbidden,require_footprint=True)
    assert r["trace"]["reason"]=="footprint_unqualified" and not rt.engine.events


def test_precision_and_macro_required_fail_before_forecast():
    r=cycle(runtime(),forecast=forbidden,require_precision_entry=True)
    assert r["trace"]["reason"]=="precision_entry_unqualified"
    assert not r["precision_entry_gate"]["execution_authorized"]
    r=cycle(runtime(),forecast=forbidden,require_macro_evidence=True)
    assert r["trace"]["reason"]=="macro_calendar_unqualified"


def test_explicit_unknown_strategy_abstains_before_forecast():
    r=cycle(runtime(),forecast=forbidden,strategy_rule="unknown")
    assert r["trace"]["reason"]=="strategy_rule_unqualified"
    assert not r["strategy_policy"]["execution_authorized"]


def test_weekday_review_abstains_before_forecast():
    r=cycle(runtime(),forecast=forbidden,strategy_rule="crt",require_day_affinity=True)
    assert r["trace"]["reason"]=="weekday_not_validated"


def test_pd_required_without_confirmed_range_abstains_before_forecast():
    r=cycle(runtime(),forecast=forbidden,require_pd_array=True)
    assert r["trace"]["reason"]=="pd_array_unqualified"
    assert not r["premium_discount_gate"]["execution_authorized"]


def test_required_fx_governance_missing_evidence_abstains_before_risk():
    rt=runtime()
    result=cycle(rt,require_fx_model_review=True)
    assert result["status"]=="abstain" and result["trace"]["reason"]=="fx_model_review_unqualified"
    assert result["model_pool_review"]["status"]=="insufficient_resolved_history"
    assert result["fx_friction_review"]["status"]=="cost_evidence_unavailable"
    assert rt.book.snapshot.reserved_loss==0 and not rt.engine.events


def test_invalid_optimizer_history_is_fail_closed():
    rt=runtime()
    result=cycle(rt,loss_history=[(T,{"numeric-fixture":0.})])
    assert result["status"]=="abstain" and result["trace"]["reason"]=="invalid_model_pool_evidence"
    assert not rt.engine.events


def test_entropy_veto_is_optional_but_missing_required_evidence_abstains():
    rt=runtime()
    result=cycle(rt,require_entropy_review=True)
    assert result["status"]=="abstain" and result["trace"]["reason"]=="entropy_evidence_missing"
    assert not rt.engine.events
    result=cycle(runtime())
    assert result["status"]=="paper_pending"
    assert result["categorical_uncertainty"]["status"]=="entropy_evidence_missing"


def test_entropy_high_and_confident_negative_vetoes_paper_intent():
    for logits,reason in [((0.,0.),"high_predictive_entropy"),((8.,-8.),"nonpositive_outcome_direction")]:
        rt=runtime()
        def forecast(b,t):
            return [replace(estimate(terms("buy"),t),class_labels=("nonpositive_net","positive_net"),class_logits=logits)]
        r=cycle(rt,forecast=forecast,require_entropy_review=True)
        assert r["trace"]["reason"]==reason and not rt.engine.events
        assert r["categorical_uncertainty"]["calibration_verified"] is False


def test_entropy_disagreement_distinct_from_member_confidence():
    rt=runtime()
    def forecast(b,t):
        m=replace(estimate(terms("buy"),t),class_labels=("nonpositive_net","positive_net"),class_logits=(10.,0.))
        return [m,replace(m,model_id="other",class_logits=(0.,10.))]
    r=cycle(rt,forecast=forecast,require_entropy_review=True,max_normalized_entropy=1)
    assert r["trace"]["reason"]=="model_probability_disagreement" and not rt.engine.events
    assert r["categorical_uncertainty"]["normalized_js_disagreement"]>.9


def test_entropy_clear_does_not_grant_actual_authority():
    def forecast(b,t):
        return [replace(estimate(terms("buy"),t),class_labels=("nonpositive_net","positive_net"),class_logits=(0.,10.))]
    r=cycle(runtime(),forecast=forecast,require_entropy_review=True)
    assert r["status"]=="paper_pending"
    assert r["categorical_uncertainty"]["status"]=="entropy_advisory_clear"
    assert not r["categorical_uncertainty"]["execution_authorized"]
    assert not r["categorical_uncertainty"]["thresholds_validated"]
    # Same confidence cannot bypass independent account gate.
    r=cycle(runtime(killed=True),forecast=forecast,require_entropy_review=True)
    assert r["status"]!="paper_pending"


def test_wrong_categorical_semantics_cannot_be_reused():
    def forecast(b,t):
        return [replace(estimate(terms("buy"),t),class_labels=("bearish","bullish"),class_logits=(0.,10.))]
    r=cycle(runtime(),forecast=forecast)
    assert r["trace"]["reason"]=="invalid_categorical_uncertainty"

def test_entropy_runtime_cannot_sharpen_unverified_temperature():
    def forecast(b,t):
        return [replace(estimate(terms("buy"),t),class_labels=("nonpositive_net","positive_net"),class_logits=(0.,.01),class_temperature=.001)]
    r=cycle(runtime(),forecast=forecast,require_entropy_review=True)
    assert r["trace"]["reason"]=="invalid_categorical_uncertainty"

def test_runtime_model_error_breadth_remains_advisory_and_cannot_authorize():
    from ict_smc_quant.mirror_descent import ResolvedForecastRound
    rows=[]
    for i in range(60):
        t=T-timedelta(hours=60-i)
        prediction=10.+i%10
        rows.append(ResolvedForecastRound("X","SIM","buy",4,t,t+timedelta(minutes=30),
             (("numeric-fixture","test",prediction),),prediction+(i%3-1)*.2))
    rt=runtime()
    r=cycle(rt,require_fx_model_review=True,model_pool_history=rows)
    evidence=r["model_pool_review"]["forecast_error_breadth"]
    assert evidence["selection_all"]["effective_error_breadth"]==1.
    assert evidence["evaluation_selected"]["observations"]==30
    assert not evidence["execution_authorized"]
    assert r["trace"]["reason"]=="fx_model_review_unqualified"
    assert rt.book.snapshot.reserved_loss==0 and not rt.engine.events
    bad=rows[:-1]+[replace(rows[-1],realized_gross_bps=1e308)]
    rt=runtime()
    r=cycle(rt,require_fx_model_review=True,model_pool_history=bad)
    assert r["trace"]["reason"]=="invalid_model_pool_evidence"
    assert not rt.engine.events


def test_same_direction_setup_selection_matches_historical_priority(monkeypatch):
    from ict_smc_quant.scanner import scan_bars
    bars=candles()
    base=next(c for c in scan_bars(bars) if c.detected_at==bars[-1].timestamp)
    weak=replace(base,setup_id="a-weak",evidence_score=55)
    strong=replace(base,setup_id="z-strong",evidence_score=70)
    tie=replace(strong,setup_id="y-tie")
    # Same direction, different ranks: ID alone should never win.
    for options, expected in [([weak,strong],strong),([strong,weak],strong),
                               ([strong,tie,weak],tie)]:
        monkeypatch.setattr("ict_smc_quant.unified_runtime.scan_bars",lambda _:options)
        rt=runtime()
        r=cycle(rt,bars=bars)
        assert r["status"]=="paper_pending"
        assert r["trace"]["selected_id"]==expected.setup_id
        assert r["trace"]["selected_evidence_score"]==expected.evidence_score
        assert r["paper_decision_receipt"]["setup_id"]==expected.setup_id
        assert r["paper_decision_receipt"]["policy"]["setup_selection_policy"]=="scanner_evidence_desc_v1"


def test_scanner_priority_does_not_override_direction_conflict(monkeypatch):
    from ict_smc_quant.scanner import scan_bars
    bars=candles()
    base=next(c for c in scan_bars(bars) if c.detected_at==bars[-1].timestamp)
    bearish=replace(base,setup_id="opposing",direction="bearish",evidence_score=100)
    monkeypatch.setattr("ict_smc_quant.unified_runtime.scan_bars",lambda _:[base,bearish])
    rt=runtime()
    r=cycle(rt,bars=bars,forecast=forbidden)
    assert r["trace"]["reason"]=="direction_conflict"
    assert rt.book.snapshot.reserved_loss==0


def test_derivatives_and_true_flow_context_do_not_change_authority():
    from decimal import Decimal as D
    from ict_smc_quant.options_exposure import OptionContract,OptionSnapshot
    from ict_smc_quant.footprint import TradePrint
    c=OptionContract("test",D("100"),T+timedelta(days=7),"call",D("100"),D(".5"),D(".02"),10)
    chain=OptionSnapshot("X","SIM","USD","fixture",T-SEC,T,T-timedelta(days=1),T-SEC,
                         D("100"),(c,),True,"linear_quote_currency")
    rows=[(1,100,10),(2,101,10),(3,103,10),(6,103,1),(7,103,1),(8,103,1)]
    start=T-10*SEC
    prints=tuple(TradePrint("X","SIM",str(i),start+n*SEC,start+n*SEC,D(price),D(qty),"buy")
                 for i,(n,price,qty) in enumerate(rows))
    r=cycle(runtime(),options_snapshot=chain,footprint_trades=prints,
            footprint_window=(start,T),footprint_bin=D("1"),footprint_window_complete=True)
    base=cycle(runtime())
    assert r["status"]==base["status"]=="paper_pending"
    assert r["options_exposure_context"]["status"]=="observed_chain"
    assert r["footprint_context"]["reversal_context"]["exhaustion"]["aggressor_side"]=="buy"
    assert not r["options_exposure_context"]["execution_authorized"]
    assert r["assessment"]==base["assessment"]
    assert json.dumps(r,default=str,allow_nan=False)
    blocked=cycle(runtime(killed=True),options_snapshot=chain)
    assert blocked["status"]!="paper_pending" and not blocked["execution_authorized"]
