"""Read-only MT5 history episode reconciliation regressions."""
from types import SimpleNamespace as NS
from datetime import datetime, timezone, timedelta
import json
import pytest

from ict_smc_quant.telemetry import stable_account_id, TelemetryStore
from test_mt5_history_scope import HistoryAPI, pair, manager

NOW=datetime.now(timezone.utc).replace(microsecond=0)
ACCOUNT=stable_account_id("MT5","Demo-A","100")

def deal(ticket, entry, side, volume, profit=0, commission=0, *, position=700, order=None, second=0, fee=0, swap=0, symbol="XAUUSD"):
    t=int((NOW-timedelta(minutes=10)+timedelta(seconds=second)).timestamp())
    return NS(ticket=ticket,order=order if order is not None else position,
              position_id=position,symbol=symbol,entry=entry,type=side,volume=volume,
              profit=profit,commission=commission,fee=fee,swap=swap,time=t,time_msc=t*1000)

def partial():
    return [deal(1,0,0,1,commission=-2),deal(2,1,1,.5,30,-1,second=1),
            deal(3,1,1,.5,-10,-1,second=2)]

def read(state,api,deals):
    pair(state,api);api.deals=tuple(deals);state._sync_mt5_closed_deals(api)
    return state.telemetry.performance_for_account(ACCOUNT,10000)

def test_partial_exits_reconcile_one_winning_episode_without_relabeling_legacy(manager):
    api=HistoryAPI()
    result=read(manager,api,partial())
    assert result["performance"]["trade_count"]==2
    assert result["performance"]["wins"]==1
    review=result["episode_review"]
    assert review["closed_episodes"]==review["scored_episodes"]==1
    assert review["metrics"]["wins"]==1 and review["metrics"]["losses"]==0
    assert review["metrics"]["net_pnl"]==16 and review["metrics"]["win_rate"]==1
    assert review["metrics"]["profit_factor"] is None and review["metrics"]["profit_factor_status"]=="NO_LOSSES"
    assert review["strategy_attribution_verified"] is False
    assert review["account_history_completeness_verified"] is False
    assert review["execution_authorized"] is False
    assert "episodes" not in review and "ticket" not in json.dumps(review)
    assert manager.telemetry.performance_for_account(ACCOUNT,10000,"unattributed")["episode_review"] is None
    reopened=TelemetryStore(manager.telemetry.path)
    assert reopened.performance_for_account(ACCOUNT,10000)["episode_review"]==review

def test_missing_opening_history_never_scored(manager):
    result=read(manager,HistoryAPI(),partial()[1:])
    assert result["performance"]["trade_count"]==2
    review=result["episode_review"]
    assert review["scored_episodes"]==0 and review["unmatched_positions"]==1
    assert review["metrics"] is None

def test_reversal_reuses_position_but_does_not_merge_or_guess_costs(manager):
    deals=[deal(1,0,0,1,commission=-2),
           deal(2,2,1,1.5,30,-3,second=1),
           deal(3,1,0,.5,10,-1,second=2)]
    review=read(manager,HistoryAPI(),deals)["episode_review"]
    assert review["closed_episodes"]==2 and review["scored_episodes"]==0
    assert review["incomplete_closed_episodes"]==2 and review["metrics"] is None


def pure(deals):
    from ict_smc_quant.mt5_episode_reconciliation import reconcile_observed_history
    return reconcile_observed_history(tuple(deals),account_id=ACCOUNT,
                                      start=NOW-timedelta(days=30),end=NOW)


def test_reversal_volume_geometry_separate_and_no_allocated_pnl():
    r=pure([deal(1,0,0,1,commission=-2),deal(2,2,1,1.5,30,-3,second=1),
            deal(3,1,0,.5,10,-1,second=2)])
    a,b=r["episode_details"]
    assert a["episode_id"]!=b["episode_id"]
    assert (a["direction"],a["entry_volume"],a["exit_volume"])==("long",1,1)
    assert (b["direction"],b["entry_volume"],b["exit_volume"])==("short",.5,.5)
    assert a["reported_net_pnl"] is None and b["reported_net_pnl"] is None
    assert a["trade_deal_tickets"]==[1,2] and b["trade_deal_tickets"]==[2,3]


def test_add_on_without_original_opening_order_unmatched():
    rows=partial();rows[0].order=701
    r=pure(rows)
    assert r["unmatched_positions"]==1 and r["metrics"] is None


def test_cost_missing_or_close_by_cannot_score():
    rows=partial();del rows[0].fee
    r=pure(rows)
    assert r["closed_episodes"]==r["incomplete_closed_episodes"]==1
    assert r["metrics"] is None
    rows=partial();rows[-1].entry=3
    assert pure(rows)["metrics"] is None


def test_duplicate_ticket_idempotent_and_conflicting_ticket_excluded():
    rows=partial()
    r=pure([rows[2],rows[0],rows[1],rows[1]])
    assert r["duplicate_deals"]==1 and r["metrics"]["net_pnl"]==16
    conflict=NS(**vars(rows[1]));conflict.profit=999
    r=pure(rows+[conflict])
    assert r["unmatched_positions"]==1 and r["metrics"] is None


def test_still_open_and_unallocated_cash_adjustment_not_score():
    r=pure(partial()[:2])
    assert r["open_episodes"]==1 and r["closed_episodes"]==0 and r["metrics"] is None
    rows=partial()+[NS(type=7,position_id=700)]
    r=pure(rows)
    assert r["nontrade_records"]==1 and r["unmatched_positions"]==1 and r["metrics"] is None


@pytest.mark.parametrize("change",["overclose","wrong_side","future_time","mixed_symbol","same_millisecond"])
def test_inconsistent_sequence_cannot_be_scored(change):
    rows=partial()
    if change=="overclose":rows[-1].volume=.6
    elif change=="wrong_side":rows[-1].type=0
    elif change=="future_time":
        rows[-1].time=int(NOW.timestamp())+1;rows[-1].time_msc=rows[-1].time*1000
    elif change=="mixed_symbol":rows[-1].symbol="EURUSD"
    else:rows[1].time=rows[0].time;rows[1].time_msc=rows[0].time_msc
    r=pure(rows)
    assert r["unmatched_positions"]==1 and r["metrics"] is None


def test_reviews_scope_and_idempotence(manager):
    api=HistoryAPI();r=read(manager,api,partial())["episode_review"]
    manager._mt5_history_last_sync.clear()
    again=read(manager,api,partial())["episode_review"]
    assert again==r
    with manager.telemetry._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM mt5_episode_reviews").fetchone()[0]==1
    pair(manager,api,login=200);api.deals=tuple(partial()[1:]);manager._sync_mt5_closed_deals(api)
    other=manager.telemetry.performance_for_account(stable_account_id("MT5","Demo-A","200"),10000)["episode_review"]
    assert other["scored_episodes"]==0
    assert manager.telemetry.performance_for_account(ACCOUNT,10000)["episode_review"]==r


def test_scope_changed_during_history_never_persists_review(manager):
    api=HistoryAPI();pair(manager,api);api.deals=tuple(partial())
    api.on_read=lambda:setattr(api.account,"login",200)
    manager._sync_mt5_closed_deals(api)
    with manager.telemetry._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM mt5_episode_reviews").fetchone()[0]==0
