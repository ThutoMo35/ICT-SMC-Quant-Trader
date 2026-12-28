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


def test_json_feed_bars_and_numeric_advisory(tmp_path):
    import json
    from ict_smc_quant.interoperability import JsonResearchFeed,advisory_evidence
    bar=EventEnvelope("market_bar","Export","BTCUSDT","SIM","15m",T,{
        "timestamp":(T-timedelta(minutes=15)).isoformat(),"open":100,"high":101,"low":99,"close":100,
        "volume":20,"volume_type":"exchange_traded","is_closed":True})
    thesis=EventEnvelope("market_evidence","Calendar","BTCUSDT","SIM","M15",T,
                         {"family":"macro","root_id":"release-1","direction":-1,"observed_at":T.isoformat()})
    file=tmp_path/"feed.json";file.write_text(json.dumps([json.loads(e.encode()) for e in (bar,thesis)]))
    feed=JsonResearchFeed(file)
    rows=feed.bars(as_of=T,instrument="BTCUSDT",venue="SIM")
    assert len(rows)==1 and rows[0].source_id==bar.event_id
    events=ingest(feed,as_of=T)
    accepted,result=advisory_evidence(events,instrument="BTCUSDT",venue="SIM",timeframe="15m",as_of=T,trusted_sources=["Calendar"])
    assert len(accepted)==1 and accepted[0].direction==-1 and not result["execution_authorized"]
    assert not advisory_evidence(events,instrument="BTCUSDT",venue="SIM",timeframe="15m",as_of=T)[0]
    stale=replace(thesis,payload={**thesis.payload,"observed_at":(T-timedelta(hours=1)).isoformat()})
    injected=replace(thesis,payload={**thesis.payload,"command":"buy"})
    wrong=replace(thesis,venue="OTHER")
    accepted,result=advisory_evidence([stale,injected,wrong],instrument="BTCUSDT",venue="SIM",timeframe="15m",as_of=T,trusted_sources=["Calendar"])
    assert not accepted
    assert {x["reason"] for x in result["rejected"]}=={"scope_mismatch","invalid_evidence_schema","stale_or_invalid_time"}

def test_feed_premature_duplicate_and_future_bars(tmp_path):
    import json
    from ict_smc_quant.interoperability import JsonResearchFeed
    payload={"timestamp":(T-timedelta(minutes=15)).isoformat(),"open":100,"high":101,"low":99,"close":100,"volume":0,"volume_type":"unknown","is_closed":True}
    row=EventEnvelope("market_bar","Export","BTCUSDT","SIM","15m",T,payload)
    p=tmp_path/"feed.json"
    def load(rows):
        p.write_text(json.dumps([json.loads(x.encode()) for x in rows]))
        return JsonResearchFeed(p)
    with pytest.raises(ValueError,match="premature"):
        load([replace(row,available_at=T-timedelta(seconds=1))]).bars(as_of=T,instrument="BTCUSDT",venue="SIM")
    with pytest.raises(ValueError,match="duplicate"):
        load([row,row]).bars(as_of=T,instrument="BTCUSDT",venue="SIM")
    assert not load([replace(row,available_at=T+timedelta(seconds=1))]).bars(as_of=T,instrument="BTCUSDT",venue="SIM")
