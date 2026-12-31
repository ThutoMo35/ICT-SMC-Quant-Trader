"""Bounded local economic-calendar receipts; no external attestation or trade signal.

A receipt proves content integrity, not the provider's actual publication clock.
Only a forecast observed before the scheduled release can be paired with the
first *observed* released figure. Revisions are retained, not backdated.
"""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path

PROVIDER = "impact_economic_calendar"
ENVELOPE = "macro_calendar_vintages"
MAX_BYTES = 1024 * 1024
MAX_RECEIPTS = 64
MAX_EVENTS = 1500


def _utc(value):
    if type(value) is not str:
        raise ValueError("UTC timestamp required")
    t = datetime.fromisoformat(value)
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return t


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _text(value, limit):
    return type(value) is str and 0 < len(value) <= limit and not any(ord(c) < 32 for c in value)


def _number(value):
    return value is None or (type(value) in (int, float) and isfinite(value))


def _validate(snapshot):
    try:
        if type(snapshot) is not dict or snapshot["provider"] != PROVIDER:
            raise ValueError("Unsupported calendar provider")
        if len(_canonical(snapshot)) > MAX_BYTES:
            raise ValueError("Oversized calendar receipt")
        received = _utc(snapshot["retrieved_at"])
        countries = snapshot["requested_countries"]
        if (type(countries) is not list or not 1 <= len(countries) <= 32
                or any(not _text(c, 2) or len(c) != 2 or not c.isascii()
                       or not c.isalpha() or c != c.upper() for c in countries)
                or len(countries) != len(set(countries))):
            raise ValueError("Invalid requested country scope")
        data = snapshot["data"]
        start, end = (date.fromisoformat(data[k]) for k in ("start_date", "end_date"))
        if (not 0 <= (end-start).days <= 14 or start.isoformat() != data["start_date"]
                or end.isoformat() != data["end_date"]):
            raise ValueError("Invalid calendar date scope")
        rows = data["releases"]
        if (type(rows) is not list or type(data["count"]) is not int
                or data["count"] != len(rows) or len(rows) > MAX_EVENTS):
            raise ValueError("Incomplete or oversized calendar")
        seen = set()
        for e in rows:
            t = _utc(e["time_utc"])
            eid = e["release_id"]
            status = e["status"]
            if (not _text(eid, 160) or eid in seen or not _text(e["name"], 240)
                    or e["country"] not in countries or not start <= t.date() <= end
                    or status not in ("scheduled", "released", "awaiting_figure")):
                raise ValueError("Invalid calendar event")
            seen.add(eid)
            if any(not _number(e.get(k)) for k in
                   ("actual", "consensus_forecast", "previous", "previous_revised_to", "surprise_vs_consensus")):
                raise ValueError("Invalid calendar number")
            if (status == "released" and (t > received or e.get("actual") is None)
                    or status != "released" and e.get("actual") is not None
                    or status == "scheduled" and t <= received
                    or status == "awaiting_figure" and t > received):
                raise ValueError("Inconsistent release chronology")
        return received, rows
    except (KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid calendar snapshot") from exc


def seal_snapshot(snapshot):
    """Seal a declared actual retrieval receipt; not a trusted clock/signature."""
    _validate(snapshot)
    # Copy the input; no shared mutable dictionary can alter a sealed record.
    frozen = json.loads(_canonical(snapshot))
    body = dict(schema="impact_calendar_receipt_v1", snapshot=frozen,
                publication_time_verified=False, execution_authorized=False)
    return dict(body, receipt_sha256=sha256(_canonical(body)).hexdigest())


def _verify(receipt):
    if type(receipt) is not dict or set(receipt) != {
            "schema", "snapshot", "publication_time_verified", "execution_authorized", "receipt_sha256"}:
        raise ValueError("Invalid calendar receipt shape")
    expected = seal_snapshot(receipt["snapshot"])
    if receipt != expected or receipt["publication_time_verified"] is not False or receipt["execution_authorized"] is not False:
        raise ValueError("Calendar receipt integrity mismatch")
    return _validate(receipt["snapshot"])


def vintage_envelope(receipts):
    """Canonical bounded chronological set, exact duplicates collapsed."""
    if type(receipts) not in (list, tuple) or not 1 <= len(receipts) <= MAX_RECEIPTS:
        raise ValueError("Invalid calendar receipt count")
    unique = {}
    for r in receipts:
        stamp, _ = _verify(r)
        if stamp in unique and unique[stamp] != r:
            raise ValueError("Conflicting calendar receipts at identical observation time")
        unique[stamp] = r
    result = dict(provider=ENVELOPE, receipts=[unique[t] for t in sorted(unique)])
    raw = _canonical(result)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized vintage envelope")
    return json.loads(raw)


def observed_receipts(envelope, as_of):
    if as_of.utcoffset() != timedelta(0) or set(envelope) != {"provider", "receipts"} or envelope["provider"] != ENVELOPE:
        raise ValueError("Invalid calendar envelope")
    canonical = vintage_envelope(envelope["receipts"])
    # A later retrieved payload is never retroactively visible.
    return [r for r in canonical["receipts"] if _utc(r["snapshot"]["retrieved_at"]) <= as_of]


def _identity(event):
    return event["country"], event["name"], _utc(event["time_utc"])


def enrich_notes(notes, receipts):
    """Attach only observed vintage comparisons to the current provider notes.

    Latest pre-release *observation*, not last non-null forecast; a missing
    forecast in the latest pre-release observation cannot be filled forward.
    """
    by_id = {}
    coverage = []
    for receipt in receipts:
        at, rows = _verify(receipt)
        raw = receipt["snapshot"]
        coverage.append((at, set(raw["requested_countries"]),
                         date.fromisoformat(raw["data"]["start_date"]),
                         date.fromisoformat(raw["data"]["end_date"]),
                         {e["release_id"] for e in rows}))
        for event in rows:
            by_id.setdefault(event["release_id"], []).append((at, event))
    for note in notes:
        observations = by_id.get(note["release_id"], [])
        note.update(pre_release_forecast=None, pre_release_forecast_observed_at=None,
                    first_observed_actual=None, first_actual_observed_at=None,
                    actual_changed_since_first_observation=None, first_print_verified=False,
                    surprise_known_at=None, surprise=None)
        if not observations:
            continue
        latest = observations[-1][1]
        if any(_identity(e) != _identity(latest) for _, e in observations):
            note["surprise_status"] = "event_identity_changed"
            continue
        scheduled = _utc(latest["time_utc"])
        pre = [(at, e) for at, e in observations if at < scheduled and e["status"] == "scheduled"]
        post = [(at, e) for at, e in observations if at >= scheduled and e["status"] == "released"]
        # A later pre-release response covering this event but omitting it
        # makes an older forecast incomplete; do not fill forward silently.
        if pre and any(pre[-1][0] < at < scheduled and latest["country"] in countries
                       and start <= scheduled.date() <= end and note["release_id"] not in ids
                       for at, countries, start, end, ids in coverage):
            pre = []
        if pre:
            at, e = pre[-1]
            note.update(pre_release_forecast=e.get("consensus_forecast"),
                        pre_release_forecast_observed_at=at.isoformat())
        if not post or latest["status"] != "released":
            note["surprise_status"] = "release_not_observed"
            continue
        at, e = post[0]
        first = e["actual"]
        note.update(first_observed_actual=first, first_actual_observed_at=at.isoformat(),
                    actual_changed_since_first_observation=any(p["actual"] != first for _, p in post))
        if note["pre_release_forecast"] is None:
            note["surprise_status"] = "forecast_vintage_missing"
            continue
        surprise = first - note["pre_release_forecast"]
        if not isfinite(surprise):
            note["surprise_status"] = "nonfinite_difference"
            continue
        note.update(surprise=surprise, surprise_known_at=at.isoformat(),
                    surprise_status="observed_pre_release_forecast_comparison")
    return notes


def archive_snapshot(receipt, root, catalog):
    """Archive exact raw receipt plus canonical catalog metadata.

    Single-writer import; identical complete receipts are idempotent. An
    incomplete catalog registration requires explicit recovery, not obscuring
    the interrupted ingestion with another serial. No network or secret access.
    """
    received, rows = _verify(receipt)
    root = Path(root)
    folder = root / "macro_calendar_archive"
    folder.mkdir(parents=True, exist_ok=True)
    if folder.is_symlink():
        raise ValueError("Unsafe calendar archive")
    digest = receipt["receipt_sha256"]
    path = folder / (digest + ".json")
    raw = _canonical(receipt)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized calendar archive receipt")
    try:
        with path.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        if path.is_symlink() or not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise ValueError("Conflicting immutable calendar receipt")
    existing = [r for r in catalog.list_datasets() if r["dataset_type"] == "ECONOMIC_CALENDAR_VINTAGE"
                and r["source_id"] == PROVIDER and r["source_sha256"] == digest]
    if existing:
        if len(existing) != 1 or existing[0]["status"] != "complete":
            raise ValueError("Calendar catalog ingestion requires reconciliation")
        row = existing[0]
        prior = Path(row["manifest_path"])
        expected_path = catalog.manifest_dir / (row["dataset_serial"] + ".json")
        if (prior != expected_path or prior.is_symlink() or not prior.is_file()
                or prior.stat().st_size > MAX_BYTES):
            raise ValueError("Missing calendar manifest")
        manifest_bytes = prior.read_bytes()
        manifest = json.loads(manifest_bytes)
        coverage = received.isoformat() if rows else None
        payload = dict(dataset_serial=row["dataset_serial"], dataset_id=row["dataset_id"],
                       status="complete", row_count=len(rows), coverage_start_utc=coverage,
                       coverage_end_utc=coverage, missing_interval_count=0, source_sha256=digest,
                       manifest_path=str(prior), parquet_path=None,
                       manifest_sha256=sha256(manifest_bytes).hexdigest(), parquet_files=[])
        if (manifest["metadata"]["receipt_sha256"] != digest or manifest["row_count"] != len(rows)
                or sha256(_canonical(payload)).hexdigest() != row["receipt_sha256"]):
            raise ValueError("Conflicting calendar manifest")
        return path, None
    ident = catalog.reserve(dataset_type="ECONOMIC_CALENDAR_VINTAGE", instrument="MACRO",
                            source_id=PROVIDER, source_sha256=digest, now=received)
    normalized = [dict(e, available_at=received.isoformat()) for e in rows]
    result = catalog.commit_ingestion(ident, rows=normalized, timestamps=[received]*len(rows),
                write_parquet=False, metadata=dict(timestamp_semantics="observed_retrieval_utc",
                release_publication_time_verified=False, receipt_sha256=digest,
                requested_countries=receipt["snapshot"]["requested_countries"],
                scheduled_coverage=[receipt["snapshot"]["data"]["start_date"],
                                    receipt["snapshot"]["data"]["end_date"]],
                source_completeness_verified=False))
    return path, result


def main(argv=None):
    """Import an explicitly observed snapshot and optional prior receipts."""
    import argparse
    from .dataset_catalog import DatasetCatalog
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--prior", type=Path, action="append", default=[])
    args = parser.parse_args(argv)

    def read(path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Unavailable or oversized calendar input")
        return json.loads(path.read_bytes())

    current = seal_snapshot(read(args.snapshot))
    envelope = vintage_envelope([read(p) for p in args.prior]+[current])
    if any(_utc(r["snapshot"]["retrieved_at"]) > datetime.now(timezone.utc) for r in envelope["receipts"]):
        raise ValueError("Future-declared retrieval cannot be archived by this importer")
    with DatasetCatalog(args.state_dir/"catalog"/"datasets.sqlite3", args.state_dir/"manifests") as cat:
        for r in envelope["receipts"]:
            archive_snapshot(r, args.state_dir, cat)
    # Explicit output, never overwrite an existing daily-plan input.
    print(json.dumps(envelope, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
