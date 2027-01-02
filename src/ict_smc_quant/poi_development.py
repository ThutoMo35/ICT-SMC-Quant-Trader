"""Frozen, offline POI historical episode driver; no broker or live authority."""
from array import array
from bisect import bisect_right
from collections import Counter
from datetime import datetime,timezone,timedelta
from math import fsum,isfinite
import re

from .contracts import MarketBar
from .data_pipeline import aggregate_closed_utc,timeframe_seconds
from .poi_sequence import poi_entry_sequence,POI_PAIRS,LTF_CONTEXT_BARS,HTF_CONTEXT_BARS
from .quote_exit_replay import replay_poi_limit
from .spread_forecast import TimedSpreadQuote
from .tick_data import TickQuote

RULE="poi-quote-development-v1"
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)
MS=timedelta(milliseconds=1)
STEP=300_000
BAR_MAX_GAP=60_000
ANCHOR_MAX_GAP=5_000
MAX_TICKS=12_000_000
MAX_MONTH_MS=32*86400000
SCENARIOS={"base":(1,1),"cost_stress":(1,2),"spread_stress":(2,1),"combined_stress":(2,2)}
CLOSED={"stop","target","time_exit"}


def _ms(value):
    if value.utcoffset()!=timedelta(0) or value.microsecond%1000:
        raise ValueError("UTC millisecond evidence required")
    return (value-EPOCH)//MS


def _stamp(ms):
    return EPOCH+int(ms)*MS


class ArchiveQuotes:
    """Compact arrays preserving original file sequence and exact timestamps."""
    def __init__(self, quotes, *, instrument,venue,source_id,file_sha256,start,end):
        import numpy as np
        self.instrument=instrument;self.venue=venue;self.source_id=source_id
        self.file_sha256=file_sha256;self.start=_ms(start);self.end=_ms(end)
        if (not all(isinstance(x,str) and x.strip() for x in (instrument,venue,source_id))
                or not isinstance(file_sha256,str) or re.fullmatch("[a-f0-9]{64}",file_sha256) is None
                or self.start%STEP or self.end%STEP or not 0<self.end-self.start<=MAX_MONTH_MS):
            raise ValueError("invalid archive scope")
        times=array("q");bids=array("d");asks=array("d")
        for i,q in enumerate(quotes):
            if (i>=MAX_TICKS or type(q) is not TickQuote or type(q.sequence) is not int or q.sequence!=i
                    or (q.instrument,q.source_id,q.source_file_sha256)!=(instrument,source_id,file_sha256)):
                raise ValueError("invalid archive order or scope")
            event=_ms(q.timestamp)
            if not self.start<=event<self.end or (times and event<=times[-1]):
                raise ValueError("invalid archive clock or ambiguous event order")
            times.append(event);bids.append(q.bid);asks.append(q.ask)
        self.times=np.frombuffer(times,dtype=np.int64);self.bids=np.frombuffer(bids,dtype=np.float64)
        self.asks=np.frombuffer(asks,dtype=np.float64)
        for x in (self.times,self.bids,self.asks):x.flags.writeable=False

    def index(self,event):
        return int(self.times.searchsorted(event,side="left"))

    def receipt(self,i):
        event=_stamp(self.times[i])
        q=TickQuote(self.instrument,self.source_id,event,float(self.bids[i]),float(self.asks[i]),
                    0.,0.,int(i),self.file_sha256)
        return TimedSpreadQuote(q,self.venue,event,"archive_event_time_assumption")

    def observations(self,i,end):
        # Include time to the horizon plus the maximum allowed next event,
        # never synthesize quotes outside the source month.
        j=int(self.times.searchsorted(end,side="right"))
        return (self.receipt(k) for k in range(i,j))


def build_frames(archive):
    """Causal M5 bid OHLC, then strict UTC aggregate of fully covered bins.

    End coverage is checked using only quotes before the bar closes.
    The incoming quote gap is checked at the new bar, never retroactively.
    The UTC higher frames are offline research conventions, not native CFD bars.
    """
    import numpy as np
    t,b=archive.times,archive.bids
    bars=[]
    for start in range(archive.start,archive.end,STEP):
        end=start+STEP;i=archive.index(start);j=archive.index(end)
        if i==j or t[i]-start>BAR_MAX_GAP or end-t[j-1]>BAR_MAX_GAP:
            continue
        if (i and t[i]-t[i-1]>BAR_MAX_GAP) or np.any(np.diff(t[i:j])>BAR_MAX_GAP):
            continue
        x=b[i:j]
        bars.append(MarketBar(archive.instrument,archive.venue,"M5",_stamp(start),_stamp(end),
                              float(x[0]),float(x.max()),float(x.min()),float(x[-1]),
                              source_id=archive.source_id+":"+archive.file_sha256))
    return dict(M5=bars,**{tf:aggregate_closed_utc(bars,tf,as_of=_stamp(archive.end))
                           for tf in ("M15","H1","H4","D1")})


