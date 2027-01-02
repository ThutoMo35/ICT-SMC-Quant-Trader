"""Bounded READ-ONLY import of an existing completed Apify calendar run.

No Actor start endpoint, arbitrary URL, or remote tool execution. A snapshot
is supplemental, never proof of calendar completeness or point-in-time
availability. Calendar provider is community-maintained, not a central bank.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import http.client
import json
from math import isfinite
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode, urlsplit
from .secret_broker import APIFY_PROVIDER, APIFY_ADAPTER

ACTOR = "amdcode/economic-calendar-aggregator"
ACTOR_PATH = "/v2/actors/amdcode~economic-calendar-aggregator"
PROVIDER = "apify_economic_calendar"
FILENAME = "apify_calendar_snapshot.json"
MAX_ROWS = 1500
MAX_BYTES = 1024 * 1024
CATEGORIES = {
    "NFP": ("Non-Farm Payrolls", {"US"}),
    "UNEMPLOYMENT_RATE": ("Unemployment Rate", {"US", "GB"}),
    "CPI": ("Consumer Price Index", {"US", "GB"}),
    "PPI": ("Producer Price Index", {"US"}),
    "GDP": ("Gross Domestic Product", {"US", "GB"}),
    "FED_FUNDS_RATE": ("Federal Funds Rate Decision", {"US"}),
    "BOE_BANK_RATE": ("Bank of England Bank Rate Decision", {"GB"}),
    "RETAIL_SALES": ("Retail Sales", {"US", "GB"}),
    "INDUSTRIAL_PRODUCTION": ("Industrial Production", {"US", "GB"}),
    "HOUSING_STARTS": ("Housing Starts", {"US"}),
    "DURABLE_GOODS_ORDERS": ("Durable Goods Orders", {"US"}),
    "TRADE_BALANCE": ("Trade Balance", {"US"}),
    "CONSUMER_SENTIMENT": ("Consumer Sentiment", {"US"}),
    "AVERAGE_HOURLY_EARNINGS": ("Average Hourly Earnings", {"US"}),
    "CORE_PCE_PRICE_INDEX": ("Core PCE Price Index", {"US"}),
    "PERSONAL_SPENDING": ("Personal Spending", {"US"}),
    "INITIAL_JOBLESS_CLAIMS": ("Initial Jobless Claims", {"US"}),
    "AVERAGE_EARNINGS_GROWTH": ("Average Earnings Growth", {"GB"}),
}


def _utc(text):
    if type(text) is not str:
        raise ValueError("Explicit UTC timestamp required")
    parsed = datetime.fromisoformat(text)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("Explicit UTC timestamp required")
    return parsed


def _id(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9]{1,64}", value):
        raise ValueError("Invalid Apify ID")
    return value


def _finite(value):
    if value is not None and (type(value) not in (float, int) or not isfinite(value)):
        raise ValueError("Invalid calendar value")
    return value


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _source(url, country):
    if type(url) is not str or len(url) > 512 or any(c.isspace() for c in url):
        raise ValueError("Invalid calendar source")
    u = urlsplit(url)
    allowed = {"fred.stlouisfed.org", "alfred.stlouisfed.org"} if country == "US" else {
        "www.ons.gov.uk", "ons.gov.uk", "api.ons.gov.uk",
        "www.bankofengland.co.uk", "bankofengland.co.uk",
    }
    if (u.scheme != "https" or u.hostname not in allowed or u.username is not None
            or u.password is not None or u.port not in (None, 443) or "\\\\" in url):
        raise ValueError("Unrecognized source authority")
    # Retain a safe source reference without untrusted query parameters.
    return "https://" + u.hostname + u.path


def normalize_rows(rows, *, published_by=None):
    """Deduplicate exact observations; reject conflicting duplicates.
    Do not treat UK reference dates or inferred rate-change dates as releases.
    """
    if type(rows) is not list or len(rows) > MAX_ROWS:
        raise ValueError("Invalid or oversized dataset")
    events = {}
    for row in rows:
        if type(row) is not dict:
            raise ValueError("Invalid calendar row")
        country, category = row.get("country"), row.get("category")
        if type(category) is not str or type(country) is not str or category not in CATEGORIES:
            raise ValueError("Unexpected calendar indicator")
        name, countries = CATEGORIES[category]
        if country not in countries:
            raise ValueError("Indicator country mismatch")
        timestamp = _utc(row.get("releaseDateTime"))
        source = _source(row.get("sourceUrl"), country)
        stars = row.get("impactStars")
        if type(stars) is not int or not 1 <= stars <= 3:
            raise ValueError("Invalid editorial impact")
        unit = row.get("unit")
        if type(unit) is not str or not 0 < len(unit) <= 100 or any(ord(c) < 32 for c in unit):
            raise ValueError("Invalid calendar unit")
        # Latest revised values are retained only in the research receipt.
        # The existing macro gate never exposes them as contemporaneous actuals.
        timing = ("reference_or_change_date" if country == "GB" or category == "FED_FUNDS_RATE"
                  else "provider_reported_release")
        event_id = sha256(_canonical([country, category, timestamp.isoformat()])).hexdigest()
        values = [_finite(row.get(k)) for k in ("actualValue", "firstPrintValue", "previousValue")]
        if published_by is not None and timestamp > published_by:
            values = [None, None, None]
        event = dict(release_id="apify-"+event_id, country=country, category=category,
                     name=name, time_utc=timestamp.isoformat(), timing=timing,
                     source_url=source, editorial_impact=stars, unit=unit,
                     latest_revised_value=values[0],
                     first_print_candidate=values[1],
                     previous_revised_value=values[2])
        # The provider declares no consensus. Never synthesize one or a surprise.
        if row.get("forecastValue") is not None:
            raise ValueError("Unexpected provider forecast; review schema")
        if event_id in events and events[event_id] != event:
            raise ValueError("Conflicting repeated calendar observation")
        events[event_id] = event
    return sorted(events.values(), key=lambda e: (e["time_utc"], e["release_id"]))


def _get_json(path, token):
    # Only internal paths constructed from a fixed actor and validated IDs.
    # Direct HTTPS: no environment proxies, redirect handling, or write methods.
    conn = http.client.HTTPSConnection("api.apify.com", timeout=5)
    try:
        conn.request("GET", path, headers={"Authorization": "Bearer " + token,
                                          "Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Apify read unavailable")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Apify response exceeds local limit")
        headers = {k.lower(): v for k, v in response.getheaders()}
        return json.loads(raw), headers
    finally:
        conn.close()


def read_completed_run(broker, run_id, *, approved=False, get_json=None, now=None):
    """Read only a completed run of the exact reviewed Actor, never start it."""
    if approved is not True:
        raise PermissionError("Explicit operator approval required")
    run_id = _id(run_id)
    fetch = _get_json if get_json is None else get_json
    token = broker.resolve(trusted_adapter=APIFY_ADAPTER, provider=APIFY_PROVIDER,
                           scope="market_data")
    actor, _ = fetch(ACTOR_PATH, token)
    actor = actor["data"]
    if actor.get("username") != "amdcode" or actor.get("name") != "economic-calendar-aggregator":
        raise ValueError("Actor identity mismatch")
    actor_id = _id(actor["id"])
    run, _ = fetch("/v2/actor-runs/" + run_id, token)
    run = run["data"]
    if run.get("id") != run_id or run.get("actId") != actor_id or run.get("status") != "SUCCEEDED":
        raise ValueError("Completed reviewed Actor run required")
    dataset_id = _id(run["defaultDatasetId"])
    finished = _utc(run["finishedAt"])
    observed = now() if now else datetime.now(timezone.utc)
    if observed.utcoffset() != timedelta(0) or finished > observed:
        raise ValueError("Run completion time invalid")
    fields = "country,category,releaseDateTime,impactStars,actualValue,firstPrintValue,previousValue,forecastValue,unit,sourceUrl"
    path = "/v2/datasets/" + dataset_id + "/items?" + urlencode(
        {"format": "json", "offset": 0, "limit": MAX_ROWS, "fields": fields})
    rows, headers = fetch(path, token)
    if (type(rows) is not list or len(rows) > MAX_ROWS
            or int(headers["x-apify-pagination-offset"]) != 0
            or int(headers["x-apify-pagination-count"]) != len(rows)
            or int(headers["x-apify-pagination-total"]) != len(rows)):
        raise ValueError("Dataset incomplete or exceeds bounded import")
    observed = now() if now else datetime.now(timezone.utc)
    if observed.utcoffset() != timedelta(0) or finished > observed:
        raise ValueError("Import time invalid")
    events = normalize_rows(rows, published_by=finished)
    snapshot = dict(provider=PROVIDER, actor=ACTOR, run_id=run_id, dataset_id=dataset_id,
                    run_finished_at=finished.isoformat(), retrieved_at=observed.isoformat(),
                    dataset_rows=len(rows), events=events, execution_authorized=False,
                    calendar_verified=False)
    snapshot["snapshot_sha256"] = sha256(_canonical(snapshot)).hexdigest()
    return snapshot


def verify_snapshot(snapshot):
    """Integrity and shape, not external attestation."""
    if type(snapshot) is not dict:
        raise ValueError("Invalid supplemental receipt")
    body = {k: v for k, v in snapshot.items() if k != "snapshot_sha256"}
    expected = {"provider", "actor", "run_id", "dataset_id", "run_finished_at",
                "retrieved_at", "dataset_rows", "events", "execution_authorized", "calendar_verified"}
    if (set(body) != expected or body["provider"] != PROVIDER or body["actor"] != ACTOR
            or body["execution_authorized"] is not False or body["calendar_verified"] is not False
            or snapshot.get("snapshot_sha256") != sha256(_canonical(body)).hexdigest()):
        raise ValueError("Supplemental receipt integrity mismatch")
    _id(body["run_id"]); _id(body["dataset_id"])
    if _utc(body["run_finished_at"]) > _utc(body["retrieved_at"]):
        raise ValueError("Invalid receipt time")
    events = body["events"]
    if (type(events) is not list or type(body["dataset_rows"]) is not int
            or not 0 <= len(events) <= body["dataset_rows"] <= MAX_ROWS):
        raise ValueError("Invalid event count")
    # Rebuild from the stored projection, enforcing identity, duplicates,
    # time semantics, source and numeric fields before allowing an overlay.
    rows = []
    for e in events:
        rows.append(dict(country=e["country"], category=e["category"],
                         releaseDateTime=e["time_utc"], impactStars=e["editorial_impact"],
                         unit=e["unit"], sourceUrl=e["source_url"],
                         actualValue=e["latest_revised_value"], firstPrintValue=e["first_print_candidate"],
                         previousValue=e["previous_revised_value"], forecastValue=None))
    if normalize_rows(rows, published_by=_utc(body["run_finished_at"])) != events:
        raise ValueError("Invalid normalized receipt events")
    return body


def store_snapshot(snapshot, root):
    """Write only the named separate evidence receipt in configured data dir."""
    verify_snapshot(snapshot)
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Configured data directory unavailable")
    target = root / FILENAME
    if target.is_symlink():
        raise ValueError("Invalid supplemental receipt location")
    raw = _canonical(snapshot)
    if len(raw) > MAX_BYTES:
        raise ValueError("Supplemental receipt exceeds local limit")
    # Refuse replacing a more recent source run with older evidence.
    if target.exists():
        if not target.is_file() or target.stat().st_size > MAX_BYTES:
            raise ValueError("Prior receipt invalid")
        existing = verify_snapshot(json.loads(target.read_text(encoding="utf-8")))
        if _utc(existing["run_finished_at"]) > _utc(snapshot["run_finished_at"]):
            raise ValueError("Older run cannot replace newer receipt")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".apify-calendar-", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(raw); handle.flush(); os.fsync(handle.fileno())
        os.replace(temp, target)
    finally:
        if temp and temp.exists():
            temp.unlink()
    return target
