from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

import pytest

from ict_smc_quant.macro_calendar import calendar_context
from ict_smc_quant.dataset_catalog import DatasetCatalog
from ict_smc_quant.macro_vintages import seal_snapshot, archive_snapshot, vintage_envelope

T = datetime(2026, 12, 31, 13, 30, tzinfo=timezone.utc)
M = timedelta(minutes=1)


def snapshot(at, *, actual=None, forecast=3, status="scheduled", previous=2, revised=None):
    return dict(provider="impact_economic_calendar", retrieved_at=at.isoformat(),
                requested_countries=["US", "EU"], data=dict(start_date="2026-12-30",
                end_date="2027-01-02", count=1, releases=[dict(
                    release_id="release-1", time_utc=T.isoformat(), country="US",
                    name="CPI", status=status, actual=actual, consensus_forecast=forecast,
                    previous=previous, previous_revised_to=revised)]))


def context(snapshots, at):
    return calendar_context(vintage_envelope([seal_snapshot(s) for s in snapshots]),
                            as_of=at, instrument="EURUSD")


def test_single_post_release_is_not_point_in_time_surprise():
    s = snapshot(T+M, actual=5, status="released", forecast=4, revised=2.5)
    note = calendar_context(s, as_of=T+M, instrument="EURUSD")["events"][0]
    assert note["surprise"] is None
    assert note["reported_difference"] == 1
    assert note["surprise_status"] == "forecast_vintage_missing"
    result = context([s], T+M)
    note = result["events"][0]
    assert note["surprise"] is None and note["previous_revised_to"] == 2.5
    assert note["first_observed_actual"] == 5 and note["first_print_verified"] is False
    assert result["paper_review_clear"] is False and result["execution_authorized"] is False


def test_forecast_frozen_before_release_and_first_observation_not_revised():
    pre = snapshot(T-2*M, forecast=3)
    post = snapshot(T+M, actual=5, status="released", forecast=4)
    later = snapshot(T+3*M, actual=6, status="released", forecast=7, revised=2.5)
    note = context([later, post, pre], T+3*M)["events"][0]
    assert note["forecast"] == 7
    assert note["pre_release_forecast"] == 3
    assert note["pre_release_forecast_observed_at"] == (T-2*M).isoformat()
    assert note["first_observed_actual"] == 5 and note["actual"] == 6
    assert note["first_actual_observed_at"] == (T+M).isoformat()
    assert note["surprise"] == 2 and note["surprise_known_at"] == (T+M).isoformat()
    assert note["actual_changed_since_first_observation"] is True
    assert note["reported_difference"] == -1
    assert note["surprise_status"] == "observed_pre_release_forecast_comparison"
    assert note["first_print_verified"] is False and note["direction"] == "not_inferred"


def test_future_receipts_invisible_and_no_backdated_availability():
    pre = snapshot(T-M)
    post = snapshot(T+M, actual=5, status="released")
    earlier = context([pre, post], T-M)
    assert earlier == context([pre], T-M)
    assert earlier["events"][0]["actual"] is None and earlier["events"][0]["surprise"] is None
    assert context([post], T)["paper_review_clear"] is False
    assert context([post], T)["events"] == []


def test_missing_latest_pre_release_forecast_and_reschedule_fail_closed():
    pre = snapshot(T-3*M, forecast=3)
    missing = snapshot(T-M, forecast=None)
    post = snapshot(T+M, actual=5, status="released")
    assert context([pre, missing, post], T+M)["events"][0]["surprise"] is None
    moved = deepcopy(pre)
    moved["data"]["releases"][0]["time_utc"] = (T-5*M).isoformat()
    moved["data"]["releases"][0]["status"] = "awaiting_figure"
    note = context([moved, post], T+M)["events"][0]
    assert note["surprise"] is None and note["surprise_status"] == "event_identity_changed"


@pytest.mark.parametrize("change", ["duplicate", "count", "future_actual", "nan", "timezone", "wrong_country"])
def test_invalid_snapshots_rejected(change):
    s = snapshot(T-M)
    e = s["data"]["releases"][0]
    if change == "duplicate":
        s["data"]["releases"].append(deepcopy(e))
        s["data"]["count"] = 2
    elif change == "count": s["data"]["count"] = 3
    elif change == "future_actual": e.update(actual=5, status="released")
    elif change == "nan": e["consensus_forecast"] = float("nan")
    elif change == "timezone": e["time_utc"] = "2026-12-31T13:30:00"
    elif change == "wrong_country": e["country"] = "JP"
    with pytest.raises(ValueError):
        seal_snapshot(s)


