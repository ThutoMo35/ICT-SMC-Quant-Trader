"""Predeclared M5 EMA-channel challenger, strictly non-routing research.

Only completed bid candles and explicit same-source quotes. No broker API,
capital allocation, live/demo order, or assertion of profitability.
"""
from dataclasses import dataclass, replace
from datetime import datetime,timedelta
from decimal import Decimal
from math import isfinite,fsum
from numbers import Real
from statistics import mean

from .contracts import MarketBar
from .tick_data import TickQuote
from .temporal import session_profile

VARIANTS=("base","color_agnostic","h1_trend","session","minimum_rr")
STEP=timedelta(minutes=5)
MAX_QUOTE_AGE=timedelta(seconds=60)


def _num(x):
    return isinstance(x,Real) and not isinstance(x,bool) and isfinite(x)


def _session(at):
    p=session_profile(at)
    return p["session"]!="fx_closed" and bool({"london","new_york"} & set(p["active_sessions"]))


class _EMA:
    def __init__(self,span):
        self.span=span
        self.initial=[]
        self.value=None
    def add(self,value):
        if self.value is None:
            self.initial.append(value)
            if len(self.initial)==self.span:
                self.value=mean(self.initial)
                self.initial=[]
        else:
            self.value+=(value-self.value)*2/(self.span+1)
        return self.value


@dataclass(frozen=True,slots=True)
class ChannelFrame:
    bar: MarketBar
    available_at: datetime
    variant: str
    upper: float|None
    center: float|None
    lower: float|None
    warmup_bars: int
    pattern: str|None=None
    direction: int|None=None
    h1_ema50: float|None=None
    h1_close: float|None=None


class ChannelTracker:
    """Streaming EMA20 on high, close, low, plus causal H1 EMA50 variant."""
    def __init__(self,instrument,venue,source_id,*,variant="base"):
        if not all(isinstance(x,str) and x.strip() for x in (instrument,venue,source_id)) or variant not in VARIANTS:
            raise ValueError("invalid channel scope or variant")
        self.scope=(instrument,venue,source_id)
        self.variant=variant
        self.previous=None
        self._reset()
    def _reset(self):
        self.ema=tuple(_EMA(20) for _ in range(3))
        self.count=0
        self.h1=_EMA(50)
        self.hour_count=0
        self.last_h1=None
    def push(self,bar):
        if (not isinstance(bar,MarketBar) or (bar.instrument,bar.venue,bar.source_id)!=self.scope
                or bar.timeframe!="5m" or bar.is_closed is not True
                or bar.timestamp.minute%5 or bar.timestamp.second or bar.timestamp.microsecond
                or bar.received_at<bar.timestamp+STEP
                or not all(_num(p) and p>0 for p in (bar.open,bar.high,bar.low,bar.close))):
            raise ValueError("invalid closed M5 evidence or scope")
        prev=self.previous
        if prev is not None:
            if bar.timestamp<=prev.bar.timestamp or bar.received_at<prev.available_at:
                raise ValueError("nonchronological channel evidence")
            if bar.timestamp!=prev.bar.timestamp+STEP:
                self._reset();prev=None
        self.count+=1
        upper,center,lower=(m.add(p) for m,p in zip(self.ema,(bar.high,bar.close,bar.low)))
        # Aggregate only complete aligned H1 bars; incomplete hour cannot
        # become a confirmed H1 sample. Availability follows its closing M5.
        if bar.timestamp.minute==0:
            self.hour_count=1
        elif self.hour_count:
            self.hour_count+=1
        if bar.timestamp.minute==55:
            if self.hour_count==12:
                self.last_h1=bar.close
                self.h1.add(bar.close)
            else:
                self.h1=_EMA(50);self.last_h1=None
            self.hour_count=0
        pattern=direction=None
        if self.count>=100 and prev is not None and prev.warmup_bars>=99:
            a=prev.bar
            inside=bar.high<a.high and bar.low>a.low
            outside=bar.high>a.high and bar.low<a.low
            if inside or outside:
                pattern="inside" if inside else "outside"
                bullish=a.close<a.open and bar.close>bar.open
                bearish=a.close>a.open and bar.close<bar.open
                if a.high<prev.lower and bar.high<lower and (bullish or self.variant=="color_agnostic"):
                    direction=1
                elif a.low>prev.upper and bar.low>upper and (bearish or self.variant=="color_agnostic"):
                    direction=-1
                if direction is not None and self.variant=="h1_trend" and (
                    self.h1.value is None or direction*(self.last_h1-self.h1.value)<=0):
                    direction=None
                if direction is not None and self.variant=="session" and not _session(bar.received_at):
                    direction=None
        frame=ChannelFrame(bar,bar.received_at,self.variant,upper,center,lower,self.count,
                           pattern,direction,self.h1.value,self.last_h1)
        self.previous=frame
        return frame


