"""Matched session research using the canonical ORB scanner and quote replay.

The fixed experiment compares the 08:00 London anchor with two time
placebos and a volatility-only directional placebo. No trading rule,
position sizing, runtime gate, broker access, or promotion authority.
"""
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from itertools import groupby
from math import ceil, isfinite, fsum
from random import Random
from statistics import mean, median, stdev, NormalDist
from zoneinfo import ZoneInfo
from .contracts import MarketBar
from .crt_orb import ORBConfig, scan_orb
from .quote_exit_replay import replay_episode
from .tick_data import TickQuote

PLAN="london-m15-matched-control-v1"
LONDON=ZoneInfo("Europe/London")
UTC=timezone.utc
STEP=timedelta(minutes=15)
MS=timedelta(milliseconds=1)
GAP_MS=60_000
SEED=72619
DRAWS=5000
FAMILY_TESTS=16
ALPHA=.05/FAMILY_TESTS
MIN_SESSIONS=100
MIN_WEEKS=20
MIN_TRADES=30
MIN_COVERAGE=.8
MIN_EFFECT_BPS=1.
SUPPORTED=("EURUSD","XAUUSD")
ARMS=("orb_london","orb_early_placebo","orb_late_placebo","volatility_placebo")
COSTS=("base","stress")
ANCHORS={"orb_london":8,"orb_early_placebo":7,"orb_late_placebo":9}
MAX_TICKS=12_000_000
MAX_SESSIONS=1000


def _scope(instrument,source_id):
    if instrument not in SUPPORTED or not isinstance(source_id,str) or not source_id.strip():
        raise ValueError("unregistered instrument or source")


def _day(day):
    if type(day) is not date:raise ValueError("calendar session date required")
    return day


def _clock(day,hour,minute=0):
    return datetime.combine(day,time(hour,minute),LONDON).astimezone(UTC)


def _ms(t):
    # Integer UTC epoch milliseconds without floating-point rounding.
    return (t-datetime(1970,1,1,tzinfo=UTC))//MS


def _from_ms(t):
    return datetime(1970,1,1,tzinfo=UTC)+int(t)*MS


def _check_quote(q,instrument,source_id,previous,source_hash):
    if (type(q) is not TickQuote or (q.instrument,q.source_id)!=(instrument,source_id)
            or q.timestamp.microsecond%1000 or (previous is not None and q.timestamp<=previous)
            or (source_hash is None and (len(q.source_file_sha256)!=64 or any(c not in "0123456789abcdef" for c in q.source_file_sha256)))
            or (source_hash is not None and q.source_file_sha256!=source_hash)):
        raise ValueError("invalid source, clock or quote scope")


def _no_signal():
    return dict(status="no_signal",base=dict(net_bps=0.),stress=dict(net_bps=0.))


def _report(day,instrument,source_id,reason=None,arms=None,source_sha256=None):
    return dict(day=day.isoformat(),instrument=instrument,source_id=source_id,
                source_sha256=source_sha256,status="incomplete" if reason else "complete",
                reason=reason,arms={} if reason else arms,receipt_basis="archive_event_time_assumption",
                execution_authorized=False)


