from datetime import datetime, timezone, timedelta
from dataclasses import replace
import pytest
from ict_smc_quant.interoperability import EventEnvelope, ingest

T=datetime(2026,1,1,tzinfo=timezone.utc)
E=EventEnvelope("feature","test","BTCUSDT","SIM","15m",T,{"value":1})

class Adapter:
    def __init__(self, rows): self.rows=rows
    def events(self, *, as_of): return iter(self.rows)

def test_roundtrip():
    assert EventEnvelope.decode(E.encode())==E
    assert EventEnvelope.decode(E.encode()).event_id==E.event_id

def test_dedup_and_order():
    old=replace(E,available_at=T-timedelta(minutes=15))
    assert ingest(Adapter([E,old,E]),as_of=T)==[old,E]

def test_future_and_invalid_payload():
    with pytest.raises(ValueError):
        ingest(Adapter([replace(E,available_at=T+timedelta(seconds=1))]),as_of=T)
    with pytest.raises(ValueError):
        replace(E,payload={"value":float("nan")}).encode()
    with pytest.raises(ValueError):
        replace(E,version=2).encode()
