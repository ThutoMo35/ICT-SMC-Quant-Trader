"""Exact-time, same-instrument, same market-type source corroboration, never price blending."""
from datetime import timedelta
from math import isfinite,log,sqrt
from statistics import mean,median
from .data_pipeline import timeframe_seconds,completed_at

MARKETS={"spot_fx","spot_gold","linear_perpetual","spot_crypto"}
def _index(bars,as_of):
    if not bars:return {}
    key={(b.instrument,b.venue,timeframe_seconds(b.timeframe)) for b in bars}
    if len(key)!=1:raise ValueError("mixed instrument, venue or timeframe")
    result={}
    for b in bars:
        if timeframe_seconds(b.timeframe)<86400 and b.timestamp.timestamp()%timeframe_seconds(b.timeframe)!=0:raise ValueError("misaligned bar timestamp")
        if not b.is_closed or b.received_at<completed_at(b) or b.received_at>as_of or completed_at(b)>as_of:
            raise ValueError("unavailable bar")
        if not all(isfinite(v) and v>0 for v in (b.open,b.high,b.low,b.close)) or b.timestamp in result:
            raise ValueError("invalid or duplicate bar")
        result[b.timestamp]=b
    return result

def _bps(a,b):return (a-b)/((a+b)/2)*10000

def _corr(x,y):
    if len(x)<3:return None
    a=mean(x);b=mean(y);xx=sum((v-a)**2 for v in x);yy=sum((v-b)**2 for v in y)
    return sum((p-a)*(q-b) for p,q in zip(x,y))/sqrt(xx*yy) if xx and yy else None

def compare_feeds(primary,reference,*,as_of,primary_market,reference_market,tolerance_bps,timestamp_verified=True,detail=True):
    """Returns an exact UTC intersection and quality flags; never chooses a 'correct' provider."""
    if as_of.utcoffset()!=timedelta(0) or not isfinite(tolerance_bps) or tolerance_bps<=0:raise ValueError("invalid comparison")
    if primary_market not in MARKETS or primary_market!=reference_market:raise ValueError("market type mismatch")
    a,b=list(primary),list(reference)
    if not a or not b:raise ValueError("two feeds required")
    if (a[0].instrument,timeframe_seconds(a[0].timeframe))!=(b[0].instrument,timeframe_seconds(b[0].timeframe)):raise ValueError("instrument or timeframe mismatch")
    x,y=_index(a,as_of),_index(b,as_of)
    equal=sorted(x.keys()&y.keys());union=x.keys()|y.keys()
    step=timedelta(seconds=timeframe_seconds(a[0].timeframe));rows=[];pr=[];rr=[];signs=[];prev=None
    for t in equal:
        p,q=x[t],y[t]
        diffs={k:_bps(getattr(p,k),getattr(q,k)) for k in ("open","high","low","close")}
        overlap=max(p.low,q.low)<=min(p.high,q.high)
        status="within_tolerance" if max(map(abs,diffs.values()))<=tolerance_bps and overlap else "review"
        if timestamp_verified is not True:status="timestamp_unverified"
        if prev is not None and t-prev==step:
            u=log(p.close/x[prev].close);v=log(q.close/y[prev].close)
            pr.append(u);rr.append(v)
            if u and v:signs.append((u>0)==(v>0))
        prev=t
        rows.append(dict(timestamp=t.isoformat(),primary_close=p.close,reference_close=q.close,
            primary_open=p.open,primary_high=p.high,primary_low=p.low,reference_open=q.open,reference_high=q.high,reference_low=q.low,
            differences_bps=diffs,range_overlap=overlap,status=status))
    def stats(k):
        d=sorted(abs(r["differences_bps"][k]) for r in rows)
        return {"median_abs_bps":median(d) if d else None,"p95_abs_bps":d[min(len(d)-1,int(.95*(len(d)-1)))] if d else None,"max_abs_bps":max(d) if d else None}
    result=dict(as_of=as_of.isoformat(),instrument=a[0].instrument,market=primary_market,timeframe=a[0].timeframe,primary=a[0].venue,reference=b[0].venue,
        primary_n=len(x),reference_n=len(y),matched=len(equal),overlap_fraction=len(equal)/len(union) if union else 0,
        primary_only=len(x.keys()-y.keys()),reference_only=len(y.keys()-x.keys()),timestamp_verified=timestamp_verified,
        tolerance_bps=tolerance_bps,ohlc={k:stats(k) for k in ("open","high","low","close")},return_correlation=_corr(pr,rr),
        contiguous_return_pairs=len(pr),direction_agreement=sum(signs)/len(signs) if signs else None,
        ranges_overlap=sum(r["range_overlap"] for r in rows),within_tolerance=sum(r["status"]=="within_tolerance" for r in rows),
        review=sum(r["status"]=="review" for r in rows),timestamp_unverified=sum(r["status"]=="timestamp_unverified" for r in rows),
        same_venue=a[0].venue==b[0].venue,actual_source_independence_verified=False,execution_authorized=False)
    if detail:result["rows"]=rows
    return result

def latest_crosscheck(primary,reference,*,as_of,primary_market,reference_market,tolerance_bps,timestamp_verified=True):
    """Paper-only veto; matching reference never grants execution authority."""
    a,b=list(primary),list(reference)
    if not a or not b:return {"status":"abstain","reason":"missing_reference","execution_authorized":False}
    t=a[-1].timestamp
    selected=[x for x in b if x.timestamp==t]
    if len(selected)!=1:return {"status":"abstain","reason":"missing_or_duplicate_exact_timestamp","execution_authorized":False}
    if a[-1].venue==selected[0].venue:return {"status":"abstain","reason":"same_venue_not_independent","execution_authorized":False}
    result=compare_feeds([a[-1]],selected,as_of=as_of,primary_market=primary_market,reference_market=reference_market,tolerance_bps=tolerance_bps,timestamp_verified=timestamp_verified,detail=False)
    result["status"]="shadow_corroborated" if result["within_tolerance"]==1 and timestamp_verified is True else "abstain"
    result["reason"]="tolerance_check_only" if result["status"]=="shadow_corroborated" else "source_disagreement_or_unverified_time"
    return result