def replay_matched_day(quotes,*,day,instrument,source_id):
    """Exactly one common quote-covered session; no arm-specific data exclusion."""
    import numpy as np
    _scope(instrument,source_id);_day(day)
    if day.weekday()>=5:raise ValueError("weekday protocol")
    opening=_clock(day,6);ending=_clock(day,11,32)
    previous=None;source_hash=None;times=[];bids=[];asks=[]
    for n,q in enumerate(quotes,1):
        if n>MAX_TICKS:raise ValueError("quote bound exceeded")
        _check_quote(q,instrument,source_id,previous,source_hash)
        previous=q.timestamp;source_hash=q.source_file_sha256
        if opening<=q.timestamp<=ending:
            times.append(_ms(q.timestamp));bids.append(q.bid);asks.append(q.ask)
    incomplete=lambda reason:_report(day,instrument,source_id,reason=reason,source_sha256=source_hash)
    if len(times)<2:return incomplete("missing_common_quotes")
    t=np.asarray(times,dtype=np.int64);b=np.asarray(bids,dtype=float);a=np.asarray(asks,dtype=float)
    if (t[0]-_ms(opening)>GAP_MS or _ms(ending)-t[-1]>GAP_MS
            or np.any(np.diff(t)>GAP_MS)):
        return incomplete("uncovered_common_quote_window")
    # Build actual bid OHLC from each half-open interval only. No fill-forward
    # candles; archive timestamps are event-time assumptions, not receipt logs.
    bars=[];index={};stamp=opening
    while stamp<_clock(day,10,30):
        i=int(np.searchsorted(t,_ms(stamp),side="left"))
        j=int(np.searchsorted(t,_ms(stamp+STEP),side="left"))
        if i==j:return incomplete("missing_completed_bar")
        x=b[i:j]
        index[stamp]=len(bars)
        bars.append(MarketBar(instrument,source_id,"15m",stamp,stamp+STEP,
                              float(x[0]),float(x.max()),float(x.min()),float(x[-1]),
                              source_id=source_id))
        stamp+=STEP
    def tr(i):
        x=bars[i];last=bars[i-1].close if i else x.open
        return max(x.high-x.low,abs(x.high-last),abs(x.low-last))
    true_ranges=[tr(i) for i in range(len(bars))]
    signals={}
    for arm,anchor in ANCHORS.items():
        start=index[_clock(day,anchor)]
        # Scanner sees precisely the six completed bars in this arm's
        # preregistered window; its first close-confirmed breakout is reused.
        events=scan_orb(bars[start:start+6],ORBConfig(
            timezone="Europe/London",session_start=f"{anchor:02d}:00",
            opening_range_bars=2,max_session_minutes=75))
        if len(events)>1:raise ValueError("unexpected ORB multiplicity")
        signals[arm]=None if not events else (index[events[0].detected_at],
                                       1 if events[0].direction=="bullish" else -1)
    anchor=index[_clock(day,8)]
    signals["volatility_placebo"]=None
    for i in range(anchor+2,anchor+6):
        if true_ranges[i]>0 and true_ranges[i]>=median(true_ranges[i-4:i]):
            digest=sha256(f"{SEED}|{instrument}|{day.isoformat()}".encode()).digest()
            signals["volatility_placebo"]=(i,1 if digest[0]&1 else -1)
            break
    # Stress modifies quote spreads only, not the previously observed signal
    # paths. No actual broker commission, volume or execution assertion.
    mid=b/2+a/2;spread=a-b
    stress_b=mid-spread;stress_a=mid+spread
    if np.any(stress_b<=0) or not np.isfinite(stress_a).all():
        return incomplete("unrepresentable_stress_quotes")
    arms={}
    for arm in ARMS:
        signal=signals[arm]
        if signal is None:
            arms[arm]=_no_signal();continue
        i,direction=signal
        available=bars[i].received_at
        if available!=bars[i].timestamp+STEP:
            raise ValueError("unexpected bar availability")
        atr=mean(true_ranges[i-3:i+1])
        if not isfinite(atr) or atr<=0:return incomplete("invalid_common_protection")
        start_ms=_ms(available)+1000;end_ms=start_ms+3_600_000
        values={}
        for cost,bb,aa,fee in (("base",b,a,2),("stress",stress_b,stress_a,4)):
            x=replay_episode(t,bb,aa,start_ms=start_ms,end_ms=end_ms,direction=direction,
                             atr=atr,costs_bps=(fee,),max_gap_ms=GAP_MS)["fixed_protection"]
            if x.status not in ("stop","target","time_exit") or len(x.net_bps)!=1:
                return incomplete("unavailable_arm_quote_replay")
            if not all(isfinite(v) for v in (x.net_bps[0],x.net_r[0],x.entry,x.exit,x.entry_spread_bps)):
                return incomplete("invalid_arm_outcome")
            j=int(np.searchsorted(t,start_ms,side="left"))
            values[cost]=dict(net_bps=x.net_bps[0],net_r=x.net_r[0],entry=x.entry,exit=x.exit,
                entry_spread_bps=x.entry_spread_bps,entry_at=_from_ms(t[j]).isoformat(),
                exit_at=_from_ms(x.exit_time_ms).isoformat(),exit_reason=x.status)
        arms[arm]=dict(status="trade",direction=direction,signal_available_at=available.isoformat(),
                       atr=atr,**values)
    return _report(day,instrument,source_id,arms=arms,source_sha256=source_hash)


