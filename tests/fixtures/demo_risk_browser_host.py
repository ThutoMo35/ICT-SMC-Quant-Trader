"""CI/local browser fixture; a fake MT5 terminal, NEVER a broker connection."""
import os
from pathlib import Path
import sys
import tempfile
import time
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as NS

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_broker_risk_preview import FakeAPI, CFG
from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.broker_detection import account_detection
from http.server import ThreadingHTTPServer


def build_fixture(directory, *, account_risk_delay=0.0):
    """Construct a fake broker and local HTTP handler with stable per-request quotes."""
    state=BrokerManagerState(TelemetryStore(Path(directory)/"telemetry.sqlite3"))
    api=FakeAPI()
    api.account.trade_allowed=True;api.account.trade_expert=True
    api.account.leverage=100;api.account.company="Fixture broker"
    api.POSITION_TYPE_BUY=0;api.POSITION_TYPE_SELL=1
    api.DEAL_TYPE_BUY=0;api.DEAL_TYPE_SELL=1;api.DEAL_TYPE_BALANCE=2
    api.account.margin=20.
    api.TRADE_ACTION_DEAL=1;api.ORDER_TIME_GTC=0
    api.ORDER_FILLING_FOK=0;api.ORDER_FILLING_IOC=1;api.ORDER_FILLING_RETURN=2
    api.info.trade_exemode=2;api.info.filling_mode=1
    def check(request):
        fields=dict(order=0,position=0,position_by=0,expiration=0,stoplimit=0.,price=0.)
        fields.update(request)
        return NS(retcode=0,request=NS(**fields),balance=10000.,equity=9999.,profit=-1.,margin=30.,margin_free=9969.,margin_level=33330.)
    api.order_check=check
    api.positions_get=lambda:(NS(ticket=11,symbol="EURUSD.a",type=0,volume=.01,price_open=1.1999,sl=1.199,tp=1.203),)
    api.orders_get=lambda:()
    api.history_deals_get=lambda *_:()
    api.shutdown=lambda:None
    state.mt5_config=CFG;state.mt5_adapter._connected=True;state.mt5_adapter._mt5=api
    state.mt5_snapshot={"terminal":"MT5","server":CFG.server_name,"login":CFG.login,
                        "broker_company":"Fixture broker","currency":"USD","balance":10000.,"equity":10000.,
                        "free_margin":9980.,"leverage":100,"is_demo":True,"received_epoch":time.time(),
                        "heartbeat_interval_ms":5000,"observed_at_utc":datetime.now(timezone.utc).isoformat(),
                        "broker_detection":account_detection(api,api.account,api.terminal_info())}
    base_handler=make_handler(state)

    class FixtureHandler(base_handler):
        def do_POST(self):
            # A positive fixture represents a quiet market during one operation.
            # Refresh BEFORE the production handler captures its clock; never
            # change the fake tick mid-receipt or let a status poll mutate it.
            # The real broker code still checks actual future/stale/changed ticks.
            if not state.mt5_lock.acquire(blocking=False):
                # Production handler returns 409 for a competing request.
                return super().do_POST()
            try:
                if self.path=="/api/mt5/account-risk" and account_risk_delay:
                    time.sleep(account_risk_delay)
                api.tick.time_msc=int(time.time()*1000)-50
                super().do_POST()
            finally:
                state.mt5_lock.release()

    return state,api,FixtureHandler