def _metrics(outcomes):
    values=[o["net_bps"] for o in outcomes];rs=[o["net_r"] for o in outcomes]
    if any(not isfinite(v) for v in values+rs):raise ValueError("invalid closed outcome")
    n=len(values);wins=fsum(v for v in values if v>0);loss=-fsum(v for v in values if v<0)
    return dict(trades=n,mean_net_bps=fsum(values)/n if n else None,
                mean_net_r=fsum(rs)/n if n else None,win_rate=sum(v>0 for v in values)/n if n else None,
                profit_factor=wins/loss if loss else None,
                profit_factor_status="defined" if loss else "undefined_no_losses" if n else "undefined_no_trades")


def summarize(rows):
    shared=[r for r in rows if r["status"]=="replay"]
    matched=[r for r in shared if all(r["scenarios"][s]["status"] in CLOSED for s in SCENARIOS)]
    per={}
    for s in SCENARIOS:
        outcomes=[r["scenarios"][s] for r in shared]
        per[s]=dict(dispositions=dict(Counter(o["status"] for o in outcomes)),
                    own_closed=_metrics([o for o in outcomes if o["status"] in CLOSED]),
                    matched_closed=_metrics([r["scenarios"][s] for r in matched]))
    return dict(calendar_closes=len(rows),dispositions=dict(Counter(r["status"] for r in rows)),
                abstention_reasons=dict(Counter(r["reason"] for r in rows if r["status"]=="abstain")),
                protection_abstention_reasons=dict(Counter(r["reason"] for r in rows if r["status"]=="protection_abstain")),
                replay_episodes=len(shared),matched_closed_count=len(matched),scenarios=per)


def evaluate_pair(archive,frames,higher_tf,lower_tf):
    """Every calendar close in scope, with a common nonoverlap window."""
    if (higher_tf,lower_tf) not in POI_PAIRS:raise ValueError("unregistered pair")
    h,l=frames[higher_tf],frames[lower_tf]
    hclose=[_ms(b.received_at) for b in h];lclose=[_ms(b.received_at) for b in l]
    if any(a>=b for v in (hclose,lclose) for a,b in zip(v,v[1:])):
        raise ValueError("nonchronological frame receipts")
    step=timeframe_seconds(lower_tf)*1000
    # Calendar grid begins at the first full interval within the archive.
    first=((archive.start+step-1)//step+1)*step
    rows=[];seen=set();blocked_until=archive.start
    for close in range(first,archive.end+1,step):
        row=dict(close_utc=_stamp(close).isoformat(),status="missing_lower_bar")
        rows.append(row)
        li=bisect_right(lclose,close);hi=bisect_right(hclose,close)
        if not li or lclose[li-1]!=close:continue
        # Extra higher bars preserve the earlier context at any pivot in the
        # bounded LTF history. Never expose a future receipt to the detector.
        lower=l[max(0,li-LTF_CONTEXT_BARS):li]
        higher=h[max(0,hi-HTF_CONTEXT_BARS-LTF_CONTEXT_BARS):hi]
        initial=poi_entry_sequence(higher,lower,as_of=_stamp(close),higher_tf=higher_tf,lower_tf=lower_tf)
        if initial["status"]!="shadow_sequence":
            row.update(status="abstain",reason=initial["reason"]);continue
        sid=initial["sequence_id"];row["sequence_id"]=sid
        if sid in seen:
            row["status"]="duplicate_sequence";continue
        seen.add(sid)
        if close<=blocked_until:
            row["status"]="overlapping_episode";continue
        qi=archive.index(close)
        if qi>=len(archive.times) or archive.times[qi]-close>ANCHOR_MAX_GAP:
            row["status"]="missing_fresh_anchor";continue
        anchor=archive.receipt(qi);decision=anchor.received_at
        cap=initial["entry_midpoint"]*.0002
        candidate=poi_entry_sequence(higher,lower,as_of=decision,higher_tf=higher_tf,lower_tf=lower_tf,
                                     quote=anchor,max_spread=cap,extra_cost_bps=6.)
        if candidate.get("sequence_id")!=sid or candidate["status"]!="shadow_sequence":
            row["status"]="changed_sequence_at_anchor";continue
        protection=candidate["protection_review"]
        row["anchor_at"]=decision.isoformat()
        if protection["status"]!="shadow_protection":
            row.update(status="protection_abstain",reason=protection["reason"]);continue
        blocked_until=_ms(decision)+4*step+ANCHOR_MAX_GAP
        results={}
        for name,(spread,cost) in SCENARIOS.items():
            results[name]=replay_poi_limit(candidate,anchor,archive.observations(qi+1,blocked_until),
                                           spread_multiplier=spread,cost_multiplier=cost)
        row.update(status="replay",common_episode_end=_stamp(blocked_until).isoformat(),scenarios=results)
    return dict(higher_tf=higher_tf,lower_tf=lower_tf,summary=summarize(rows),rows=rows)


def run_archive(archive):
    frames=build_frames(archive)
    return dict(rule_version=RULE,instrument=archive.instrument,venue=archive.venue,
                source_id=archive.source_id,source_sha256=archive.file_sha256,
                start_utc=_stamp(archive.start).isoformat(),end_utc=_stamp(archive.end).isoformat(),
                receipt_basis="archive_event_time_assumption",tick_count=len(archive.times),
                completed_bid_bars={tf:len(b) for tf,b in frames.items()},
                pairs=[evaluate_pair(archive,frames,h,l) for h,l in POI_PAIRS],
                execution_authorized=False,promotion_allowed=False)