def matched_days(quotes,*,instrument,source_id,start,end):
    """Bounded chronological archive walk, preserving all missing weekdays."""
    _scope(instrument,source_id);_day(start);_day(end)
    if not start<end or (end-start).days>MAX_SESSIONS:raise ValueError("invalid date scope")
    source_hash=None;previous=None;day=None;window=[];found={};opening=None;ending=None
    for n,q in enumerate(quotes,1):
        if n>MAX_TICKS:raise ValueError("quote scope too large")
        _check_quote(q,instrument,source_id,previous,source_hash)
        previous=q.timestamp;source_hash=q.source_file_sha256
        current=q.timestamp.astimezone(LONDON).date()
        if current!=day:
            if day is not None and start<=day<end and day.weekday()<5:
                found[day]=replay_matched_day(window,day=day,instrument=instrument,source_id=source_id)
            day=current;window=[];opening=_clock(current,6);ending=_clock(current,11,32)
        if start<=current<end and current.weekday()<5 and opening<=q.timestamp<=ending:
            window.append(q)
    if day is not None and start<=day<end and day.weekday()<5:
        found[day]=replay_matched_day(window,day=day,instrument=instrument,source_id=source_id)
    result=[]
    day=start
    while day<end:
        if day.weekday()<5:
            result.append(found.get(day) or _report(day,instrument,source_id,
                          reason="missing_session",source_sha256=source_hash))
        day+=timedelta(days=1)
    return result


def _metric(rows,cost,arm):
    all_values=[row["arms"][arm][cost]["net_bps"] for row in rows]
    trades=[row["arms"][arm][cost]["net_bps"] for row in rows if row["arms"][arm]["status"]=="trade"]
    wins=fsum(x for x in trades if x>0);losses=-fsum(x for x in trades if x<0)
    return dict(trades=len(trades),mean_session_bps=mean(all_values) if all_values else None,
                mean_trade_bps=mean(trades) if trades else None,
                win_rate=sum(x>0 for x in trades)/len(trades) if trades else None,
                profit_factor=wins/losses if losses else None,
                profit_factor_status="defined" if losses else "undefined_no_losses",
                total_session_bps=fsum(all_values))


