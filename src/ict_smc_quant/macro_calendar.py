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


def _primary_calendar_context(snapshot, *, as_of, instrument):
    result=dict(status="unavailable",paper_review_clear=False,calendar_verified=False,
                news_clear_for_live=False,execution_authorized=False,events=[],blackout=[])
    if isinstance(snapshot, dict) and snapshot.get("provider") == "macro_calendar_vintages":
        try:
            from .macro_vintages import observed_receipts, enrich_notes
            receipts = observed_receipts(snapshot, as_of)
            if not receipts:
                return dict(result, status="calendar_vintage_unavailable")
            context = _primary_calendar_context(receipts[-1]["snapshot"], as_of=as_of, instrument=instrument)
            if context["status"] == "provider_observation":
                enrich_notes(context["events"], receipts)
                context["vintage_receipt_sha256"] = [r["receipt_sha256"] for r in receipts]
                context["vintage_status"] = "local_observations_not_attested"
            return context
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
            return dict(result, status="invalid_calendar_vintage")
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
            previous=e.get("previous")
            revised=e.get("previous_revised_to") if released else None
            vals=(actual,estimate,previous,revised)
            if any(v is not None and (type(v) not in (float,int) or not isfinite(v)) for v in vals):
                return dict(result,status="invalid_calendar_value")
            difference=actual-estimate if actual is not None and estimate is not None else None
            if difference is not None and not isfinite(difference):
                return dict(result,status="invalid_calendar_value")
            note=dict(release_id=eid,name=name,time_utc=t.isoformat(),country=country,
                      impact=severity,actual=actual,forecast=estimate,surprise=None,
                      reported_difference=difference,previous=previous,previous_revised_to=revised,
                      surprise_status="forecast_vintage_missing" if released else "release_not_observed",
                      first_print_verified=False,
                      released=released,direction="not_inferred",known_at=retrieved.isoformat())
            notes.append(note)
            # All relevant event types have unknown or potentially high impact.
            # Abstain if they are within the conservative ±30 min window.
            if abs((t-as_of).total_seconds())<=1800:
                blackout.append(note)
        return dict(result,status="provider_observation",provider=snapshot["provider"],
                    snapshot_sha256=digest,events=notes,blackout=blackout,
                    paper_review_clear=not blackout,
                    limitation="provider observation only; severity name proxy and same-snapshot difference is descriptive; only observed pre-release vintages can provide a delayed comparison")
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
        return result


# Conservative exact aliases only. Core CPI, preliminary/final GDP and
# household/employment reports must not be silently treated as identical.
_CATEGORY_ALIASES = {
    "non-farm payrolls": "NFP", "nonfarm payrolls": "NFP",
    "consumer price index": "CPI", "cpi": "CPI",
    "unemployment rate": "UNEMPLOYMENT_RATE",
    "initial jobless claims": "INITIAL_JOBLESS_CLAIMS",
    "producer price index": "PPI", "ppi": "PPI",
    "retail sales": "RETAIL_SALES", "industrial production": "INDUSTRIAL_PRODUCTION",
    "core pce price index": "CORE_PCE_PRICE_INDEX",
    "housing starts": "HOUSING_STARTS", "durable goods orders": "DURABLE_GOODS_ORDERS",
    "average hourly earnings": "AVERAGE_HOURLY_EARNINGS",
}


def calendar_context(snapshot, *, as_of, instrument):
    """Existing Impact gate with an optional Apify corroboration/veto overlay.

    Supplemental data can add a blackout but never clear the primary gate,
    verify completeness, or provide a predictive feature. Shared FRED/ONS
    origins are corroboration, not independent statistical replication.
    """
    if not isinstance(snapshot, dict) or snapshot.get("provider") != "macro_calendar_overlay":
        return _primary_calendar_context(snapshot, as_of=as_of, instrument=instrument)
    result = _primary_calendar_context(snapshot.get("primary"), as_of=as_of, instrument=instrument)
    review = dict(status="supplemental_unavailable", matched=0, time_disagreements=0,
                  unmatched=0, reference_only=0, verified=False)
    result["apify_overlay"] = review
    try:
        from .apify_calendar import verify_snapshot
        supplemental = verify_snapshot(snapshot.get("apify"))
        if as_of.utcoffset() != timedelta(0):
            return result
        observed = _utc(supplemental["retrieved_at"])
        finished = _utc(supplemental["run_finished_at"])
        if not finished <= observed <= as_of <= finished + timedelta(minutes=15):
            review["status"] = "supplemental_stale_or_future"
            return result
        countries = _countries(instrument)
        review["status"] = "supplemental_observation"
        review["snapshot_sha256"] = snapshot["apify"]["snapshot_sha256"]
        primary_notes = list(result["events"])
        notes = list(primary_notes)
        blackout = list(result["blackout"])
        for event in supplemental["events"]:
            if event["country"] not in countries:
                continue
            if event["timing"] != "provider_reported_release":
                review["reference_only"] += 1
                continue
            timestamp = _utc(event["time_utc"])
            if abs((timestamp-as_of).total_seconds()) > 86400:
                continue
            candidates = [
                e for e in primary_notes if e["country"] == event["country"]
                and _CATEGORY_ALIASES.get(e["name"].strip().casefold()) == event["category"]
                and _utc(e["time_utc"]).date() == timestamp.date()
            ]
            exact = [e for e in candidates
                     if abs((_utc(e["time_utc"])-timestamp).total_seconds()) <= 60]
            if len(exact) == 1 and len(candidates) == 1:
                match = exact[0]
                match["apify_time_corroborated"] = True
                review["matched"] += 1
                if abs((timestamp-as_of).total_seconds()) <= 1800 and match not in blackout:
                    blackout.append(match)
                continue
            if candidates:
                review["time_disagreements"] += 1
            else:
                review["unmatched"] += 1
            # Supplemental time only: no revised actual/previous value,
            # unverified first-print, forecast or surprise enters decisions.
            note = dict(release_id=event["release_id"], name=event["name"],
                        country=event["country"], time_utc=event["time_utc"],
                        impact="supplemental_time_unverified", actual=None, forecast=None,
                        surprise=None, released=False, direction="not_inferred",
                        known_at=observed.isoformat(), source="apify_economic_calendar")
            notes.append(note)
            if abs((timestamp-as_of).total_seconds()) <= 1800:
                blackout.append(note)
        result["events"] = notes
        result["blackout"] = blackout
        result["paper_review_clear"] = bool(result["paper_review_clear"] and not blackout)
        return result
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return result
