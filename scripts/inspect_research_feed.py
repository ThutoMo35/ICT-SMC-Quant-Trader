"""Inspect an explicitly supplied locally exported canonical research feed."""
import argparse,json
from datetime import datetime,timezone
from ict_smc_quant.interoperability import JsonResearchFeed,ingest,advisory_evidence
from ict_smc_quant.integrated_research import assess

def main():
    p=argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--instrument",required=True)
    p.add_argument("--venue",required=True)
    p.add_argument("--as-of",type=datetime.fromisoformat,default=datetime.now(timezone.utc))
    p.add_argument("--trusted-source",action="append",default=[])
    a=p.parse_args()
    feed=JsonResearchFeed(a.file)
    bars=feed.bars(as_of=a.as_of,instrument=a.instrument,venue=a.venue)
    events=ingest(feed,as_of=a.as_of)
    evidence,receipt=advisory_evidence(events,instrument=a.instrument,venue=a.venue,timeframe="15m",
                                      as_of=a.as_of,trusted_sources=a.trusted_source)
    result=assess(bars,as_of=a.as_of,advisory=evidence)
    print(json.dumps(dict(bars=len(bars),scope=[a.instrument,a.venue,"15m"],external_intelligence=receipt,
          structure=result["technical"]["structure"],assessment=result["assessment"],execution_authorized=False),indent=2))
if __name__=="__main__":main()
