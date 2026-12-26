"""Public research data only; no authentication or trading endpoints."""
import json, urllib.request, urllib.parse, hashlib, time
from datetime import datetime, timezone

STEP=900000
def get(url,params):
    with urllib.request.urlopen(url+"?"+urllib.parse.urlencode(params),timeout=30) as response:
        raw=response.read()
    return json.loads(raw),hashlib.sha256(raw).hexdigest()

def fetch(provider,symbol,start,end):
    if start%STEP or end%STEP or end<=start or end>int(time.time()*1000):
        raise ValueError("invalid completed UTC interval")
    rows=[]; provenance=[]
    for lo in range(start,end,500*STEP):
        hi=min(end,lo+500*STEP)
        if provider=="binance":
            url="https://fapi.binance.com/fapi/v1/klines"
            data,digest=get(url,dict(symbol=symbol,interval="15m",startTime=lo,endTime=hi-1,limit=500))
            page=data
        elif provider=="bybit":
            url="https://api.bybit.com/v5/market/kline"
            data,digest=get(url,dict(category="linear",symbol=symbol,interval=15,start=lo,end=hi-1,limit=500))
            if data["retCode"]!=0: raise ValueError(data["retMsg"])
            page=sorted(data["result"]["list"],key=lambda x:int(x[0]))
        else: raise ValueError("unsupported provider")
        if [int(x[0]) for x in page]!=list(range(lo,hi,STEP)):
            raise ValueError("missing, duplicate or unordered bars")
        for x in page:
            o,h,l,c,v=map(float,x[1:6])
            import math
            if not all(map(math.isfinite,(o,h,l,c,v))) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
                raise ValueError("invalid OHLCV")
        rows.extend(page)
        provenance.append(dict(provider=provider,url=url,symbol=symbol,start=lo,end=hi,sha256=digest,retrieved_at=datetime.now(timezone.utc).isoformat()))
        time.sleep(.25)
    return rows,provenance
