"""Synthetic full-fill ledger checks, no broker calls or orders."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json

import pytest

from ict_smc_quant.execution_engine import Event
from ict_smc_quant.risk_metrics import simulated_trade_validation_metrics

T = datetime(2026, 1, 1, tzinfo=timezone.utc)
SEC = timedelta(seconds=1)


def pending(oid="a", at=T, side="buy", price=100.):
    return Event(oid, "pending", at, requested_entry=price, side=side)


def fill(oid="a", at=T+SEC, price=100., risk=10.):
    return Event(oid, "hypothetical_fill", at, price, entry_risk_cash=risk)


def exit_(oid="a", at=T+2*SEC, pnl=10., state="target_exit"):
    return Event(oid, state, at, 101., pnl, favorable_excursion_r=2., adverse_excursion_r=.5)


def good():
    return [pending(), fill(), exit_(), pending("b", side="sell"),
            fill("b", price=101.), exit_("b", pnl=-5., state="stop_exit"),
            pending("c"), Event("c", "cancelled", T),
            pending("d"), fill("d"), pending("e")]


METRICS = ("accepted_intents", "hypothetical_fills", "closed_positions",
           "cancelled_or_expired", "unresolved_intents", "open_positions",
           "fill_ratio", "win_rate", "profit_factor", "mean_net_pnl",
           "mean_realized_r", "median_simulated_fill_delay_seconds",
           "mean_simulated_entry_deviation_bps",
           "maximum_observed_simulated_favorable_excursion_r",
           "maximum_observed_simulated_adverse_excursion_r")


def assert_unavailable(report):
    assert report["status"] == "invalid_event_history"
    assert isinstance(report["reason"], str) and report["reason"]
    assert all(report[k] is None for k in METRICS)
    assert report["actual_broker_latency_ms"] is None
    assert report["actual_broker_slippage_bps"] is None
    assert report["actual_fill_ratio"] is None
    assert report["execution_authorized"] is False
    json.dumps(report, allow_nan=False)


def test_complete_and_pending_history_retains_valid_metrics():
    report = simulated_trade_validation_metrics(good())
    assert report["status"] == "validated"
    assert report["reason"] is None
    assert report["accepted_intents"] == 5
    assert report["hypothetical_fills"] == 3
    assert report["closed_positions"] == 2
    assert report["cancelled_or_expired"] == 1
    assert report["open_positions"] == report["unresolved_intents"] == 1
    assert report["fill_ratio"] == .6
    assert report["win_rate"] == .5
    assert report["profit_factor"] == 2.
    assert report["mean_net_pnl"] == 2.5
    assert report["mean_realized_r"] == .25
    assert report["median_simulated_fill_delay_seconds"] == 1.
    assert report["mean_simulated_entry_deviation_bps"] == pytest.approx(-100/3)
    assert report["maximum_observed_simulated_favorable_excursion_r"] == 2.
    assert report["maximum_observed_simulated_adverse_excursion_r"] == .5
    assert report["execution_authorized"] is False
    json.dumps(report, allow_nan=False)


def test_duplicate_replay_is_idempotent_even_after_terminal_state():
    baseline = simulated_trade_validation_metrics(good())
    rows = good()
    duplicate = simulated_trade_validation_metrics(rows + rows + [rows[2]])
    assert {k: duplicate[k] for k in METRICS} == {k: baseline[k] for k in METRICS}
    assert duplicate["status"] == "validated"
    assert duplicate["duplicate_event_count"] == len(rows)+1


@pytest.mark.parametrize("rows", [
    [fill()],
    [exit_()],
    [pending(), exit_()],
    [pending(), fill(at=T)],
    [pending(), fill(at=T-SEC)],
    [pending(), fill(), exit_(at=T)],
    [pending(), Event("a", "expired", T-SEC)],
    [pending(), Event("a", "cancelled", T), fill()],
    [pending(), fill(), Event("a", "cancelled", T+2*SEC)],
    [pending(), fill(), exit_(), exit_(at=T+3*SEC)],
    [pending(), fill(), exit_(), fill(at=T+3*SEC)],
    [pending(), pending(price=101.)],
    [pending(), fill(), fill(price=101.)],
    [pending(), fill(), exit_(), exit_(pnl=11.)],
    [pending(), Event("a", "stop_updated", T+SEC, 99.)],
    [pending(), fill(), Event("a", "stop_updated", T+SEC, 99.)],
    [pending(), fill(), exit_(), Event("a", "stop_updated", T+3*SEC, 99.)],
    [pending(), fill(), exit_(state="unknown")],
    [pending(), fill(), replace(exit_(), net_pnl=None)],
    [pending(), fill(), replace(exit_(), price=None)],
    [pending(), fill(), replace(exit_(), favorable_excursion_r=-1.)],
    [pending(), fill(), replace(exit_(), adverse_excursion_r=float("inf"))],
    [pending(), fill(), exit_(pnl=float("nan"))],
    [pending(), fill(), exit_(pnl=float("inf"))],
    [pending(), fill(), exit_(pnl=True)],
    [pending(), fill(price=0.)],
    [pending(), fill(risk=0.)],
    [pending(), fill(risk=float("nan"))],
    [pending(price=float("inf"))],
    [pending(price=True)],
    [pending(side="unknown")],
    [pending(at=T.replace(tzinfo=None))],
    [pending(oid="")],
    [replace(pending(), net_pnl=1.)],
    [pending(), replace(fill(), net_pnl=1.)],
    [pending(), fill(), Event("a", "stop_updated", T+2*SEC, 99., 1.)],
    [pending(), fill(), exit_(), None],
    [pending(price=1e-308), fill(price=1e308)],
    [pending(), fill(risk=1e-308), exit_(pnl=1e308)],
    [pending(), fill(), exit_(pnl=1e308), pending("b"), fill("b"), exit_("b", pnl=1e308), pending("c"), fill("c"), exit_("c", pnl=-1.)],
], ids=[f"invalid-{i}" for i in range(40)])
def test_inconsistent_history_cannot_emit_partial_or_nonfinite_metrics(rows):
    assert_unavailable(simulated_trade_validation_metrics(rows))


def test_empty_is_distinct_from_invalid_and_valid_stop_updates_are_not_exits():
    empty = simulated_trade_validation_metrics([])
    assert empty["status"] == "validated"
    assert empty["accepted_intents"] == empty["closed_positions"] == 0
    assert empty["profit_factor"] is None
    rows = [pending(), fill(), Event("a", "stop_updated", T+2*SEC, 99.),
            Event("a", "stop_updated", T+3*SEC, 100.), exit_(at=T+4*SEC)]
    report = simulated_trade_validation_metrics(rows)
    assert report["status"] == "validated"
    assert report["closed_positions"] == 1
    assert report["mean_net_pnl"] == 10.


def test_expiration_cannot_be_at_submission():
    assert_unavailable(simulated_trade_validation_metrics([
        pending(), Event("a", "expired", T),
    ]))


@pytest.mark.parametrize(("rows", "status", "pf"), [
    ([], "NO_TRADES", None),
    ([pending(), fill(), exit_()], "NO_LOSSES", None),
    ([pending(), fill(), exit_(pnl=0.)], "NO_WINS_OR_LOSSES", None),
    ([pending(), fill(), exit_(pnl=-1.)], "FINITE", 0.),
])
def test_profit_factor_null_reason_is_explicit(rows, status, pf):
    result = simulated_trade_validation_metrics(rows)
    assert result["profit_factor"] == pf
    assert result["profit_factor_status"] == status


def test_duplicate_exit_does_not_distort_existing_metrics():
    rows = [pending(), fill(), exit_(), pending("b"), fill("b"), exit_("b", pnl=-5.)]
    original = simulated_trade_validation_metrics(rows)
    replayed = simulated_trade_validation_metrics(rows + [rows[2]])
    assert replayed["closed_positions"] == original["closed_positions"] == 2
    assert replayed["win_rate"] == original["win_rate"] == .5
    assert replayed["profit_factor"] == original["profit_factor"] == 2.
    assert replayed["mean_net_pnl"] == original["mean_net_pnl"] == 2.5
