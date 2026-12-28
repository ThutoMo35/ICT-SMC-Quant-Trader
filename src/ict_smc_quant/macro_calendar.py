"""Economic release snapshot notes and conservative paper-only blackout.

Provider data is an observation, not authentication, a market forecast or
broker authorization. Input is the observed Impact Economic Calendar response
wrapped with its actual retrieval time. Unknown impact blocks near release.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from hashlib import sha256
import json

CURRENCY_COUNTRY={"USD":"US","EUR":"EU","GBP":"GB","JPY":"JP","AUD":"AU","NZD":"NZ","CAD":"CA","CHF":"CH"}
HIGH_TERMS=("cpi","consumer price","nonfarm","non-farm","payroll","interest rate decision",
            "rate decision","fomc","central bank rate","gdp","gross domestic product","core pce",
            "personal consumption expenditures","unemployment rate")


def _utc(s):
    t=datetime.fromisoformat(s)
    if t.utcoffset()!=timedelta(0):
        raise ValueError("explicit UTC timestamp required")
    return t


def _countries(symbol):
    s=symbol.upper()
    if s in ("BTCUSDT","ETHUSDT","XRPUSDT","XAUUSD","XAGUSD"):
        return {"US"}
    if len(s)==6 and s[:3] in CURRENCY_COUNTRY and s[3:] in CURRENCY_COUNTRY:
        return {CURRENCY_COUNTRY[s[:3]], CURRENCY_COUNTRY[s[3:]]}
    return set()


def calendar_context(snapshot, *, as_of, instrument):
    result=dict(status="unavailable",paper_review_clear=False,calendar_verified=False,
                news_clear_for_live=False,execution_authorized=False,events=[],blackout=[])
    try:
        if as_of.utcoffset()!=timedelta(0) or not isinstance(snapshot,dict):
            return result
        countries=_countries(instrument)
        if not countries or snapshot.get("provider")!="impact_economic_calendar":
            return result
        retrieved=_utc(snapshot["retrieved_at"])
        if not retrieved<=as_of<=retrieved+timedelta(minutes=15):
            return dict(result,status="stale_or_future_calendar")
        data=snapshot["data"]; covered=set(snapshot["requested_countries"])
        start=datetime.fromisoformat(data["start_date"]).replace(tzinfo=timezone.utc)
        end=datetime.fromisoformat(data["end_date"]).replace(tzinfo=timezone.utc)+timedelta(days=1)
        if not countries<=covered or not start<=as_of-timedelta(minutes=30) or end<=as_of+timedelta(minutes=30):
            return dict(result,status="insufficient_calendar_coverage")
        events=data["releases"]
        if type(data["count"]) is not int or data["count"]!=len(events):
            return dict(result,status="incomplete_calendar")
        digest=sha256(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        seen=set(); notes=[]; blackout=[]
        for e in events:
            t=_utc(e["time_utc"]); eid=e["release_id"]; name=e["name"]; country=e["country"]
            if (not isinstance(eid,str) or not eid or eid in seen or not isinstance(name,str)
                 or not start<=t<end or country not in covered):
                return dict(result,status="invalid_calendar_event")
            seen.add(eid)
            if country not in countries:
                continue
            # Provider's response has no severity; high-impact is an explicitly
            # conservative local name classifier, unknown does not mean low.
            severity="high_name_proxy" if any(k in name.lower() for k in HIGH_TERMS) else "unknown"
            actual=e.get("actual"); estimate=e.get("consensus_forecast")
            # Never expose future prints as known at this decision.
            released=e.get("status")=="released" and t<=retrieved
            if not released:actual=None
            vals=(actual,estimate)
            if any(v is not None and (type(v) not in (float,int) or not isfinite(v)) for v in vals):
                return dict(result,status="invalid_calendar_value")
            surprise=actual-estimate if actual is not None and estimate is not None else None
            note=dict(release_id=eid,name=name,time_utc=t.isoformat(),country=country,
                      impact=severity,actual=actual,forecast=estimate,surprise=surprise,
                      released=released,direction="not_inferred",known_at=retrieved.isoformat())
            notes.append(note)
            # All relevant event types have unknown or potentially high impact.
            # Abstain if they are within the conservative ±30 min window.
            if abs((t-as_of).total_seconds())<=1800:
                blackout.append(note)
        return dict(result,status="provider_observation",provider=snapshot["provider"],
                    snapshot_sha256=digest,events=notes,blackout=blackout,
                    paper_review_clear=not blackout,
                    limitation="provider observation only; severity name proxy and actual/forecast surprise are not forecasts")
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        return result
