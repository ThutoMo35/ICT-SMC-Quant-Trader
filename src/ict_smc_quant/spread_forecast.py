"""Causal, duration-weighted spread-tail research from scoped bid/ask ticks.

This is a conservative cost supplement, not a market-direction model or
broker quote authentication. No order, fee or position API.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
from itertools import islice
from functools import lru_cache
import json
from math import ceil,isfinite,fsum
import re

from .tick_data import TickQuote
from .temporal import session_profile

STEP=timedelta(minutes=15)
QUANTILE=.9
MIN_SESSION_TARGETS=20
MAX_WINDOWS=4000
MAX_TICKS=5_000_000
LOOKBACK_WINDOWS=1500
RULE="session-spread-tail-v1"
BASES={"observed_receipt","archive_event_time_assumption"}


def _utc(t):
    return isinstance(t,datetime) and t.utcoffset()==timedelta(0)


def _aligned(t):
    return _utc(t) and t.minute%15==0 and t.second==0 and t.microsecond==0


def _finite(v):
    try:return type(v) in (int,float) and isfinite(v) and v>=0
    except OverflowError:return False


@dataclass(frozen=True,slots=True)
class TimedSpreadQuote:
    quote: TickQuote
    venue: str
    received_at: datetime
    receipt_basis: str

    def __post_init__(self):
        if (type(self.quote) is not TickQuote or not isinstance(self.venue,str) or not self.venue.strip()
                or type(self.quote.bid) not in (int,float) or type(self.quote.ask) not in (int,float)
                or not _utc(self.received_at) or self.received_at<self.quote.timestamp
                or self.receipt_basis not in BASES
                or (self.receipt_basis=="archive_event_time_assumption" and self.received_at!=self.quote.timestamp)
                or re.fullmatch(r"[a-f0-9]{64}",self.quote.source_file_sha256) is None):
            raise ValueError("invalid timed quote evidence")


@dataclass(frozen=True,slots=True)
class SpreadWindow:
    instrument: str
    venue: str
    source_id: str
    receipt_basis: str
    start: datetime
    end: datetime
    available_at: datetime
    status: str
    covered_seconds: float
    mean_bps: float|None
    high_bps: float|None
    last_bps: float|None
    quote_file_sha256s: tuple[str,...]
    max_gap_seconds: int

    def __post_init__(self):
        if (not all(isinstance(s,str) and s.strip() for s in (self.instrument,self.venue,self.source_id))
                or self.receipt_basis not in BASES or not _aligned(self.start)
                or not _aligned(self.end) or self.end!=self.start+STEP or not _utc(self.available_at) or self.available_at<self.end
                or type(self.max_gap_seconds) is not int or not 1<=self.max_gap_seconds<=60
                or not _finite(self.covered_seconds) or self.covered_seconds>900+1e-6
                or not isinstance(self.quote_file_sha256s,tuple)
                or any(not isinstance(s,str) or re.fullmatch(r"[a-f0-9]{64}",s) is None for s in self.quote_file_sha256s)
                or self.status not in ("complete","incomplete")):
            raise ValueError("invalid spread window")
        complete=abs(self.covered_seconds-900)<=1e-6
        if complete!=(self.status=="complete") or (complete and
                (not self.quote_file_sha256s or not all(_finite(v) for v in (self.mean_bps,self.high_bps,self.last_bps)))) or (
                not complete and any(v is not None for v in (self.mean_bps,self.high_bps,self.last_bps))):
            raise ValueError("inconsistent spread coverage")


def _bps(q):
    value=(q.ask-q.bid)/(q.ask/2+q.bid/2)*10000
    if not _finite(value):raise ValueError("unrepresentable bid-ask spread")
    return value


def aggregate_spread_windows(observations,*,instrument,venue,source_id,receipt_basis,
                             start,end,as_of,max_gap_seconds=60):
    """Duration-weighted 15m spread means and Q90; gaps stay incomplete.

    Each observed quote can be held only until the next timestamp or the
    declared max gap. Never backfill from a later quote. Receipt maturity
    is the maximum of window close and contributing input receipts.
    """
    if (not _aligned(start) or not _aligned(end) or not _utc(as_of) or not start<end<=as_of
            or (end-start)//STEP>MAX_WINDOWS or receipt_basis not in BASES
            or type(max_gap_seconds) is not int or not 1<=max_gap_seconds<=60):
        raise ValueError("invalid spread aggregation window")
    it=iter(observations);last=None;count=0;exhausted=object()
    scope=(instrument,venue,source_id,receipt_basis)
    def read():
        nonlocal last,count
        item=next(it,exhausted)
        if item is exhausted:return None
        count+=1
        if (count>MAX_TICKS or type(item) is not TimedSpreadQuote
                or (item.quote.instrument,item.venue,item.quote.source_id,item.receipt_basis)!=scope
                or item.received_at>as_of
                or (last is not None and item.quote.timestamp<=last)):
            raise ValueError("wrong scope, unavailable or nonchronological spread quotes")
        last=item.quote.timestamp
        return item
    pending=read();prev=None
    rows=[];gap=timedelta(seconds=max_gap_seconds);opening=start
    while opening<end:
        closing=opening+STEP;known=closing;hashes=set();segments=[];cursor=opening
        while pending is not None and pending.quote.timestamp<opening:
            prev=pending;pending=read()
        def segment(until):
            nonlocal known,cursor
            if prev is not None:
                stop=min(until,prev.quote.timestamp+gap)
                if stop>cursor:
                    seconds=(stop-cursor).total_seconds()
                    segments.append((_bps(prev.quote),seconds))
                    known=max(known,prev.received_at)
                    hashes.add(prev.quote.source_file_sha256)
            cursor=until
        while pending is not None and pending.quote.timestamp<closing:
            segment(pending.quote.timestamp);prev=pending;pending=read()
        segment(closing)
        covered=fsum(s for _,s in segments)
        complete=abs(covered-900)<=1e-6
        high=mean=last_bps=None
        if complete:
            if not segments:raise ValueError("empty full spread window")
            mean=fsum(x*s for x,s in segments)/covered
            last_bps=segments[-1][0];elapsed=0.
            for x,s in sorted(segments):
                elapsed+=s
                if elapsed>=QUANTILE*covered:
                    high=x;break
            if high is None:high=max(x for x,_ in segments)
        rows.append(SpreadWindow(*scope,opening,closing,known,"complete" if complete else "incomplete",
                                 covered,mean,high,last_bps,tuple(sorted(hashes)),max_gap_seconds))
        opening=closing
    # Validate remaining supplied quotes, including a future/mixed trailing
    # observation rather than silently accepting a defective archive.
    while pending is not None:pending=read()
    return rows


@dataclass(frozen=True,slots=True)
class SpreadForecast:
    status: str
    instrument: str
    venue: str
    source_id: str
    receipt_basis: str
    issued_at: datetime
    horizon_bars: int
    session: str
    sample_count: int
    upper_bps: float|None
    last_spread_bps: float|None
    all_session_upper_bps: float|None
    evidence_sha256: str|None
    max_gap_seconds: int
    method: str=RULE

    def __post_init__(self):
        if (self.status not in {"advisory_forecast","unavailable"}
                or not _aligned(self.issued_at) or type(self.horizon_bars) is not int or not 1<=self.horizon_bars<=96
                or type(self.sample_count) is not int or self.sample_count<0
                or type(self.max_gap_seconds) is not int or not 1<=self.max_gap_seconds<=60
                or self.method!=RULE):
            raise ValueError("invalid spread forecast")
        if self.status=="advisory_forecast" and (
                not all(isinstance(s,str) and s.strip() for s in (self.instrument,self.venue,self.source_id,self.session))
                or self.receipt_basis not in BASES or self.sample_count<MIN_SESSION_TARGETS
                or self.session!=_session(self.issued_at,self.venue)
                or not all(_finite(v) for v in (self.upper_bps,self.last_spread_bps,self.all_session_upper_bps))
                or not isinstance(self.evidence_sha256,str) or re.fullmatch(r"[a-f0-9]{64}",self.evidence_sha256) is None):
            raise ValueError("invalid qualified spread forecast")


@lru_cache(maxsize=8192)
def _session(t,venue):
    return session_profile(t,crypto=venue=="BINANCE_FUTURES_USDM")["session"]


def _quantile(values):
    ordered=sorted(values)
    return ordered[ceil(QUANTILE*len(ordered))-1]


def _scope(w):
    return w.instrument,w.venue,w.source_id,w.receipt_basis,w.max_gap_seconds


def forecast_spread(history,*,as_of,horizon_bars):
    """Empirical Q90 of mature non-overlapping horizon high-spread targets.

    Target is the maximum of each constituent window's duration-weighted
    Q90 spread. The session-conditioned forecast and all-session Q90 and
    last-spread controls are frozen diagnostics, not a calibrated fill price.
    """
    if not _aligned(as_of) or type(horizon_bars) is not int or not 1<=horizon_bars<=96:
        raise ValueError("aligned issuance and bounded horizon required")
    rows=list(islice(iter(history),MAX_WINDOWS+1))
    if len(rows)>MAX_WINDOWS or any(type(x) is not SpreadWindow for x in rows):
        raise ValueError("bounded spread windows required")
    scope=_scope(rows[0]) if rows else ("","","","",60)
    if any(_scope(x)!=scope for x in rows) or any(a.start>=b.start for a,b in zip(rows,rows[1:])):
        raise ValueError("mixed or nonchronological spread history")
    instrument,venue,source_id,basis,max_gap=scope
    session=_session(as_of,venue)
    def unavailable():
        return SpreadForecast("unavailable",instrument,venue,source_id,basis,as_of,horizon_bars,
                              session,0,None,None,None,None,max_gap)
    eligible=[x for x in rows if x.end<=as_of and x.available_at<=as_of][-LOOKBACK_WINDOWS:]
    if (not eligible or eligible[-1].end!=as_of or eligible[-1].status!="complete" or session=="fx_closed"):
        return unavailable()
    lookup={x.start:x for x in eligible};all_values=[];matched=[];identity=[]
    for w in eligible:
        # Align historical groups to this issuance grid. This makes all
        # target horizons non-overlapping even when H>1.
        if (as_of-w.start)//STEP%horizon_bars!=0 or w.start+horizon_bars*STEP>as_of:
            continue
        group=[lookup.get(w.start+i*STEP) for i in range(horizon_bars)]
        if any(x is None or x.status!="complete" for x in group):continue
        target=max(x.high_bps for x in group)
        all_values.append(target)
        bucket=_session(w.start,venue)
        identity.append((w.start.isoformat(),bucket,target,[(x.start.isoformat(),x.available_at.isoformat(),x.high_bps,x.covered_seconds,x.quote_file_sha256s) for x in group]))
        if bucket==session:matched.append(target)
    if len(matched)<MIN_SESSION_TARGETS:return unavailable()
    payload=[RULE,scope,as_of.isoformat(),horizon_bars,identity,eligible[-1].last_bps]
    digest=sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return SpreadForecast("advisory_forecast",instrument,venue,source_id,basis,as_of,horizon_bars,
                          session,len(matched),_quantile(matched),eligible[-1].last_bps,
                          _quantile(all_values),digest,max_gap)


def evaluate_spread_forecasts(history,*,start,end,horizon_bars):
    """Frozen prequential comparison on nonoverlapping evaluation targets."""
    if (not _aligned(start) or not _aligned(end) or not start<end or (end-start)//STEP>MAX_WINDOWS
            or type(horizon_bars) is not int or not 1<=horizon_bars<=96):
        raise ValueError("invalid spread evaluation interval")
    rows=list(islice(iter(history),MAX_WINDOWS+1))
    if len(rows)>MAX_WINDOWS or not rows or any(type(x) is not SpreadWindow for x in rows):
        raise ValueError("bounded spread windows required")
    if any(_scope(x)!=_scope(rows[0]) for x in rows) or any(a.start>=b.start for a,b in zip(rows,rows[1:])):
        raise ValueError("mixed or nonchronological spread history")
    lookup={w.start:w for w in rows}
    results={name:[] for name in ("session_q90","all_session_q90","last_spread")}
    missing_targets=missing_forecasts=0;at=start
    while at+horizon_bars*STEP<=end:
        group=[lookup.get(at+i*STEP) for i in range(horizon_bars)]
        if any(x is None or x.status!="complete" or x.available_at>end for x in group):
            missing_targets+=1
        else:
            f=forecast_spread(rows,as_of=at,horizon_bars=horizon_bars)
            if f.status!="advisory_forecast":missing_forecasts+=1
            else:
                actual=max(x.high_bps for x in group)
                for key,pred in (("session_q90",f.upper_bps),("all_session_q90",f.all_session_upper_bps),("last_spread",f.last_spread_bps)):
                    error=actual-pred
                    results[key].append((max(QUANTILE*error,(QUANTILE-1)*error),actual<=pred))
        at+=horizon_bars*STEP
    metrics={k:dict(count=len(v),mean_pinball_bps=fsum(x for x,_ in v)/len(v) if v else None,
                    empirical_coverage=sum(y for _,y in v)/len(v) if v else None)
             for k,v in results.items()}
    return dict(status="descriptive_development" if results["session_q90"] else "insufficient_evidence",
                method=RULE,quantile=QUANTILE,horizon_bars=horizon_bars,
                start=start.isoformat(),end=end.isoformat(),missing_targets=missing_targets,
                missing_forecasts=missing_forecasts,metrics=metrics,execution_authorized=False,
                statistical_qualification="unverified",promotion_allowed=False)
