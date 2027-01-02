"""Portable JSON event boundary for research and paper integrations."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Protocol, Iterable

@dataclass(frozen=True)
class EventEnvelope:
    kind: str
    source: str
    instrument: str
    venue: str
    timeframe: str
    available_at: datetime
    payload: dict
    parents: tuple[str,...] = ()
    version: int = 1

    def encode(self):
        if self.version != 1 or self.available_at.utcoffset() is None:
            raise ValueError("unsupported schema or naive timestamp")
        if not all(isinstance(x,str) and x.strip() for x in
                   (self.kind,self.source,self.instrument,self.venue,self.timeframe,*self.parents)):
            raise ValueError("missing event identity")
        if not isinstance(self.payload,dict):
            raise ValueError("payload must be object")
        return json.dumps(dict(kind=self.kind,source=self.source,instrument=self.instrument,
            venue=self.venue,timeframe=self.timeframe,
            available_at=self.available_at.astimezone(timezone.utc).isoformat(),
            payload=self.payload,parents=list(self.parents),version=self.version),
            sort_keys=True,separators=(",",":"),allow_nan=False)

    @property
    def event_id(self):
        return sha256(self.encode().encode()).hexdigest()

    @classmethod
    def decode(cls, raw):
        data=json.loads(raw)
        data["available_at"]=datetime.fromisoformat(data["available_at"])
        data["parents"]=tuple(data["parents"])
        event=cls(**data)
        event.encode()
        return event

class ReadOnlyAdapter(Protocol):
    def events(self, *, as_of: datetime) -> Iterable[EventEnvelope]: ...

def ingest(adapter: ReadOnlyAdapter, *, as_of: datetime):
    if as_of.utcoffset() is None:
        raise ValueError("timezone required")
    unique={}
    for i,event in enumerate(adapter.events(as_of=as_of)):
        if i>=1024 or type(event) is not EventEnvelope or len(event.encode())>65536:
            raise ValueError("invalid or unbounded event stream")
        if event.available_at>as_of:
            raise ValueError("future event")
        unique[event.event_id]=event
    return sorted(unique.values(),key=lambda e:(e.available_at,e.event_id))


def advisory_evidence(events, *, instrument, venue, timeframe, as_of, trusted_sources=()):
    """Explicit-source, time-scoped directional context only; no executable payload.

    Source allowlisting identifies an operator-selected feed, not independent
    truth. Its evidence cannot supply a forecast, increase sizing, or authorize
    execution. Opposing fresh evidence may cause conservative abstention.
    """
    from datetime import timedelta
    from .cross_strategy_inference import Evidence
    from .data_pipeline import timeframe_seconds
    if isinstance(trusted_sources,str):raise ValueError("explicit source collection required")
    trusted_sources=frozenset(trusted_sources)
    families={"macro","flow","sentiment","technical","positioning","regime"}
    accepted=[];rejected=[]
    for e in events:
        if e.kind!="market_evidence":continue
        try:scope_match=(e.instrument,e.venue)==(instrument,venue) and timeframe_seconds(e.timeframe)==timeframe_seconds(timeframe)
        except ValueError:scope_match=False
        if not scope_match:
            rejected.append({"id":e.event_id,"reason":"scope_mismatch"});continue
        if e.source not in trusted_sources:
            rejected.append({"id":e.event_id,"reason":"source_not_allowlisted"});continue
        p=e.payload
        if (set(p)!={"family","root_id","direction","observed_at"}
            or not isinstance(p.get("family"),str) or p["family"] not in families or not isinstance(p.get("root_id"),str)
            or not p["root_id"].strip() or type(p.get("direction")) is not int
            or p["direction"] not in (-1,1)):
            rejected.append({"id":e.event_id,"reason":"invalid_evidence_schema"});continue
        try:
            observed=datetime.fromisoformat(p["observed_at"])
            valid=observed.utcoffset()==timedelta(0) and e.available_at.utcoffset()==timedelta(0) and as_of-timedelta(minutes=15)<=observed<=e.available_at<=as_of
        except (TypeError,ValueError,AttributeError):
            valid=False
        if not valid:
            rejected.append({"id":e.event_id,"reason":"stale_or_invalid_time"});continue
        accepted.append(Evidence(e.event_id,"external_"+p["family"],p["root_id"],instrument,venue,
                                 p["direction"],e.available_at))
    return accepted,{"accepted_ids":[e.event_id for e in accepted],"rejected":rejected,"execution_authorized":False}


class JsonResearchFeed:
    """Bounded local, explicitly supplied JSON event export; no connector credentials."""
    def __init__(self,path):
        from pathlib import Path
        file=Path(path)
        if not file.is_file() or file.is_symlink() or file.stat().st_size>4*1024*1024:
            raise ValueError("invalid research export")
        data=json.loads(file.read_text(encoding="utf-8"))
        if type(data) is not list or len(data)>4096:raise ValueError("expected bounded event list")
        self.rows=tuple(EventEnvelope.decode(json.dumps(row,allow_nan=False)) for row in data)

    def events(self, *, as_of):
        return (e for e in self.rows if e.kind!="market_bar" and e.available_at<=as_of)

    def bars(self, *, as_of, instrument, venue, timeframe="15m"):
        from .contracts import MarketBar
        from .data_pipeline import timeframe_seconds
        from datetime import timedelta
        out=[]
        for e in self.rows:
            if e.kind!="market_bar" or e.available_at>as_of:continue
            if (e.instrument,e.venue,e.timeframe)!=(instrument,venue,timeframe):continue
            p=e.payload
            if set(p)!={"timestamp","open","high","low","close","volume","volume_type","is_closed"} or p["is_closed"] is not True:
                raise ValueError("invalid market bar payload")
            timestamp=datetime.fromisoformat(p["timestamp"])
            if timestamp+timedelta(seconds=timeframe_seconds(timeframe))>e.available_at:
                raise ValueError("premature bar receipt")
            if any(type(p[k]) not in (float,int) for k in ("open","high","low","close","volume")):
                raise ValueError("numeric bar fields required")
            b=MarketBar(instrument,venue,timeframe,timestamp,e.available_at,p["open"],p["high"],p["low"],p["close"],p["volume"],p["volume_type"],True,e.event_id)
            if min(b.open,b.high,b.low,b.close)<=0:raise ValueError("nonpositive price")
            out.append(b)
        if len({b.timestamp for b in out})!=len(out):raise ValueError("duplicate market bar")
        return sorted(out,key=lambda b:b.timestamp)
