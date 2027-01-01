"""Advisory, dated quote-calendar gap attribution; never relaxes bar or order gates."""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit
import re

from .poi_development import ArchiveQuotes, BAR_MAX_GAP, _ms, _stamp


@dataclass(frozen=True, slots=True)
class QuoteCalendarInterval:
    """Caller-reviewed dated quote schedule, not a recurring liquidity session.

    The source digest is a provenance reference, not an attestation. Callers must
    independently verify it against the original dated quote calendar, including
    holidays and the historical server-clock mapping. All times are explicit UTC.
    """
    instrument: str
    venue: str
    source_id: str
    start: datetime
    end: datetime
    available_at: datetime
    state: str
    source_url: str
    source_sha256: str

    def __post_init__(self):
        if (not all(isinstance(x,str) and x.strip() for x in
                    (self.instrument,self.venue,self.source_id))
                or not all(isinstance(x,datetime) for x in
                           (self.start,self.end,self.available_at))
                or not _ms(self.available_at)<=_ms(self.start)<_ms(self.end)
                or self.state not in ("open","closed")
                or not isinstance(self.source_sha256,str)
                or re.fullmatch("[0-9a-f]{64}",self.source_sha256) is None
                or not isinstance(self.source_url,str)):
            raise ValueError("invalid or late quote calendar evidence")
        url=urlsplit(self.source_url)
        if url.scheme!="https" or not url.hostname or url.username or url.password:
            raise ValueError("invalid calendar source URL")


def review_quote_gaps(archive: ArchiveQuotes, intervals=()):
    """Partition observed >60s gaps against explicit dated quote schedule evidence.

    No quote in a documented open window is an observed coverage deficit, not
    proof of an outage. A quoted instant contradicting a closed interval makes
    that whole interval unknown. No interpolation, schedule extrapolation,
    market-hours assumption or trade authority is introduced.
    """
    import numpy as np
    if type(archive) is not ArchiveQuotes:
        raise ValueError("validated archive required")
    scope=(archive.instrument,archive.venue,archive.source_id)
    calendar=[]
    for e in intervals:
        if len(calendar)>=10000:
            raise ValueError("calendar interval limit exceeded")
        if type(e) is not QuoteCalendarInterval or (e.instrument,e.venue,e.source_id)!=scope:
            raise ValueError("calendar scope mismatch")
        calendar.append(e)
    calendar.sort(key=lambda e:e.start)
    if any(a.end>b.start for a,b in zip(calendar,calendar[1:])):
        raise ValueError("overlapping quote calendar evidence")

    applicable=[]
    conflicts=0
    for e in calendar:
        left=max(archive.start,_ms(e.start));right=min(archive.end,_ms(e.end))
        if left>=right:
            continue
        conflict=e.state=="closed" and archive.index(left)<archive.index(right)
        conflicts+=int(conflict)
        applicable.append((left,right,e,conflict))

    ends=[right for _,right,_,_ in applicable]
    times=archive.times
    gaps=[]
    totals=Counter()
    def add(kind,start,end):
        # Half-open span of absent millisecond timestamps; observed endpoints
        # are excluded. Threshold is applied to the original elapsed interval.
        if start>=end:
            return
        segments=[]
        def segment(left,right,state,e=None):
            if left>=right:
                return
            span=right-left
            totals[state]+=span
            segments.append(dict(start_utc=_stamp(left).isoformat(),end_utc=_stamp(right).isoformat(),
                                 milliseconds=span,state=state,source_sha256=e.source_sha256 if e else None))
        cursor=start
        for i in range(bisect_right(ends,cursor),len(applicable)):
            left,right,e,conflict=applicable[i]
            if left>=end:break
            lo=max(cursor,left);hi=min(end,right)
            segment(cursor,lo,"unknown")
            segment(lo,hi,"unknown" if conflict else "documented_closed" if e.state=="closed"
                    else "expected_quotes_missing",e)
            cursor=hi
        segment(cursor,end,"unknown")
        states={s["state"] for s in segments}
        gaps.append(dict(kind=kind,start_utc=_stamp(start).isoformat(),end_utc=_stamp(end).isoformat(),
                         classification=next(iter(states)) if len(states)==1 else "mixed",
                         milliseconds=end-start,segments=segments))
    if not len(times):
        add("empty_archive",archive.start,archive.end)
    else:
        first,last=int(times[0]),int(times[-1])
        if first-archive.start>BAR_MAX_GAP:add("leading",archive.start,first)
        for i in np.flatnonzero(np.diff(times)>BAR_MAX_GAP):
            add("internal",int(times[i])+1,int(times[i+1]))
        if archive.end-last>BAR_MAX_GAP:add("trailing",last+1,archive.end)
    return dict(instrument=archive.instrument,venue=archive.venue,source_id=archive.source_id,
                quote_source_sha256=archive.file_sha256,threshold_ms=BAR_MAX_GAP,
                calendar_status="dated_evidence_supplied" if applicable else "unavailable",
                calendar_conflicts=conflicts,
                calendar_evidence=[dict(start_utc=e.start.isoformat(),end_utc=e.end.isoformat(),
                                        available_at=e.available_at.isoformat(),state=e.state,
                                        source_url=e.source_url,source_sha256=e.source_sha256,
                                        contradicted_by_quotes=conflict)
                                   for _,_,e,conflict in applicable],
                gap_count=len(gaps),milliseconds_by_state=dict(totals),gaps=gaps,
                outage_confirmed=False,bar_eligibility_changed=False,
                execution_authorized=False,promotion_allowed=False)