def test_hash_tamper_and_conflicting_same_clock_fail_closed():
    pre = seal_snapshot(snapshot(T-M))
    post = seal_snapshot(snapshot(T+M, actual=5, status="released"))
    tampered = deepcopy(post)
    tampered["snapshot"]["data"]["releases"][0]["actual"] = 9
    with pytest.raises(ValueError): vintage_envelope([pre, tampered])
    with pytest.raises(ValueError): vintage_envelope([pre, seal_snapshot(snapshot(T-M,forecast=4))])
    assert vintage_envelope([pre, pre]) == vintage_envelope([pre])
    result = calendar_context({"provider":"macro_calendar_vintages", "receipts":[tampered]},
                              as_of=T+M,instrument="EURUSD")
    assert result["paper_review_clear"] is False and result["events"] == []


def test_durable_archive_preserves_raw_and_catalog_receipt_clock(tmp_path):
    s = snapshot(T-M)
    sealed = seal_snapshot(s)
    with DatasetCatalog(tmp_path/"catalog.sqlite", tmp_path/"manifests") as cat:
        path, receipt = archive_snapshot(sealed, tmp_path, cat)
        raw = path.read_bytes()
        loaded = json.loads(raw)
        assert loaded == sealed
        assert receipt.coverage_start_utc == (T-M).isoformat()
        assert receipt.row_count == 1
        manifest = json.loads(open(receipt.manifest_path).read())
        assert manifest["metadata"]["release_publication_time_verified"] is False
        assert manifest["metadata"]["receipt_sha256"] == sealed["receipt_sha256"]
        path2, receipt2 = archive_snapshot(sealed,tmp_path,cat)
        assert path2 == path and receipt2 is None and len(cat.list_datasets()) == 1
        manifest_path = receipt.manifest_path
        original_manifest = open(manifest_path).read()
        manifest["metadata"]["source_completeness_verified"] = True
        with open(manifest_path,"w") as f: json.dump(manifest,f)
        with pytest.raises(ValueError): archive_snapshot(sealed,tmp_path,cat)
        with open(manifest_path,"w") as f: f.write(original_manifest)
        path.write_text("{}")
        with pytest.raises(ValueError): archive_snapshot(sealed,tmp_path,cat)


def test_later_covering_observation_omitting_event_disallows_old_forecast():
    pre = snapshot(T-3*M)
    omitted = snapshot(T-M)
    omitted["data"].update(count=0,releases=[])
    post = snapshot(T+M,actual=5,status="released")
    note = context([pre,omitted,post],T+M)["events"][0]
    assert note["surprise"] is None and note["pre_release_forecast"] is None
    assert note["surprise_status"] == "forecast_vintage_missing"


def test_existing_daily_plan_consumes_vintage_receipt(tmp_path,monkeypatch):
    from ict_smc_quant.market_context import daily_plan_from_local_receipt
    from datetime import datetime
    at = datetime.now(timezone.utc)
    event = at-timedelta(minutes=2)
    def moved(stamp, **kwargs):
        s = snapshot(stamp, **kwargs)
        s["data"].update(start_date=(at-timedelta(days=1)).date().isoformat(),
                         end_date=(at+timedelta(days=1)).date().isoformat())
        s["data"]["releases"][0]["time_utc"] = event.isoformat()
        return s
    pre = moved(event-M)
    post = moved(event+M, actual=5, status="released")
    (tmp_path/"macro_calendar_snapshot.json").write_text(json.dumps(vintage_envelope([seal_snapshot(pre),seal_snapshot(post)])))
    monkeypatch.setenv("ICT_SMC_DATA_DIR",str(tmp_path))
    plan = daily_plan_from_local_receipt()
    eur = next(x for x in plan["watchlist"] if x["symbol"]=="EURUSD")
    assert eur["macro_context"]["events"][0]["surprise"] == 2
    assert eur["state"] == "abstain" and plan["execution_authorized"] is False