def seed_portfolio_fixture(store):
    """Known synthetic closed-record history for browser verification only."""
    base=dict(terminal="MT5",server=CFG.server_name,login=CFG.login,broker_company="Fixture broker",
              currency="USD",is_demo=True)
    store.record_account_snapshot(base,{})
    before=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(days=2)
    def record(ticket, pnl, **extra):
        store.record_closed_trade(dict(base,ticket=ticket,instrument="EURUSD",
            closed_at_utc=before.isoformat(),gross_pnl=pnl)|extra)
    record("101",12,commission=-1,costs_complete=False,position_id="700",volume=.5)
    record("102",5,commission=-.5,costs_complete=False,strategy_id="reported-tag",position_id="700",volume=.5)
    store.record_account_snapshot(dict(base,login="fixture-empty",currency="EUR"),{})
    store.record_account_snapshot(dict(base,login="fixture-mixed",currency="EUR"),{})
    record("portfolio-mixed",4,login="fixture-mixed",costs_complete=True)
    def deal(ticket,entry,side,volume,profit,commission,offset):
        t=int((before+timedelta(seconds=offset)).timestamp())
        return NS(ticket=ticket,order=700,position_id=700,symbol="EURUSD",entry=entry,type=side,
                  volume=volume,profit=profit,commission=commission,fee=0.,swap=0.,time=t,time_msc=t*1000)
    return (deal(100,0,0,1,0,-2,-60),deal(101,1,1,.5,12,-1,0),deal(102,1,1,.5,5,-.5,1))


def main():
    with tempfile.TemporaryDirectory(prefix="ict-risk-browser-fixture-") as directory:
        os.environ["ICTSMC_TASK_HISTORY_DB"]=str(Path(directory)/"tasks.sqlite3")
        state,api,handler=build_fixture(directory, account_risk_delay=6.5)
        history=seed_portfolio_fixture(state.telemetry)
        from test_paper_performance_endpoint import seed
        seed(state.telemetry)
        from test_paper_ledger import with_store
        from test_paper_receipt_attribution import model
        from test_unified_runtime import T,STEP,candles,cycle,runtime,forbidden
        from ict_smc_quant.unified_runtime import UnifiedRuntime
        # A real simulator time exit with a delayed observation. Not a broker fill.
        from ict_smc_quant.order_simulation import Quote
        timed=with_store(state.telemetry,"PAPER_SIMULATION","timed-fixture")
        assert cycle(timed,forecast=model("v1"),max_holding_seconds=2)["status"]=="paper_pending"
        timed.on_quote(Quote(T+timedelta(seconds=1),98.9,99))
        out=timed.on_quote(Quote(T+timedelta(seconds=5),99.3,99.4))
        assert out["paper_outcome_receipts"][0]["exit_reason"]=="time_exit"
        for cohort, seconds, bid in (("expired",60,98.9), ("invalidated",1,96), ("filled",1,98.9)):
            sample=with_store(state.telemetry,cohort=cohort+"-fixture")
            assert cycle(sample,forecast=model("v1"))["status"]=="paper_pending"
            observed=sample.on_quote(Quote(T+timedelta(seconds=seconds),bid,99))
            assert len(observed["paper_entry_receipts"])==1
        coverage=with_store(state.telemetry,"PROSPECTIVE_PAPER","coverage-fixture")
        cycle(coverage,bars=candles(None),forecast=forbidden)
        cycle(coverage,bars=candles(at=T+STEP),at=T+STEP,forecast=lambda *_:[])
        cycle(coverage,bars=candles(at=T+STEP),at=T+2*STEP,forecast=forbidden)
        base=runtime(at=T+3*STEP,killed=True)
        rejected=UnifiedRuntime(base.book,"X","SIM",quote_currency="USD",account_currency="USD",
            max_spread=.2,round_trip_cost=1,evidence_mode="PROSPECTIVE_PAPER",cohort_id="coverage-fixture",telemetry=state.telemetry)
        cycle(rejected,bars=candles(at=T+3*STEP),at=T+3*STEP,forecast=model("v1"))

        api.history_deals_get=lambda start,end:tuple(d for d in history if start.timestamp()<=d.time<=end.timestamp())
        state._sync_mt5_closed_deals(api)
        server=ThreadingHTTPServer(("127.0.0.1",8765),handler)
        try:server.serve_forever()
        finally:server.server_close();state.tasks.close()

if __name__=="__main__":main()
