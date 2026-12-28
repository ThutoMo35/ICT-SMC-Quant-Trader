"""Causal protected intraday/swing replay, not an execution path."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import timedelta
from math import isfinite, log1p
from statistics import mean
from random import Random

from .contracts import MarketBar
from .scanner import scan_bars
from .session_matrix import channel_signals
from .risk_advanced import closed_replay_metrics

HOUR = timedelta(hours=1)
RULES = ("scanner", "trend_scanner", "trend_keltner", "trend_donchian55")
COSTS = (6,12,20)


def aggregate_h4(bars):
    out=[]
    for i in range(0,len(bars),4):
        g=bars[i:i+4]
        if len(g)!=4 or g[0].timestamp.hour%4:
            raise ValueError("invalid H4 alignment")
        if any(y.timestamp-x.timestamp!=HOUR for x,y in zip(g,g[1:])):
            raise ValueError("discontinuous H1")
        out.append(MarketBar(g[0].instrument,g[0].venue,"4h",g[0].timestamp,
            max(x.received_at for x in g),g[0].open,max(x.high for x in g),
            min(x.low for x in g),g[-1].close,sum(x.volume for x in g),volume_type=g[0].volume_type))
    return out


def protect(bars, direction, entry, risk, *, step=HOUR):
    """Stop wins ambiguous hourly paths, gap stops execute at adverse open."""
    if step<=timedelta(0) or not bars or direction not in (1,-1) or not isfinite(entry) or not isfinite(risk) or entry<=0 or risk<=0:
        raise ValueError("invalid protection")
    stop=entry-direction*risk; target=entry+direction*2*risk
    if min(stop,target)<=0:
        raise ValueError("invalid protection levels")
    for b in bars:
        if direction*(b.open-stop)<=0:
            return b.open,b.timestamp+step-timedelta(microseconds=1),"gap_stop",False
        if direction*(b.open-target)>=0:
            return target,b.timestamp+step-timedelta(microseconds=1),"target",False
        worst=b.low if direction==1 else b.high
        best=b.high if direction==1 else b.low
        hit_s=direction*(worst-stop)<=0
        hit_t=direction*(best-target)>=0
        if hit_s:
            return stop,b.timestamp+step-timedelta(microseconds=1),"stop",hit_t
        if hit_t:
            return target,b.timestamp+step-timedelta(microseconds=1),"target",False
    return bars[-1].close,bars[-1].timestamp+step-timedelta(microseconds=1),"time_exit",False


def signals(bars):
    """All signal keys and ATR values depend only on closed prefix."""
    scanner=defaultdict(set)
    for c in scan_bars(bars):
        scanner[c.detected_at].add(1 if c.direction=="bullish" else -1)
    keltner={x["timestamp"]:x["directions"].get("keltner_breakout") for x in channel_signals(bars)}
    out=[]; e50=e200=bars[0].close; tr=[]
    for i,b in enumerate(bars):
        prev=bars[i-1].close if i else b.open
        tr.append(max(b.high-b.low,abs(b.high-prev),abs(b.low-prev)))
        e50+=2/51*(b.close-e50); e200+=2/201*(b.close-e200)
        if i<200:
            continue
        trend=1 if b.close>e50>e200 else -1 if b.close<e50<e200 else 0
        ds=scanner[b.timestamp]; d=next(iter(ds)) if len(ds)==1 else 0
        don=1 if b.close>max(x.high for x in bars[i-55:i]) else -1 if b.close<min(x.low for x in bars[i-55:i]) else 0
        out.append((i,mean(tr[-14:]),{"scanner":d,"trend_scanner":d if d==trend else 0,
            "trend_keltner":trend if keltner[b.timestamp]==trend else 0,
            "trend_donchian55":don if don==trend else 0}))
    return out


def replay(hourly, funding, timeframe, rule):
    if not hourly or timeframe not in ("1h","4h") or rule not in RULES:
        raise ValueError("invalid replay")
    if (len({(x.instrument,x.venue,x.timeframe) for x in hourly})!=1
            or any(x.timeframe!="1h" or not x.is_closed or x.received_at<x.timestamp+HOUR or min(x.open,x.high,x.low,x.close)<=0 for x in hourly)
            or any(y.timestamp-x.timestamp!=HOUR for x,y in zip(hourly,hourly[1:]))):
        raise ValueError("invalid H1")
    if not funding or any(not isfinite(rate) for _,rate in funding) or any(t2<=t for (t,_),(t2,_) in zip(funding,funding[1:])):
        raise ValueError("invalid funding")
    b=hourly if timeframe=="1h" else aggregate_h4(hourly)
    mult=1 if timeframe=="1h" else 4; hold=8 if mult==1 else 48
    ft=[x[0] for x in funding]; fr=[abs(x[1]) for x in funding]
    records=[]; next_hour=0
    for i,atr,directions in signals(b):
        d=directions[rule]; j=(i+2)*mult
        if d==0 or atr<=0 or j<next_hour or j+hold>len(hourly):
            continue
        entry_bar=hourly[j]
        if b[i].received_at>=entry_bar.timestamp:
            continue
        entry=entry_bar.open; risk=1.5*atr
        price,at,reason,ambiguous=protect(hourly[j:j+hold],d,entry,risk)
        # Exit-hour close used for charging uncertain intrabar funding, including
        # an event on the boundary. Ignore funding credits, use entry notional.
        funding_cost=sum(fr[bisect_left(ft,entry_bar.timestamp):bisect_right(ft,at+timedelta(microseconds=1))])
        exposure=min(1.,.005/(risk/entry))
        gross=d*(price-entry)/entry
        outcomes={str(c):log1p(exposure*(gross-c/10000-funding_cost)) for c in COSTS}
        records.append({"at":at,"signal_index":i,"signal_available_at":b[i].received_at,"entry_at":entry_bar.timestamp,"direction":d,"reason":reason,"ambiguous":ambiguous,
            "gross_unit_return":gross,"funding_stress":funding_cost,"exposure":exposure,
            "log_account_proxy":outcomes})
        # Cannot reenter before the full exit hour ends.
        next_hour=int((at-hourly[0].timestamp)//HOUR)+1
    return records


def metrics(records,start,end):
    result={}
    for c in COSTS:
        data=[(x["at"],x["log_account_proxy"][str(c)]) for x in records]
        m=closed_replay_metrics(data,start.date(),(end-timedelta(microseconds=1)).date())
        m["mean_log_account_proxy"]=mean(v for _,v in data) if data else None
        m["nominal_risk_fraction_cap"]=.005
        m["equity_basis"]="fixed-at-entry <=0.5% nominal stop risk, <=1x notional, compounded closed proxy; not actual NAV"
        result[str(c)]=m
    return result


def select_development(cells):
    eligible=[]
    for c in cells:
        a,b=c["halves"]
        h=[x["20"] for x in (a,b)]; m=c["pooled"]["20"]
        if (all(x["trades"]>=25 and x["mean_log_account_proxy"] is not None and x["mean_log_account_proxy"]>0
                and x["profit_factor"] is not None and x["profit_factor"]>1 for x in h)
                and m["profit_factor"] is not None and m["profit_factor"]>=1.15
                and m["sharpe_ratio"] is not None and m["sharpe_ratio"]>=.5
                and m["max_closed_trade_drawdown"]<=.08):
            eligible.append(c)
    return min(eligible,key=lambda x:(-min(m["20"]["mean_log_account_proxy"] for m in x["halves"]),
                    x["rule"],x["timeframe"]),default=None)


def weekly_lower(records,start,end):
    """Circular four-week blocks, familywise alpha .05/3, 2000 seeded resamples."""
    n=((end-start).days+6)//7
    if n<8:
        return None
    week=[0.]*n
    for r in records:
        i=(r["at"].date()-start.date()).days//7
        if not 0<=i<n:
            raise ValueError("trade outside evaluation period")
        week[i]+=r["log_account_proxy"]["20"]
    rng=Random(17); stats=[]
    for _ in range(2000):
        draw=[]
        while len(draw)<n:
            k=rng.randrange(n)
            draw.extend(week[(k+j)%n] for j in range(4))
        stats.append(mean(draw[:n]))
    return sorted(stats)[int((.05/3)*len(stats))]


def heldout_pass(m, lower):
    return (m["trades"]>=25 and m["mean_log_account_proxy"] is not None and m["mean_log_account_proxy"]>0
            and m["profit_factor"] is not None and m["profit_factor"]>=1.15
            and m["sharpe_ratio"] is not None and m["sharpe_ratio"]>=.5
            and m["max_closed_trade_drawdown"]<=.08 and lower is not None and lower>0)