def summarize_matched_days(rows,*,instrument,expected_epochs=None):
    """Paired week-block inference, family adjustment, and explicit power flag."""
    _scope(instrument,"validated")
    rows=list(rows)
    if not 1<=len(rows)<=MAX_SESSIONS:raise ValueError("empty/oversized matched study")
    dates=[];complete=[];missing={};source=None
    for row in rows:
        if type(row) is not dict or row.get("instrument")!=instrument or row.get("execution_authorized") is not False:
            raise ValueError("incompatible matched study")
        if source is None:source=row["source_id"]
        if row["source_id"]!=source or row["receipt_basis"]!="archive_event_time_assumption":
            raise ValueError("incompatible matched source or time basis")
        day=date.fromisoformat(row["day"])
        if day.weekday()>=5 or (dates and day<=dates[-1]):raise ValueError("duplicate or nonchronological matched session")
        dates.append(day)
        if row["status"]=="incomplete":
            if row["arms"] or not row["reason"]:raise ValueError("inconsistent excluded session")
            missing[row["reason"]]=missing.get(row["reason"],0)+1
            continue
        if row["status"]!="complete" or row["reason"] is not None or set(row["arms"])!=set(ARMS):
            raise ValueError("inconsistent complete session")
        for arm in ARMS:
            r=row["arms"][arm]
            if r["status"] not in ("trade","no_signal"):raise ValueError("invalid arm status")
            for cost in COSTS:
                v=r[cost]["net_bps"]
                if type(v) not in (int,float) or not isfinite(v) or (r["status"]=="no_signal" and v!=0):
                    raise ValueError("invalid matched outcome")
        complete.append(row)
    # A caller cannot qualify a handpicked list of sessions. Explicit
    # preregistered epoch coverage must include every planned weekday.
    verified_calendar=False
    if expected_epochs is not None:
        expected=[];previous_end=None
        for start,end in expected_epochs:
            _day(start);_day(end)
            if not start<end or (end-start).days>MAX_SESSIONS or (previous_end is not None and start<previous_end):
                raise ValueError("invalid expected study epochs")
            previous_end=end;d=start
            while d<end:
                if d.weekday()<5:expected.append(d)
                if len(expected)>MAX_SESSIONS:raise ValueError("expected study too large")
                d+=timedelta(days=1)
        if expected!=dates:raise ValueError("missing or extra planned sessions")
        verified_calendar=True
    contrasts=("orb_vs_zero",)+tuple("orb_vs_"+a for a in ARMS[1:])
    keys=[(cost,c) for cost in COSTS for c in contrasts]
    def vector(r):
        a=r["arms"];out=[]
        for cost in COSTS:
            value=a["orb_london"][cost]["net_bps"]
            out.extend([value]+[value-a[arm][cost]["net_bps"] for arm in ARMS[1:]])
        if not all(isfinite(x) for x in out):raise ValueError("nonfinite contrast")
        return out
    metrics={cost:{arm:_metric(complete,cost,arm) for arm in ARMS} for cost in COSTS}
    def week(row):
        d=date.fromisoformat(row["day"]);iso=d.isocalendar();return iso.year,iso.week
    blocks=[]
    for _,group in groupby(complete,key=week):
        v=[vector(row) for row in group]
        blocks.append((len(v),[fsum(a[j] for a in v) for j in range(len(keys))]))
    n=len(complete);k=len(blocks)
    points=[fsum(b[1][j] for b in blocks)/n if n else None for j in range(len(keys))]
    samples=[[] for _ in keys]
    if k>=4:
        rng=Random(SEED)
        for _ in range(DRAWS):
            draw=[blocks[rng.randrange(k)] for _ in range(k)]
            denom=sum(b[0] for b in draw)
            for j in range(len(keys)):samples[j].append(fsum(b[1][j] for b in draw)/denom)
    critical=NormalDist().inv_cdf(1-ALPHA)+NormalDist().inv_cdf(.8)
    by={cost:{} for cost in COSTS}
    for j,(cost,key) in enumerate(keys):
        vals=sorted(samples[j]);se=stdev(vals) if vals else None
        lower=vals[max(0,ceil(ALPHA*len(vals))-1)] if vals else None
        by[cost][key]=dict(mean_difference_bps=points[j],lower_bound_bps=lower,
                          approx_mde_80pct_bps=critical*se if se is not None else None)
    coverage=n/len(rows)
    enough=(verified_calendar and n>=MIN_SESSIONS and k>=MIN_WEEKS and coverage>=MIN_COVERAGE and
            all(metrics[cost][arm]["trades"]>=MIN_TRADES for arm in ARMS for cost in COSTS))
    passed=enough and all(x["mean_difference_bps"]>=MIN_EFFECT_BPS and
                         x["lower_bound_bps"]>0 and x["approx_mde_80pct_bps"]<=MIN_EFFECT_BPS
                         for cost in COSTS for x in by[cost].values())
    return dict(protocol=PLAN,instrument=instrument,source_id=source,planned_sessions=len(rows),
                complete_sessions=n,missing_sessions=len(rows)-n,missing_reasons=missing,
                coverage=coverage,planned_calendar_verified=verified_calendar,calendar_weeks=k,metrics=metrics,contrasts=by,
                alpha_one_sided=ALPHA,family_tests=FAMILY_TESTS,bootstrap_replicates=DRAWS if k>=4 else 0,
                bootstrap_seed=SEED,minimum_economic_effect_bps=MIN_EFFECT_BPS,
                status="descriptive_threshold_clear" if passed else "inconclusive" if not enough else "not_qualified",
                population_power_established=False,source_vintage="prior_viewed_development",
                actual_broker_fill_verified=False,execution_authorized=False,promotion_allowed=False)