@dataclass(frozen=True,slots=True)
class Pending:
    signal: ChannelFrame
    trigger: float
    stop: float
    target: float
    eligible_at: datetime
    expires_at: datetime
    initial_risk: float
    spread_multiplier: int


@dataclass(frozen=True,slots=True)
class Position:
    pending: Pending
    entry: float
    entry_at: datetime
    stop: float
    target: float
    target_available_at: datetime
    target_bar_time: datetime


@dataclass(frozen=True,slots=True)
class Transition:
    status: str
    position: Position|None=None
    exit_price: float|None=None
    gross_r: float|None=None
    net_r_6bps: float|None=None
    net_r_12bps: float|None=None
    execution_authorized: bool=False


def _quote(scope,q,multiplier):
    if (not isinstance(q,TickQuote) or (q.instrument,q.source_id)!=scope
            or multiplier not in (1,2) or type(multiplier) is not int
            or not all(_num(v) for v in (q.bid,q.ask)) or not 0<q.bid<=q.ask):
        raise ValueError("invalid quote evidence or scope")
    bid=q.bid;ask=bid+multiplier*(q.ask-bid)
    if not isfinite(ask):
        raise ValueError("unrepresentable spread scenario")
    return bid,ask


def _levels(signal,bid,ask,tick_size,multiplier):
    # Decimal arithmetic rounds the fixed hypothesis to actual tick levels,
    # never toward the signal price. Historical quote precision is not proof
    # of the local broker's traded lot/tick specifications.
    from decimal import ROUND_CEILING,ROUND_FLOOR
    tick=Decimal(str(tick_size))
    hi=Decimal(str(signal.bar.high));lo=Decimal(str(signal.bar.low))
    spread=multiplier*(Decimal(str(ask))-Decimal(str(bid)))
    high=((hi+tick+spread)/tick).to_integral_value(rounding=ROUND_CEILING)*tick
    low=((lo-tick)/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
    return (float(high),float(low)) if signal.direction==1 else (float(low),float(high))


def plan_pending(signal,quote,*,tick_size,spread_multiplier=1):
    """Fixed pending hypothesis from the signal candle's last known quote."""
    if not isinstance(signal,ChannelFrame) or signal.direction not in (-1,1) or not _num(tick_size) or tick_size<=0:
        raise ValueError("valid signal and positive tick size required")
    bid,ask=_quote((signal.bar.instrument,signal.bar.source_id),quote,spread_multiplier)
    close=signal.bar.timestamp+STEP
    expires=close+STEP
    if not signal.bar.timestamp<=quote.timestamp<close or close-quote.timestamp>MAX_QUOTE_AGE or signal.available_at>=expires:
        return None
    trigger,stop=_levels(signal,quote.bid,quote.ask,tick_size,spread_multiplier)
    target=signal.center
    risk=signal.direction*(trigger-stop)
    if (not all(_num(p) and p>0 for p in (trigger,stop,target,risk))
            or ask-bid>.2*risk or signal.direction*(target-trigger)<=0):
        return None
    if signal.variant=="minimum_rr" and signal.direction*(target-trigger)<risk:
        return None
    return Pending(signal,trigger,stop,target,signal.available_at,expires,risk,spread_multiplier)


def trigger_pending(pending,quote):
    s=pending.signal
    bid,ask=_quote((s.bar.instrument,s.bar.source_id),quote,pending.spread_multiplier)
    if quote.timestamp<pending.eligible_at:
        raise ValueError("cannot trigger before signal availability")
    if quote.timestamp>=pending.expires_at:
        return Transition("expired")
    if s.variant=="session" and not _session(quote.timestamp):
        return Transition("rejected_session")
    entry=ask if s.direction==1 else bid
    if s.direction*(entry-pending.trigger)<0:
        return Transition("waiting")
    if ask-bid>.2*pending.initial_risk:
        return Transition("rejected_spread")
    if s.direction*(pending.target-entry)<=0:
        return Transition("rejected_target")
    if s.variant=="minimum_rr" and s.direction*(pending.target-entry)<s.direction*(entry-pending.stop):
        return Transition("rejected_rr")
    return Transition("filled",Position(pending,entry,quote.timestamp,pending.stop,pending.target,
                                      s.available_at,s.bar.timestamp))


def update_target(position,frame):
    """Replace only from a subsequent available completed candle."""
    s=position.pending.signal
    if (not isinstance(frame,ChannelFrame) or
            (frame.bar.instrument,frame.bar.venue,frame.bar.source_id,frame.variant)!=
            (s.bar.instrument,s.bar.venue,s.bar.source_id,s.variant)
            or frame.bar.timestamp<=position.target_bar_time
            or frame.available_at<position.entry_at or frame.available_at<position.target_available_at
            or frame.center is None or not _num(frame.center) or frame.center<=0):
        raise ValueError("invalid subsequent target evidence")
    return replace(position,target=frame.center,target_available_at=frame.available_at,
                   target_bar_time=frame.bar.timestamp)


def review_position(position,quote):
    """Observed quote-side protective event and fixed extra-cost R diagnostics."""
    s=position.pending.signal
    bid,ask=_quote((s.bar.instrument,s.bar.source_id),quote,position.pending.spread_multiplier)
    if quote.timestamp<max(position.entry_at,position.target_available_at):
        raise ValueError("quote precedes protection or target availability")
    price=bid if s.direction==1 else ask
    stop_hit=s.direction*(price-position.stop)<=0
    target_hit=s.direction*(price-position.target)>=0
    if not stop_hit and not target_hit:
        return Transition("open",position)
    gross=s.direction*(price-position.entry)
    risk=position.pending.initial_risk
    return Transition("stop" if stop_hit else "target",None,price,gross/risk,
                      (gross-position.entry*.0006)/risk,(gross-position.entry*.0012)/risk)


def replay_channel_ticks(ticks,*,instrument,venue,source_id,start,end,tick_size,
                         variant="base",spread_multiplier=1):
    """Streaming historical replay; event-clock proxy, not broker execution.

    Fixed 60s gap/edge coverage diagnostic (not a live freshness limit).
    If a gap intersects a pending/filled virtual intent, halt this scope:
    its unresolved exposure cannot be assumed flat. No substitution of
    unknown fills, no capital compounding. Only observed bid bars.
    """
    if (not isinstance(start,datetime) or not isinstance(end,datetime)
            or start.utcoffset()!=timedelta(0) or end.utcoffset()!=timedelta(0)
            or start>=end or any(t.minute%5 or t.second or t.microsecond for t in (start,end))
            or not _num(tick_size) or tick_size<=0
            or type(spread_multiplier) is not int or spread_multiplier not in (1,2)):
        raise ValueError("invalid replay bounds or specifications")
    tracker=ChannelTracker(instrument,venue,source_id,variant=variant)
    events=[]; counts={}
    pending=position=None
    previous=None; bucket=None; prices=None
    blocked_bar=False; halted=False
    tick_count=bar_count=gap_count=signal_count=0
    last_event_at=None
    def log_event(status,at,**fields):
        nonlocal last_event_at
        if last_event_at is not None and at<last_event_at:
            raise ValueError("nonchronological replay event")
        last_event_at=at
        if len(events)>=100_000:
            raise ValueError("replay event limit exceeded; use separate nonoverlapping scopes")
        counts[status]=counts.get(status,0)+1
        events.append(dict(status=status,at=at.isoformat(),**fields))
    def scope_fields(intent):
        return dict(signal_at=intent.signal.available_at.isoformat(),
                    direction=intent.signal.direction,trigger=intent.trigger,
                    initial_risk=intent.initial_risk,stop=intent.stop,target=intent.target)
    for q in ticks:
        _quote((instrument,source_id),q,spread_multiplier)
        if not start<=q.timestamp<end:
            raise ValueError("tick outside explicitly selected replay window")
        if previous is not None and (q.timestamp<previous.timestamp or
                q.timestamp==previous.timestamp and q.sequence<=previous.sequence):
            raise ValueError("nonchronological or duplicate quote")
        tick_count+=1
        ts=q.timestamp;current=ts.replace(minute=ts.minute-ts.minute%5,second=0,microsecond=0)
        gap=previous is not None and ts-previous.timestamp>MAX_QUOTE_AGE
        if gap:
            gap_count+=1
            if not halted and (pending is not None or position is not None):
                intent=pending if pending is not None else position.pending
                log_event("unresolved_quote_gap",ts,**scope_fields(intent),
                          last_observed_at=previous.timestamp.isoformat())
                pending=position=None;halted=True
            tracker=ChannelTracker(instrument,venue,source_id,variant=variant)
            bucket=None;prices=None;blocked_bar=True
        if bucket is not None and current!=bucket:
            close=bucket+STEP
            if not blocked_bar and close-previous.timestamp<=MAX_QUOTE_AGE and current==close:
                frame=tracker.push(MarketBar(instrument,venue,"5m",bucket,close,*prices,source_id=source_id))
                bar_count+=1
                if frame.direction is not None:signal_count+=1
                if not halted:
                    if pending is not None and pending.expires_at<=close:
                        log_event("expired",close,**scope_fields(pending));pending=None
                    if position is not None and frame.center is not None:
                        position=update_target(position,frame)
                        if frame.direction is not None:
                            log_event("signal_ignored_existing_intent",close,direction=frame.direction)
                    elif frame.direction is not None and pending is None:
                        candidate=plan_pending(frame,previous,tick_size=tick_size,spread_multiplier=spread_multiplier)
                        if candidate is None:
                            log_event("signal_rejected",close,direction=frame.direction)
                        else:
                            pending=candidate;log_event("pending",close,**scope_fields(pending))
                    elif frame.direction is not None:
                        log_event("signal_ignored_existing_intent",close,direction=frame.direction)
                elif frame.direction is not None:
                    log_event("signal_ignored_halted_scope",close,direction=frame.direction)
            else:
                tracker=ChannelTracker(instrument,venue,source_id,variant=variant)
            bucket=None;prices=None;blocked_bar=False
        if bucket is None:
            bucket=current
            blocked_bar=blocked_bar or ts-current>MAX_QUOTE_AGE
            prices=[q.bid,q.bid,q.bid,q.bid]
        else:
            prices[1]=max(prices[1],q.bid);prices[2]=min(prices[2],q.bid);prices[3]=q.bid
        if not halted:
            if pending is not None:
                update=trigger_pending(pending,q)
                if update.status!="waiting":
                    fields=scope_fields(pending)
                    if update.position is not None:
                        position=update.position
                        fields["entry"]=position.entry
                    log_event(update.status,ts,**fields);pending=None
            if position is not None:
                update=review_position(position,q)
                if update.status!="open":
                    fields=scope_fields(position.pending)
                    fields.update(entry=position.entry,entry_at=position.entry_at.isoformat(),
                                  exit_price=update.exit_price,gross_r=update.gross_r,
                                  net_r_6bps=update.net_r_6bps,net_r_12bps=update.net_r_12bps,
                                  exit_target=position.target)
                    log_event(update.status,ts,**fields);position=None
        previous=q
    if pending is not None or position is not None:
        intent=pending if pending is not None else position.pending
        log_event("unresolved_window_boundary",end,**scope_fields(intent))
    closed=[e for e in events if e["status"] in ("stop","target")]
    scores={}
    for basis in ("gross_r","net_r_6bps","net_r_12bps"):
        values=[e[basis] for e in closed]
        wins=[v for v in values if v>0];losses=[-v for v in values if v<0]
        scores[basis]=dict(wins=len(wins),losses=len(losses),breakevens=len(values)-len(wins)-len(losses),
                           win_rate=len(wins)/len(values) if values else None,
                           cumulative_r=fsum(values),mean_r=mean(values) if values else None,
                           profit_factor=fsum(wins)/fsum(losses) if losses else None,
                           profit_factor_status="FINITE" if losses else
                           "NO_LOSSES" if wins else "NO_WINS_OR_LOSSES" if values else "NO_TRADES")
    return dict(variant=variant,instrument=instrument,venue=venue,source_id=source_id,
                start=start.isoformat(),end=end.isoformat(),tick_count=tick_count,
                completed_bid_bars=bar_count,gap_count_gt_60s=gap_count,signals=signal_count,
                event_counts=counts,events=events,closed_trades=len(closed),
                closed_only_scorecard=scores,scorecard_basis="resolved subset only, no account equity or unknown-outcome imputation",
                halted_after_unresolved=halted,
                unresolved=counts.get("unresolved_quote_gap",0)+counts.get("unresolved_window_boundary",0),
                coverage_rule="60s max observed gap and bar-edge lateness; not evidence of complete broker history",
                costs_basis="observed quote sides plus 6/12bps hypothetical extra round-trip cost; carry not verified",
                risk_unit="intended price stop-distance R; no actual lot or equity",
                spread_multiplier=spread_multiplier,execution_authorized=False,promotion_allowed=False)
