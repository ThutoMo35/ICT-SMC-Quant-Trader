"""Causal, matched limit-entry research for existing validated OB/FVG and PD/OTE."""
from datetime import timedelta
from bisect import bisect_left,bisect_right
from collections import Counter
from math import log1p
from statistics import mean
from random import Random
from .protected_horizon import signals,protect,metrics
from .entry_context import entry_context,validate_zone_entry,validate_pd_entry,stop_proposal,momentum
from .structure_context import structure
from .evidence_logic import strategy_masks,POLICIES,overlap

STEP=timedelta(minutes=15)
MAX_WAIT=4
HOLD=8
COSTS=(6,12,20)

def limit_episode(bars,direction,entry,stop,start):
    """Conservative resting-limit fill; no entry-bar TP, adverse gap stop."""
    if direction not in (-1,1) or direction*(entry-stop)<=0:raise ValueError("invalid order")
    risk=abs(entry-stop)
    for j in range(start,min(start+MAX_WAIT,len(bars))):
        b=bars[j]
        touched=b.low<=entry if direction==1 else b.high>=entry
        if not touched:continue
        if j+HOLD>len(bars):raise ValueError("incomplete episode")
        end=b.timestamp+STEP-timedelta(microseconds=1)
        worst=b.low if direction==1 else b.high
        if direction*(b.open-stop)<=0:return dict(filled=True,fill_index=j,exit_index=j,price=b.open,at=end,reason="gap_stop")
        if direction*(worst-stop)<=0:return dict(filled=True,fill_index=j,exit_index=j,price=stop,at=end,reason="entry_bar_stop")
        price,at,reason,ambiguous=protect(bars[j+1:j+HOLD],direction,entry,risk,step=STEP)
        k=j+int((at-b.timestamp)//STEP)
        return dict(filled=True,fill_index=j,exit_index=k,price=price,at=at,reason=reason,ambiguous=ambiguous)
    return dict(filled=False,exit_index=min(start+MAX_WAIT-1,len(bars)-1),reason="limit_expired")

def replay_zone_logic(bars,funding):
    if not bars or len({(b.instrument,b.venue,b.timeframe) for b in bars})!=1 or any(not b.is_closed or b.received_at<b.timestamp+STEP or b.timeframe!="15m" or min(b.open,b.high,b.low,b.close)<=0 for b in bars) or any(y.timestamp-x.timestamp!=STEP for x,y in zip(bars,bars[1:])):raise ValueError("invalid M15 data")
    if not funding or any(y[0]<=x[0] for x,y in zip(funding,funding[1:])):raise ValueError("invalid funding")
    ft=[t for t,_ in funding];fr=[abs(v) for _,v in funding]
    seen=set();next_signal=0;records=[];counts=Counter()
    for i,atr,dirs in signals(bars):
        d=dirs["scanner"]
        if not d or i<next_signal or i+2+MAX_WAIT+HOLD>len(bars):continue
        counts["nonconflicting_scanner_opportunities"]+=1
        tail=bars[i-127:i+1];now=bars[i].received_at;side="buy" if d==1 else "sell";direction="bullish" if d==1 else "bearish"
        zones=entry_context(tail,as_of=now)
        valid=[z for z in zones if z["status"] in ("fresh","touched") and z["direction"]==direction]
        if not valid:counts["no_active_zone"]+=1;continue
        z=max(valid,key=lambda z:(z["confirmed_at"],z["source"]))
        if z["source"] in seen:counts["duplicate_zone"]+=1;continue
        entry=(z["remaining_low"]+z["remaining_high"])/2
        if d*(bars[i].close-entry)<=0:counts["marketable_limit_rejected"]+=1;continue
        try:stop=stop_proposal(entry,z["low"] if d==1 else z["high"],z["atr"],0.,direction)["stop"]
        except ValueError:counts["invalid_stop"]+=1;continue
        if validate_zone_entry([z],side=side,entry=entry,stop=stop)["status"]!="qualified":counts["zone_not_qualified"]+=1;continue
        if bars[i].received_at>=bars[i+2].timestamp:counts["late_signal"]+=1;continue
        seen.add(z["source"]);counts["unique_proposals"]+=1
        ctx=structure(tail,as_of=now)["premium_discount"]
        if ctx.get("status") in ("unavailable","ambiguous_swing"):
            pd=ote=None
        else:
            pd=validate_pd_entry(ctx,[z],side=side,entry=entry,stop=stop)["status"]=="qualified"
            ote=validate_pd_entry(ctx,[z],side=side,entry=entry,stop=stop,require_ote=True)["status"]=="qualified"
        mac=momentum(tail).get("macd")
        masks=strategy_masks(ob=z["kind"]=="order_block",fvg=z["kind"]=="fvg",pd=pd,ote=ote,
                             ema=dirs["trend_scanner"]==d,macd=None if mac is None else d*mac["histogram"]>0)
        episode=limit_episode(bars,d,entry,stop,i+2)
        # Reserve entire episode in comparison opportunity stream, not just
        # accepted trades. No extra trades credited after a challenger skips.
        next_signal=episode["exit_index"]+1
        counts[episode["reason"]]+=1
        if not episode["filled"]:continue
        j=episode["fill_index"];at=episode["at"];exit=episode["price"]
        fcost=sum(fr[bisect_left(ft,bars[j].timestamp):bisect_right(ft,at+timedelta(microseconds=1))])
        exposure=min(1.,.005/(abs(entry-stop)/entry))
        gross=d*(exit-entry)/entry
        rec=dict(at=at,signal_available_at=now,source=z["source"],direction=d,entry=entry,stop=stop,
                 gross_unit_return=gross,exposure=exposure,reason=episode["reason"],masks=masks,
                 log_account_proxy={str(c):log1p(exposure*(gross-c/10000-fcost)) for c in COSTS})
        records.append(rec)
    return records,dict(counts)

def familywise_lower(records,start,end):
    n=((end-start).days+6)//7
    if n<8:return None
    week=[0.]*n
    for r in records:
        k=(r["at"].date()-start.date()).days//7
        if not 0<=k<n:raise ValueError("exit outside scope")
        week[k]+=r["log_account_proxy"]["20"]
    rng=Random(17);stats=[]
    for _ in range(4000):
        draw=[]
        while len(draw)<n:
            i=rng.randrange(n);draw.extend(week[(i+j)%n] for j in range(4))
        stats.append(mean(draw[:n]))
    return sorted(stats)[int(.05/len(POLICIES)*len(stats))]

def analyze(records,start,split,end):
    by={}
    for name in POLICIES:
        selected=[r for r in records if r["masks"][name] is True]
        a=[r for r in selected if r["at"]<split];b=[r for r in selected if r["at"]>=split]
        halves=[metrics(a,start,split),metrics(b,split,end)];m=metrics(selected,start,end)
        lower=familywise_lower(selected,start,end)
        by[name]=dict(metrics=m,halves=halves,lower=lower,unknown=sum(r["masks"][name] is None for r in records))
    baseline=by["zone_baseline"]["metrics"]["20"]["compounded_return"]
    qualified=[]
    for name,report in by.items():
        m=report["metrics"]["20"]; halves=[x["20"] for x in report["halves"]]
        ok=(name!="zone_baseline" and m["trades"]>=40 and all(x["trades"]>=15 and x["mean_log_account_proxy"]>0 for x in halves)
            and m["profit_factor"] is not None and m["profit_factor"]>=1.15 and m["sharpe_ratio"] is not None and m["sharpe_ratio"]>=.5
            and m["max_closed_trade_drawdown"]<=.08 and report["lower"] is not None and report["lower"]>0
            and m["compounded_return"]>baseline)
        report["qualified"]=bool(ok)
        if ok:qualified.append(name)
    chosen=min(qualified,key=lambda name:(-min(x["20"]["mean_log_account_proxy"] for x in by[name]["halves"]),name),default=None)
    return dict(policies=by,selected=chosen,overlap=overlap([r["masks"] for r in records],("ob","fvg","pd","ote","ema","macd")),
                matched_fills=len(records),pd_or_ote_equals_pd=all(r["masks"]["pd_or_ote"]==r["masks"]["pd"] for r in records),
                execution_authorized=False,promotion_allowed=False)
