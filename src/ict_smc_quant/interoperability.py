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
    for event in adapter.events(as_of=as_of):
        if event.available_at>as_of:
            raise ValueError("future event")
        unique[event.event_id]=event
    return sorted(unique.values(),key=lambda e:(e.available_at,e.event_id))
