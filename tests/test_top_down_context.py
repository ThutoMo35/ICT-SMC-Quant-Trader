from dataclasses import replace
from datetime import datetime,timedelta,timezone
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.data_pipeline import aggregate_closed_utc
from ict_smc_quant.structure_context import safe_top_down_context
from ict_smc_quant.replay import run_bundled_top_down_diagnostic

T=datetime(2026,1,1,tzinfo=timezone.utc)
STEP=timedelta(minutes=15)

def rows(n=8):
    return [MarketBar('BTCUSDT','BINANCE_FUTURES_USDM','15m',T+i*STEP,T+(i+1)*STEP,100+i,102+i,99+i,101+i,10,'exchange_traded') for i in range(n)]

def test_htf_aggregation_excludes_partial_and_late_buckets():
    b=rows()
    b[-1]=replace(b[-1],received_at=T+timedelta(hours=2,seconds=5))
    aggregated=aggregate_closed_utc(b,'H1',as_of=T+timedelta(hours=2,seconds=1))
    assert len(aggregated)==1
    a=aggregated[0]
    assert (a.open,a.high,a.low,a.close,a.volume)==(100,105,99,104,40)
    assert a.received_at==T+timedelta(hours=1)
    assert len(aggregate_closed_utc(b,'H1',as_of=T+timedelta(hours=2,seconds=5)))==2
    assert len(aggregate_closed_utc([*b[:1],*b[2:]],'H1',as_of=T+timedelta(hours=3)))==1


def test_top_down_mixed_native_series_abstains():
    b=rows(45)
    wrong=replace(b[0],instrument='OTHER',timeframe='H4',received_at=T+timedelta(hours=4))
    x=safe_top_down_context(b,as_of=b[-1].received_at,higher_timeframes={'H4':[wrong]})
    assert x['status']=='abstain' and x['reason']=='invalid_top_down_inputs'


def test_real_bundled_top_down_available_but_never_authorizes():
    r=run_bundled_top_down_diagnostic()
    assert r['data_rows']>10000
    assert set(r['timeframes'])=={'D1','H4','H1','M30','M15'}
    assert all(x['source']=='strict_utc_aggregate' for key,x in r['timeframes'].items() if key!='M15')
    assert not r['execution_authorized']


def test_confirmed_higher_timeframe_agreement_and_conflict():
    import math
    t=datetime(2026,1,5,12,tzinfo=timezone.utc)
    def series(tf,step,direction=1):
        out=[]
        for i in range(41):
            opened=t-(41-i)*step;v=100+direction*.35*i+3*math.sin(i*math.pi/4)
            out.append(MarketBar('X','SIM',tf,opened,opened+step,v,v+1,v-1,v+.1))
        return out
    m=series('M15',STEP);old=m[-21:-1];lo=min(x.low for x in old);hi=max(x.high for x in old);v=m[-2].close
    m[-1]=replace(m[-1],open=v,close=v+.05,low=lo-.1,high=min(hi-.1,v+.5))
    frames={'D1':series('D1',timedelta(days=1)),'H4':series('H4',timedelta(hours=4)),'H1':series('H1',timedelta(hours=1))}
    agreed=safe_top_down_context(m,as_of=t,higher_timeframes=frames)
    assert agreed['status']=='shadow_aligned' and agreed['direction']=='bullish' and not agreed['execution_authorized']
    # A not-yet-available future bar must not affect the decision.
    frames['H1'].append(replace(frames['H1'][-1],timestamp=t,received_at=t+timedelta(hours=1),high=1000))
    assert safe_top_down_context(m,as_of=t,higher_timeframes=frames)==agreed
    frames['H1']=series('H1',timedelta(hours=1),-1)
    rejected=safe_top_down_context(m,as_of=t,higher_timeframes=frames)
    assert rejected['status']=='abstain' and rejected['reason']=='timeframe_conflict'
