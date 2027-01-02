"""Advisory point-in-time market context; no broker or order interface."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from statistics import mean
from .timezone_preferences import DEFAULT_DISPLAY_ZONE, normalize_display_zone

def value_area(counts, fraction=0.7):
    """Contiguous expansion from POC, ties toward lower bin."""
    x=tuple(counts)
    if not x or not 0<fraction<=1 or any(not isfinite(v) or v<0 for v in x) or sum(x)<=0:
        raise ValueError("invalid profile")
    p=max(range(len(x)),key=x.__getitem__)
    lo=hi=p
    acc=x[p]
    while acc < fraction*sum(x) and (lo>0 or hi<len(x)-1):
        if lo>0 and (hi==len(x)-1 or x[lo-1]>=x[hi+1]):
            lo-=1
            acc+=x[lo]
        else:
            hi+=1
            acc+=x[hi]
    return p,lo,hi

def tpo_profile(period_ranges, tick_size, *, max_bins=10000):
    """One count per price tick touched by each completed time bracket.
    Range-based approximation, not proof of actual traded prices."""
    if not isfinite(tick_size) or tick_size<=0 or not 1<=max_bins<=100000:
        raise ValueError("invalid grid")
    ranges=[]
    for low,high in period_ranges:
        if not all(isfinite(v) and v>0 for v in (low,high)) or low>high:
            raise ValueError("invalid range")
        a,b=round(low/tick_size),round(high/tick_size)
        if abs(low/tick_size-a)>1e-6 or abs(high/tick_size-b)>1e-6:
            raise ValueError("off grid")
        ranges.append((a,b))
    if not ranges:
        raise ValueError("empty brackets")
    start=min(a for a,b in ranges)
    size=max(b for a,b in ranges)-start+1
    if size>max_bins:
        raise ValueError("profile too wide")
    diff=[0]*(size+1)
    for a,b in ranges:
        diff[a-start]+=1
        diff[b-start+1]-=1
    counts=[]
    total=0
    for d in diff[:-1]:
        total+=d
        counts.append(total)
    p,l,h=value_area(counts)
    return {"poc_tick":start+p,"val_tick":start+l,"vah_tick":start+h,
            "tick_size":tick_size,"kind":"range_tpo_proxy"}

def book_imbalance(bids, asks, *, levels=5):
    """Snapshot depth imbalance; not executed order flow or spoofing proof."""
    if not isinstance(levels,int) or levels<1:
        raise ValueError("invalid levels")
    def side(rows,reverse):
        x=list(rows)
        if not x or any(not isfinite(p) or not isfinite(q) or p<=0 or q<=0 for p,q in x):
            raise ValueError("invalid depth")
        if len({p for p,q in x})!=len(x):
            raise ValueError("duplicate price levels")
        return sorted(x,reverse=reverse)[:levels]
    b,a=side(bids,True),side(asks,False)
    if b[0][0]>=a[0][0]:
        raise ValueError("crossed or locked book")
    bv,av=sum(q for p,q in b),sum(q for p,q in a)
    return (bv-av)/(bv+av)

@dataclass(frozen=True)
class MacroRelease:
    series: str
    unit: str
    actual: float
    consensus: float
    consensus_at: datetime
    released_at: datetime
    received_at: datetime
    source: str

    def surprise(self, issued_at):
        times=(self.consensus_at,self.released_at,self.received_at,issued_at)
        if any(t.utcoffset() is None for t in times) or not self.consensus_at<self.released_at<=self.received_at<=issued_at:
            raise ValueError("unavailable release or invalid vintage")
        if not all(s.strip() for s in (self.series,self.unit,self.source)) or not all(isfinite(v) for v in (self.actual,self.consensus)):
            raise ValueError("invalid release")
        return self.actual-self.consensus

def balance_of_power(bars, window=20):
    """Mean candle body/range; flat candles contribute zero."""
    if not isinstance(window,int) or window<1:
        raise ValueError("invalid window")
    x=list(bars)
    if len(x)<window:
        return None
    return mean((b.close-b.open)/(b.high-b.low) if b.high>b.low else 0.0 for b in x[-window:])


DEFAULT_WATCHLIST=('BTCUSDT','ETHUSDT','XRPUSDT','EURUSD','XAUUSD')


def daily_trading_plan(as_of, observations=(), *, macro_calendar_verified=False, macro_events=(), risk_limits=None, macro_calendar_snapshot=None, positioning_snapshots=None, display_zone=DEFAULT_DISPLAY_ZONE):
    """Daily evidence-readiness plan, not orders or an account allocation.

    Only fresh prior-observed receipts can be reviewed. Even an aligned chart is
    insufficient without independent forecast qualification and news evidence.
    All limits are paper defaults until account/venue policy is verified.
    """
    from datetime import timezone,timedelta
    from zoneinfo import ZoneInfo
    from .temporal import session_schedule, OPENING_WINDOWS
    if as_of.utcoffset()!=timedelta(0):raise ValueError("UTC planning time required")
    display_zone=normalize_display_zone(display_zone)
    zone=ZoneInfo(display_zone);local=as_of.astimezone(zone)
    windows=[]
    for name,tz_name,opening,closing in OPENING_WINDOWS:
        tz=ZoneInfo(tz_name);day=as_of.astimezone(tz).date()
        a=datetime.combine(day,opening,tzinfo=tz);b=datetime.combine(day,closing,tzinfo=tz)
        windows.append(dict(name=name,opens_local=a.astimezone(zone).isoformat(),closes_local=b.astimezone(zone).isoformat(),
                            state="weekend" if day.weekday()>=5 else "upcoming" if as_of<a else "open" if as_of<b else "closed"))
    limits=risk_limits or dict(max_trade_risk_fraction=.005,max_daily_loss_fraction=.015,max_drawdown_fraction=.05,max_gross_leverage=1.)
    if set(limits)!={"max_trade_risk_fraction","max_daily_loss_fraction","max_drawdown_fraction","max_gross_leverage"} or any(not isfinite(x) or x<=0 for x in limits.values()) or limits["max_trade_risk_fraction"]>.005 or limits["max_daily_loss_fraction"]>.015 or limits["max_drawdown_fraction"]>.05 or limits["max_gross_leverage"]>1:
        raise ValueError("daily plan cannot exceed paper policy limits")
    by={}
    for item in observations:
        sym=item.get('symbol')
        if sym not in DEFAULT_WATCHLIST or sym in by:continue
        by[sym]=item
    blackout=[]
    for event in macro_events:
        try:
            t=datetime.fromisoformat(event['time_utc'])
            if t.utcoffset()!=timedelta(0):continue
            if event.get('impact')=='high' and abs((as_of-t).total_seconds())<=1800:
                blackout.append(dict(name=str(event.get('name','scheduled high-impact event'))[:120],time_utc=t.isoformat()))
        except (ValueError,TypeError,KeyError):continue
    news_ok=macro_calendar_verified is True and not blackout
    assets=[]
    from .macro_calendar import calendar_context
    from .cftc_positioning import positioning_context
    for sym in DEFAULT_WATCHLIST:
        receipt=by.get(sym);reasons=[];bias=None;stamp=None
        if receipt:
            try:
                stamp=datetime.fromisoformat(receipt['decision_at'])
                if stamp.utcoffset()!=timedelta(0) or not 0<=(as_of-stamp).total_seconds()<=900:reasons.append('stale_or_future_market_evidence')
                else:
                    top=receipt.get('top_down',{});bias=top.get('direction')
                    if top.get('status')!='shadow_aligned':reasons.append('top_down_not_aligned')
                    if receipt.get('forecast_qualified') is not True:reasons.append('no_qualified_net_edge')
                    if receipt.get('status') not in ('review','paper_pending'):reasons.append('latest_decision_not_eligible')
            except (ValueError,TypeError,KeyError):reasons.append('invalid_market_receipt')
        else:reasons.append('no_current_market_receipt')
        if not news_ok:reasons.append('news_calendar_unverified_or_blackout')
        macro=calendar_context(macro_calendar_snapshot,as_of=as_of,instrument=sym)
        if macro_calendar_snapshot is not None and not macro['paper_review_clear']:reasons.append('macro_snapshot_unqualified')
        positioning=positioning_context((positioning_snapshots or {}).get(sym) if isinstance(positioning_snapshots,dict) else None,as_of=as_of,instrument=sym)
        assets.append(dict(symbol=sym,macro_context=macro,positioning_context=positioning,bias=bias,receipt_at=stamp.isoformat() if stamp else None,
                           state='abstain' if reasons else 'shadow_review',reasons=reasons,execution_authorized=False))
    return dict(date_local=local.date().isoformat(),generated_at=as_of.isoformat(),display_zone=display_zone,
                sessions=session_schedule(as_of,display_zone),opening_windows=windows,watchlist=assets,news_calendar_verified=macro_calendar_verified is True,
                news_blackout=blackout,paper_risk_limits=limits,account_limits_verified=False,
                plan_steps=['Before each opening: refresh market bars and validated news, review D1/H4/H1/M30 bias, opening range and risk ledger.',
                            'During opening: require a closed M15 trigger and subsequent M1 precision confirmation for the guarded precision profile, positive lower net expectancy, acceptable spread and independent risk approval; otherwise abstain.',
                            'Near closing: withdraw unfilled window-limited research intents; monitor existing protective exits; reconcile and journal outcomes.',
                            'After session: review realized expectancy, risk-adjusted returns, fill quality and rejected setups; do not change risk limits to recover losses.'],
                status='shadow_review' if any(a['state']=='shadow_review' for a in assets) else 'no_trade_plan',execution_authorized=False)


def daily_plan_from_local_receipt(*, display_zone=DEFAULT_DISPLAY_ZONE):
    """Read only the explicitly named receipt in the configured data folder."""
    import os,json
    from pathlib import Path
    from datetime import timezone
    root=os.environ.get('ICT_SMC_DATA_DIR')
    observations=[];macro_snapshot=None;positioning_snapshots={}
    if root:
        receipt=Path(root)/'paper_observation.json'
        if receipt.is_file() and not receipt.is_symlink() and receipt.stat().st_size<=1024*1024:
            try:
                data=json.loads(receipt.read_text(encoding='utf-8'))
                if data.get('mode')=='prospective read-only paper decision observation, no broker order routing' and data.get('future_observations_not_backdated') is True:
                    observations=data.get('observations',[]) if isinstance(data.get('observations'),list) else []
                    observations=[x for x in observations if isinstance(x,dict)]
            except (ValueError,OSError,AttributeError):pass
        macro_path=Path(root)/"macro_calendar_snapshot.json"
        if macro_path.is_file() and not macro_path.is_symlink() and macro_path.stat().st_size<=1024*1024:
            try:
                data=json.loads(macro_path.read_text(encoding="utf-8"))
                macro_snapshot=data if isinstance(data,dict) else None
            except (ValueError,OSError,AttributeError):pass
        from .apify_calendar import FILENAME, MAX_BYTES
        apify_path=Path(root)/FILENAME
        if apify_path.is_file() and not apify_path.is_symlink() and apify_path.stat().st_size<=MAX_BYTES:
            try:
                supplemental=json.loads(apify_path.read_text(encoding="utf-8"))
                macro_snapshot={"provider":"macro_calendar_overlay", "primary":macro_snapshot,
                                "apify":supplemental}
            except (ValueError,OSError,AttributeError):pass
        from .cftc_positioning import CONTRACTS,load_positioning_snapshot
        for symbol in DEFAULT_WATCHLIST:
            if symbol in CONTRACTS:positioning_snapshots[symbol]=load_positioning_snapshot(root,symbol)
    # Provider observation is not an authenticated broker calendar or account snapshot.
    return daily_trading_plan(datetime.now(timezone.utc),observations,macro_calendar_snapshot=macro_snapshot,positioning_snapshots=positioning_snapshots,display_zone=display_zone)
